"""Local sampled validator checks. Output counts and timings only, no hidden inputs."""

import json
from pathlib import Path

from rtlforge.auth import make_dev_keypair
from rtlforge.challenges.private import validation_challenge
from rtlforge.incentive import RawSubmission, score_epoch_submissions
from rtlforge.miner.solvers import (
    AdversarialSolver,
    BaselineSolver,
    BaseSolver,
    EvolutionarySolver,
    OptimizedSolver,
)
from rtlforge.miner.solvers.core import int_to_csd
from rtlforge.protocol import VerificationResult
from rtlforge.validator.validator import RTLForgeValidator, _BackgroundMinerServer
from rtlforge.verifier import verify_rtl
from rtlforge.verifier.eda import run_iverilog_sim

from .bench import ANCHOR, ROOT, cases, design, measure


class Direct(BaseSolver):
    """Fable's direct signed-digit expression, using the existing CSD digit helper."""

    name = "review_direct"

    def solve(self, spec):
        p = spec.parameters
        gains = {"err": p["kp"] + p["kd"], "err_integ": p["ki"], "err_prev": -p["kd"]}
        bound = sum(map(abs, gains.values())) << (p["data_width"] - 1)
        high = bound.bit_length()
        terms = [
            f"{'+' if sign > 0 else '-'}(X_{name}<<<{shift})"
            for name, value in gains.items()
            for shift, sign in int_to_csd(value)
        ]
        return "\n".join(
            [
                spec.port_declaration,
                *(f"    wire signed [{high}:0] X_{name}={name};" for name in gains),
                f"    wire signed [{high}:0] raw = 0 {' '.join(terms)};",
                f"    wire signed [{high}:0] y = raw >>> {p['frac_bits']};",
                f"    assign ctrl_out = y > {p['out_max']} ? {p['out_max']} : y < {p['out_min']} ? {p['out_min']} : y[{p['data_width'] - 1}:0];",
                "endmodule",
            ]
        )


def local_round():
    validator = RTLForgeValidator(make_dev_keypair("//LocalChecks"))
    solvers = [
        Direct(),
        EvolutionarySolver(time_budget_s=3.5),
        OptimizedSolver(),
        BaselineSolver(),
        AdversarialSolver(mode="hardcoded_zero"),
    ]
    servers = [
        _BackgroundMinerServer(
            uid=i,
            dev_uri=f"//LocalChecks{i}",
            solver=solver,
            allowed_validator_hotkeys={validator.hotkey_ss58},
        )
        for i, solver in enumerate(solvers)
    ]
    result = {}
    try:
        targets = [server.start() for server in servers]
        epoch = measure(
            result, "round", lambda: validator.run_epoch(epoch=0, seed=ANCHOR, targets=targets)
        )
        result["vectors"] = epoch.sampled_vectors
        result["rows"] = [
            [
                r.solver_name,
                r.verification.stage_failed,
                r.verification.ppa_cost,
                round(r.normalized_weight, 6),
                r.verification.sim_time_ms,
                r.verification.synth_time_ms,
            ]
            for r in epoch.submissions
        ]
        result["payload"] = validator.weight_tracker.to_subtensor_payload()
    finally:
        for server in servers:
            server.stop()
    return result


def replay():
    # Use measured costs and hashes, independently of whether new samples catch a rare error.
    archived = json.loads((ROOT / "incentives.json").read_text())["data"]
    fixtures = archived["fixtures"]
    weights = {}
    for name, s in archived["scenarios"].items():
        entries = []
        for i, (uid, key) in enumerate(zip(s["uids"], s["order"], strict=True)):
            f = fixtures[key]
            v = VerificationResult(
                passed=f["passed"], ppa_cost=f["cost"], structural_hash=f["fingerprint"]
            )
            entries.append(RawSubmission(uid, str(uid), key, i, v))
        current = score_epoch_submissions(entries, fixtures["stock"]["cost"])
        weights[name] = {r.uid: round(r.normalized_weight, 6) for r in current}
    return weights


def benchmark():
    anchor = next(cases())
    assert Direct().solve(anchor.public_spec) == Path("scripts/shift_add/direct.v").read_text()
    controls = (anchor.baseline_rtl, design(anchor, "opt"), design(anchor, "ev0"))
    timings = []
    for i in range(5):
        row = {}
        private = measure(row, "generate", lambda: validation_challenge(anchor))
        for key in ("old", "new") if i % 2 == 0 else ("new", "old"):
            c = private if key == "new" else anchor

            def simulate(ch=c):
                for rtl in controls:
                    assert run_iverilog_sim(
                        rtl, ch.hidden_testbench, private_vectors=ch.private_vectors
                    ).passed

            measure(row, key, simulate)
        timings.append(row)
    comparisons = {}
    for c in cases():
        if c.public_spec.family != "pid_datapath":
            continue
        ch = validation_challenge(c)
        rtls = [design(c, name) for name in ("stock", "opt", "ev0")] + [
            Direct().solve(c.public_spec)
        ]
        verified = [verify_rtl(ch, rtl) for rtl in rtls]
        assert all(v.passed for v in verified)
        comparisons[c.public_spec.challenge_id] = [
            [v.gate_count, v.logic_depth, v.ppa_cost] for v in verified
        ]
    return {"round": local_round(), "timings": timings, "pid": comparisons, "weights": replay()}


if __name__ == "__main__":
    print(json.dumps(benchmark(), indent=2))
