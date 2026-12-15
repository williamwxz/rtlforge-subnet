"""Offline protocol controls. No chain calls. Only aggregate timings and counts leave memory."""

import json
import math
import secrets
from collections import Counter
from hashlib import sha256
from pathlib import Path
from statistics import median
from time import perf_counter

import httpx

from experiments.diversity import cedar, marlin, quartz
from experiments.diversity.report import unpack
from experiments.warm.search import cpu, template
from rtlforge.auth import make_dev_keypair, verify_btauth_request
from rtlforge.challenges import generate_challenge
from rtlforge.incentive import RawSubmission, score_epoch_submissions
from rtlforge.miner.server import Nonces
from rtlforge.miner.solvers import OptimizedSolver
from rtlforge.protocol import VerificationResult
from rtlforge.sealed import Opening, Reveal, Round, authenticate_reply, seal, signed_reply
from rtlforge.validator.validator import MinerTarget, RTLForgeValidator, _BackgroundMinerServer

ROOT = Path(__file__).resolve().parent
SOLVERS = {"cedar": cedar.solve, "quartz": quartz.solve, "marlin": marlin.solve}
INVALID = VerificationResult(passed=False, stage_failed="network")


def score(values, ref):
    rows = score_epoch_submissions(
        [RawSubmission(i, n, n, 0, v) for i, (n, v) in enumerate(values.items())], ref
    )
    return {r.solver_name: (r.raw_score, r.normalized_weight) for r in rows}


def total(scores):
    return math.fsum(v[0] for v in scores.values())


def replay(row, seed, val):
    spec = generate_challenge(seed, row["epoch"], row["family"]).public_spec
    assert spec.challenge_id == row["id"] and spec.parameters == row["params"]
    ref = unpack(row["ref"]).ppa_cost
    values = {name: unpack(row["offers"][name]) for name in row["order"]}
    codes = {}
    for name, v in values.items():
        if v.passed:
            code = SOLVERS[name](spec) if name in SOLVERS else template(spec, name)
            assert sha256(code.encode()).hexdigest() == row["offers"][name]["sha256"]
            codes[name] = code
    leader = min(codes, key=lambda n: values[n].ppa_cost)
    baseline = score(values, ref)
    clones = ["clone0", "clone1", "clone2"]
    keys = {n: make_dev_keypair() for n in [*codes, *clones]}
    validator = val.hotkey_ss58
    stores = {n: Nonces() for n in keys}

    metrics = Counter()

    def trial(kind):
        collector = RTLForgeValidator(val.signer, http_timeout_s=0.25) if kind == "missing" else val
        names = [*clones, *codes] if kind != "honest" else list(codes)
        targets = [
            MinerTarget(i, keys[n].ss58_address, f"http://peer{i}", n) for i, n in enumerate(names)
        ]
        opened = {}
        requests = {}

        def send(req):
            name = names[int(req.url.host[4:])]
            key = keys[name]
            verify_btauth_request(
                req.headers,
                req.content,
                method="POST",
                path=req.url.path,
                self_hotkey_ss58=key.ss58_address,
                nonce_store=stores[name],
                allowed_hotkeys={validator},
            )
            if req.url.path == "/commit":
                if kind == "missing" and name in clones:
                    return httpx.Response(404)
                frame = Round.model_validate_json(req.content)
                rtl = codes.get(name, codes[leader])
                if kind == "late" and name in clones:
                    rtl = "unrelated"
                opening = Opening(rtl=rtl, nonce=secrets.token_hex(32))
                data = seal(validator, key.ss58_address, frame, opening)
                opened[name] = opening
            else:
                frame = Reveal.model_validate_json(req.content)
                requests[name] = frame
                data = opened[name]
                if kind == "late" and name in clones:
                    data = data.model_copy(update={"rtl": codes[leader]})
            signature, body = signed_reply(key, validator, frame, data)
            return httpx.Response(200, headers={"X-RTLForge-Signature": signature}, content=body)

        with httpx.Client(transport=httpx.MockTransport(send)) as client:
            answers = collector.collect(client, targets, spec)
        assert set(requests) == (set(codes) if kind == "missing" else set(names))
        eligible = dict(values)
        for target in targets:
            n = target.label
            if target not in answers:
                assert kind in ("late", "missing") and n in clones
                eligible[n] = INVALID
                continue
            source = n if n in codes else leader
            assert answers[target][0] == codes[source]
            eligible[n] = values[source]
        scored = score(eligible, ref)
        metrics["raw_inflation_rounds"] += int(total(scored) > total(baseline))
        assert total(scored) == total(baseline)
        if kind == "missing":
            metrics["no_commit_exact_rounds"] += int(all(scored[n] == baseline[n] for n in values))
        if kind == "late":
            metrics["late_copy_gain_rounds"] += int(any(scored[n][1] for n in clones))
        if kind == "honest":
            metrics["exact_raw_and_normalized"] += int(scored == baseline)
        if kind == "clones":
            metrics["three_self_clone_gain_rounds"] += int(
                math.fsum(scored[n][1] for n in [leader, *clones]) > baseline[leader][1]
            )
            for i in (0, 1):
                assert math.fsum(scored[n][i] for n in [leader, *clones]) == baseline[leader][i]
            assert all(scored[n] == baseline[n] for n in values if n != leader)
        else:
            assert all(scored[n] == baseline[n] for n in values)
            assert all(scored.get(n, (0, 0)) == (0, 0) for n in clones)
        if kind == "honest":
            # Counterfactual: one nonleader tries the leader's RTL instead of
            # its own opening. An abstainer never received a reveal request.
            worst = 0
            for n in values.keys() - {leader}:
                if n in requests:
                    frame = requests[n]
                    late = Opening(rtl=codes[leader], nonce=secrets.token_hex(32))
                    sig, body = signed_reply(keys[n], validator, frame, late)
                    try:
                        authenticate_reply(validator, keys[n].ss58_address, frame, sig, body)
                    except ValueError:
                        metrics["late_substitutions_rejected"] += 1
                    else:
                        raise AssertionError("late substitution admitted")
                after = score({**values, n: INVALID}, ref)
                assert after[n] == (0, 0)
                without = score({k: v for k, v in values.items() if k != n}, ref)
                assert all(after[k] == without[k] for k in without)
                assert total(after) <= total(baseline)
                for peer in values.keys() - {leader, n}:
                    metrics["ordered_pairs"] += 1
                    worst = max(worst, after[peer][1] - (baseline[peer][1] + baseline[n][1]))
            metrics["pair_copy_gain_rounds"] += int(worst > 1e-12)
            assert worst <= 1e-12

    for kind in ("honest", "late", "missing", "clones"):
        trial(kind)
    metrics.update(tasks=1, source_digests=len(codes), paying=int(bool(total(baseline))))
    return metrics


def archive():
    data = ROOT.parent / "diversity/results.jsonl"
    plan, *rows = map(json.loads, data.read_text().splitlines())
    assert len(rows) == 48
    val = RTLForgeValidator(make_dev_keypair())
    counts = Counter()
    for row in rows:
        counts.update(replay(row, plan["seed"], val))
    return dict(counts)


def localhost():
    phase_times = []

    class Timed(RTLForgeValidator):
        def _phase(self, client, requests, deadline):
            t, b = perf_counter(), cpu()
            result = super()._phase(client, requests, deadline)
            phase_times.append([perf_counter() - t, cpu() - b])
            return result

    val = Timed(make_dev_keypair())
    servers = [
        _BackgroundMinerServer(
            uid=i, solver=OptimizedSolver(), allowed_validator_hotkeys={val.hotkey_ss58}
        )
        for i in range(4)
    ]
    seed = "block_8662294_netuid_723"
    spec = generate_challenge(seed, 0).public_spec
    phases = Counter()
    times = []
    try:
        targets = [srv.start() for srv in servers]

        def count(request):
            phases[request.url.path] += 1

        with httpx.Client(trust_env=False, event_hooks={"request": [count]}) as client:
            for _ in range(10):
                t, b = perf_counter(), cpu()
                assert len(val.collect(client, targets, spec)) == 4
                times.append([perf_counter() - t, cpu() - b])
            t, b = perf_counter(), cpu()
            result = val.run_epoch(epoch=0, seed=seed, targets=targets, client=client)
            wall, used = perf_counter() - t, cpu() - b
        assert all(
            r.normalized_weight == 0.25 and r.verification.passed for r in result.submissions
        )
        assert phases == {"/commit": 44, "/reveal": 44}
        return {
            "peers": 4,
            "requests": phases,
            "collect_wall_cpu_s": times,
            "phase_wall_cpu_s": phase_times[:20],
            "median_commit_s": median(t[0] for t in phase_times[:20:2]),
            "median_reveal_s": median(t[0] for t in phase_times[1:20:2]),
            "median_collect_s": median(t[0] for t in times),
            "epoch_wall_s": wall,
            "epoch_cpu_s": used,
            "samples": result.sampled_vectors,
            "three_coordinated_share": sum(r.normalized_weight for r in result.submissions[1:]),
        }
    finally:
        for srv in servers:
            srv.stop()
        assert not any(srv._thread.is_alive() for srv in servers)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("controls require assertions")
    print(json.dumps({"archive": archive(), "local": localhost()}, indent=2))
