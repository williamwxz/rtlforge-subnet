"""Run once after contributor review. Never pass private vectors to a generator."""

import argparse
import json
import re
import subprocess
import sys
import tempfile
from hashlib import sha256
from pathlib import Path
from time import perf_counter

from experiments.warm import prune
from experiments.warm.bench import ROOT, ranks
from experiments.warm.search import SEED, TEST, TRAIN, cpu, valid
from rtlforge.challenges import ALL_FAMILIES, generate_challenge
from rtlforge.challenges.private import validation_challenge
from rtlforge.verifier import verify_rtl

from .worker import NEW


def key(family, params):
    return json.dumps([family, params], sort_keys=True, separators=(",", ":"))


def exclusions(declared):
    seen = {}

    def add(f, e, s, reason):
        spec = generate_challenge(s, e, f).public_spec
        seen.setdefault(key(f, spec.parameters), reason)

    for f in ALL_FAMILIES:
        for i in TRAIN + TEST:
            add(f, i, SEED, "warm")
        for i in range(8):
            add(f, i, f"0xrtlforge2026_demo_{i}", "demo")
    for block in range(4):
        for case in prune.cases(block):
            add(*case, "pruning")
    for r in json.loads((ROOT.parent / "competition/cases.json").read_text()):
        seen.setdefault(key(r["family"], r["parameters"]), "competition")
    for r in declared:
        f = r["family"]
        if f not in ALL_FAMILIES:
            raise ValueError("unknown development family")
        if "parameters" in r:
            seen.setdefault(key(f, r["parameters"]), "declared")
        else:
            add(f, r["epoch"], r["seed"], "declared")
    return seen


def draw(shas, declared):
    if len(shas) != 3 or not all(re.fullmatch("[0-9a-f]{40}", s) for s in shas):
        raise ValueError("Expected three full commit IDs")
    seed = sha256(("rtlforge:diversity:v1:primary:" + ":".join(shas)).encode()).hexdigest()
    seen = exclusions(declared)
    chosen = []
    rejected = []
    for f in ALL_FAMILIES:
        n = 0
        for i in range(10000):
            spec = generate_challenge(seed, i, f).public_spec
            k = key(f, spec.parameters)
            if k in seen:
                rejected.append([spec.challenge_id, seen[k]])
                continue
            seen[k] = spec.challenge_id
            chosen.append([f, i])
            n += 1
            if n == 12:
                break
        if n != 12:
            raise RuntimeError("insufficient unique parameters")
    return {
        "shas": dict(zip(NEW, shas, strict=True)),
        "seed": seed,
        "cases": chosen,
        "declared": declared,
        "rejected": rejected,
    }


def offer(name, spec):
    with tempfile.TemporaryDirectory() as work:
        try:
            p = subprocess.run(
                [sys.executable, "-m", "experiments.diversity.worker", name],
                cwd=work,
                env={
                    "PYTHONPATH": str(ROOT.parents[1]),
                    "PYTHONHASHSEED": "0",
                    "PYTHONDONTWRITEBYTECODE": "1",
                    "LC_ALL": "C",
                },
                input=spec.model_dump_json().encode(),
                capture_output=True,
                timeout=5,
                check=True,
            )
            return json.loads(p.stdout)
        except subprocess.TimeoutExpired:
            return {"status": "wall_limit"}
        except (subprocess.CalledProcessError, ValueError):
            return {"status": "worker_error"}


def measure(fn, *args):
    start, before = perf_counter(), cpu()
    result = fn(*args)
    return result, {"wall": perf_counter() - start, "cpu": cpu() - before}


def check(c, rtl):
    v, t = measure(verify_rtl, c, rtl)
    return {
        "status": "pass" if valid(v) else "failed",
        "verify": t,
        "sha256": sha256(rtl.encode()).hexdigest(),
        "result": v.model_dump(exclude={"error_message", "cell_counts"}),
    }


def task(seed, family, epoch, order, index):
    c, setup = measure(lambda: validation_challenge(generate_challenge(seed, epoch, family)))
    s = c.public_spec
    ref = check(c, c.baseline_rtl)
    if ref["status"] != "pass":
        raise RuntimeError(f"Invalid reference {s.challenge_id}: {ref}")
    offset = index % len(order)
    records = {}
    for name in order[offset:] + order[:offset]:
        item, t = measure(offer, name, s)
        if item["status"] == "offered":
            item.update(check(c, item.pop("rtl")))
        records[name] = {**item, "generate": t}
    return {
        "id": s.challenge_id,
        "family": family,
        "epoch": epoch,
        "params": s.parameters,
        "vectors": c.num_test_vectors,
        "setup": setup,
        "ref": ref,
        "order": order,
        "offers": records,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("shas", nargs=3)
    parser.add_argument("--declared", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    # Only allow the reviewed source bytes at the frozen commits.
    for name, sha in zip(NEW, args.shas, strict=True):
        path = Path(f"experiments/diversity/{name}.py")
        if not re.fullmatch("[0-9a-f]{40}", sha) or path.read_bytes() != subprocess.check_output(
            ["git", "--no-lazy-fetch", "show", f"{sha}:{path}"]
        ):
            raise ValueError(f"Mismatch: {name}")
    order = ranks(json.loads((ROOT / "training.json").read_text()))
    plan = draw(args.shas, json.loads(args.declared.read_text()))
    with args.out.open("x") as log:
        print(json.dumps(plan), file=log, flush=True)
        for i, (family, epoch) in enumerate(plan["cases"]):
            row = task(plan["seed"], family, epoch, order[family] + list(NEW), i)
            print(json.dumps(row), file=log, flush=True)


if __name__ == "__main__":
    main()
