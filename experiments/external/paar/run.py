"""Freeze, draw and play a fresh CRC comparison with one upstream Paar proposal."""

import argparse
import json
import subprocess
import tempfile
from hashlib import sha256
from pathlib import Path

from experiments.diversity.run import exclusions, key, measure
from experiments.external.run import FAMILY, ROSTER, audit, play
from rtlforge.challenges import generate_challenge

from .build import ARCHIVE, ROOT, build

BASE = "4c2508e248b3a2306c51a4c782f06f2eeedba4d6"
NAMES = ("paar", *ROSTER)
COUNT = 28


def draw(freeze):
    diversity = ROOT.parents[1] / "diversity"
    declared = json.loads((diversity / "development.json").read_text())
    for archive in (diversity, ROOT.parent):
        with (archive / "results.jsonl").open() as log:
            old = json.loads(next(log))
            for line in log:
                row = json.loads(line)
                declared.append(
                    {
                        "family": row.get("family", FAMILY),
                        "epoch": row["epoch"],
                        "seed": old["seed"],
                    }
                )
    declared.extend({"family": FAMILY, "seed": "matching-dev", "epoch": i} for i in range(11))
    seen = exclusions(declared)
    seed = sha256(f"rtlforge:mockturtle:v1:{freeze}:{ARCHIVE}".encode()).hexdigest()
    epochs, rejected = [], []
    for i in range(10000):
        spec = generate_challenge(seed, i, FAMILY).public_spec
        k = key(FAMILY, spec.parameters)
        if k in seen:
            rejected.append([i, seen[k]])
            continue
        seen[k] = spec.challenge_id
        epochs.append(i)
        if len(epochs) == COUNT:
            return {
                "base": BASE,
                "freeze": freeze,
                "archive": ARCHIVE,
                "seed": seed,
                "epochs": epochs,
                "rejected": rejected,
            }
    raise RuntimeError("insufficient cases")


def freeze_id():
    def git(*args):
        return subprocess.check_output(["git", *args], text=True).strip()

    audit()
    if git("status", "--porcelain") or git("rev-parse", "HEAD^") != BASE:
        raise RuntimeError("expected clean freeze directly above the NetworkX evidence")
    for path in git("diff", "--name-only", BASE, "HEAD").splitlines():
        if not path.startswith("experiments/external/paar/"):
            raise RuntimeError(path)
    return git("rev-parse", "HEAD")


def round_trip(entry, seed, epoch, offset):
    order = NAMES[offset:] + NAMES[:offset]
    row = play(seed, epoch, tuple(entry if n == "paar" else n for n in order))
    row["offers"] = {("paar" if n == entry else n): a for n, a in row["offers"].items()}
    return row


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    freeze = freeze_id()
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        entry, setup = measure(build, args.archive, work)
        plan = draw(freeze)
        setup["library_sha256"] = sha256((work / "paar.so").read_bytes()).hexdigest()
        with args.out.open("x") as log:
            print(json.dumps({"plan": plan, "build": setup}), file=log, flush=True)
            for i, epoch in enumerate(plan["epochs"]):
                row, total = measure(round_trip, entry, plan["seed"], epoch, i % len(NAMES))
                print(json.dumps({**row, "total": total}), file=log, flush=True)


if __name__ == "__main__":
    main()
