"""Local signed commit/reveal via genuine miner apps and validator, no sockets."""

import argparse
import json
import subprocess
from contextlib import ExitStack
from hashlib import sha256
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from experiments.diversity.run import exclusions, key, measure
from rtlforge.auth import make_dev_keypair
from rtlforge.challenges import generate_challenge
from rtlforge.miner.server import create_miner_app
from rtlforge.validator.validator import MinerTarget, RTLForgeValidator

from .adapter import Adapter
from .blossom import audit

ROOT = Path(__file__).resolve().parent
BASE = "fa10f5c09d198b7b94fe36bd45b0f2a1a9709f8b"
ROSTER = ("blossom", "marlin", "opt", "e0", "greedy", "invalid")
FAMILY = "crc_engine"
COUNT = 24


def draw(freeze):
    previous = ROOT.parent / "diversity"
    declared = json.loads((previous / "development.json").read_text())
    with (previous / "results.jsonl").open() as log:
        next(log)
        for line in log:
            r = json.loads(line)
            declared.append({"family": r["family"], "parameters": r["params"]})
    declared.extend({"family": FAMILY, "seed": "matching-dev", "epoch": i} for i in range(4))
    seen = exclusions(declared)
    seed = sha256(f"rtlforge:external:matching:v1:{freeze}".encode()).hexdigest()
    epochs, rejected = [], []
    for i in range(10000):
        s = generate_challenge(seed, i, FAMILY).public_spec
        k = key(FAMILY, s.parameters)
        if k in seen:
            rejected.append([i, seen[k]])
            continue
        seen[k] = s.challenge_id
        epochs.append(i)
        if len(epochs) == COUNT:
            return {
                "base": BASE,
                "freeze": freeze,
                "seed": seed,
                "epochs": epochs,
                "rejected": rejected,
            }
    raise RuntimeError("incomplete draw")


def play(seed, epoch, names=ROSTER):
    validator = RTLForgeValidator(make_dev_keypair(), http_timeout_s=7)
    solvers = {n: Adapter(n) for n in names}
    targets, peers = [], {}
    with ExitStack() as stack:
        for uid, (name, solver) in enumerate(solvers.items()):
            signer = make_dev_keypair()
            host = f"miner{uid}.invalid"
            targets.append(MinerTarget(uid, signer.ss58_address, "http://" + host, name))
            app = create_miner_app(
                signer=signer, solver=solver, allowed_validator_hotkeys={validator.hotkey_ss58}
            )
            peers[host] = stack.enter_context(TestClient(app))

        def dispatch(req):
            return peers[req.url.host].send(req)

        with httpx.Client(transport=httpx.MockTransport(dispatch), trust_env=False) as client:
            report = validator.run_epoch(
                seed=seed, epoch=epoch, family=FAMILY, targets=targets, client=client
            )

    offers = {}
    for rec in report.submissions:
        v = rec.verification
        offers[rec.solver_name] = {
            "generate": solvers[rec.solver_name].stats,
            "opened": rec.rtl_code is not None,
            "sha256": sha256(rec.rtl_code.encode()).hexdigest() if rec.rtl_code else None,
            "result": v.model_dump(exclude={"error_message", "cell_counts"}),
            "raw": rec.raw_score,
            "weight": rec.normalized_weight,
        }
    return {
        "epoch": epoch,
        "id": report.challenge_id,
        "policy": report.validation_policy,
        "vectors": report.sampled_vectors,
        "ref": report.baseline_ppa_cost,
        "offers": offers,
    }


def frozen():
    def git(*args):
        return subprocess.check_output(["git", *args], text=True).strip()

    audit()
    if git("status", "--porcelain") or git("rev-parse", "HEAD^") != BASE:
        raise RuntimeError("Run from the clean freeze commit directly above BASE")
    if any(
        not p.startswith("experiments/external/")
        for p in git("diff", "--name-only", BASE, "HEAD").splitlines()
    ):
        raise RuntimeError("Changes outside experiment")
    return git("rev-parse", "HEAD")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    plan = draw(frozen())
    with args.out.open("x") as log:
        print(json.dumps(plan), file=log, flush=True)
        for i, epoch in enumerate(plan["epochs"]):
            offset = i % len(ROSTER)
            row, total = measure(play, plan["seed"], epoch, ROSTER[offset:] + ROSTER[:offset])
            print(json.dumps(dict(row, total=total)), file=log, flush=True)


if __name__ == "__main__":
    main()
