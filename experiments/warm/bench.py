"""Run from repository root via python -m experiments.warm.bench."""

import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import mean
from time import perf_counter as now

from rtlforge.challenges import ALL_FAMILIES, generate_challenge
from rtlforge.challenges.private import validation_challenge
from rtlforge.verifier import verify_rtl

from .search import BUDGET, SEED, TARGET, TEST, TRAIN, cpu, credits, names, solve, valid

ROOT = Path(__file__).parent
MODES = ["broadcast", "ipc", "central", "blind", "full"]


def check(c, name, code, **info):
    start = now()
    v = verify_rtl(c, code)
    data = v.model_dump(
        include={
            "stage_failed",
            "gate_count",
            "logic_depth",
            "ppa_cost",
            "structural_hash",
            "sim_time_ms",
            "synth_time_ms",
        }
    )
    return v, dict(name=name, verify_s=now() - start, valid=valid(v), **data, **info)


def train():
    rows = []
    for family in ALL_FAMILIES:
        for epoch in TRAIN:
            start, before = now(), cpu()
            c = validation_challenge(generate_challenge(SEED, epoch, family))
            ref, info = check(c, "ref", c.baseline_rtl)
            assert valid(ref)
            attempts = []
            for name in names(family):
                item = solve(c.public_spec, name)
                v, data = check(c, name, item.pop("rtl"), **item)
                data["ratio"] = v.ppa_cost / ref.ppa_cost if valid(v) else None
                attempts.append(data)
            rows.append(
                {
                    "family": family,
                    "epoch": epoch,
                    "id": c.public_spec.challenge_id,
                    "ref": info,
                    "attempts": attempts,
                    "wall": now() - start,
                    "cpu": cpu() - before,
                }
            )
    return rows


def ranks(history, *, prune=False):
    result = {}
    for family in ALL_FAMILIES:
        rows = [r for r in history if r["family"] == family]
        if [r["epoch"] for r in rows] != list(TRAIN):
            raise ValueError("Wrong training split")

        def key(name, rows=rows):
            trials = [a for r in rows for a in r["attempts"] if a["name"] == name]
            ratios = [a["ratio"] or 2 for a in trials]
            return (
                sum(x > TARGET for x in ratios),
                mean(ratios),
                mean(a["verify_s"] for a in trials),
            )

        order = sorted(names(family), key=key)
        if prune:
            improving = {
                a["name"]
                for r in rows
                for a in r["attempts"]
                if a["valid"]
                and a["ratio"] is not None
                and 0 < a["ratio"] < 1
                and a["structural_hash"] != r["ref"]["structural_hash"]
            }
            order = [name for name in order if name in improving] or order
        result[family] = order
    return result


class Validator:
    def __init__(self, mode, order):
        self.mode = mode
        self.order = order
        self.pool = ThreadPoolExecutor(max_workers=2)
        self.miners = []
        self.used = [0, 0]
        if mode in ("ipc", "broadcast"):
            self.miners = [
                subprocess.Popen(
                    [sys.executable, "-m", "experiments.warm.search"],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    text=True,
                )
                for _ in range(2)
            ]
            self.used = [float(m.stdout.readline()) for m in self.miners]

    def close(self):
        self.pool.shutdown()
        for miner in self.miners:
            miner.stdin.close()
            if miner.wait():
                raise RuntimeError("worker failed")

    def consumed(self):
        return cpu() + sum(self.used)

    def attempt(self, c, name, lane):
        start = now()
        if self.miners:
            worker = self.miners[lane]
            print(json.dumps([c.public_spec.model_dump(), name]), file=worker.stdin, flush=True)
            item = json.loads(worker.stdout.readline())
            self.used[lane] = item.pop("worker_cpu")
        else:
            item = solve(c.public_spec, name)
        dispatch = now() - start
        return check(c, name, item.pop("rtl"), lane=lane, dispatch_s=dispatch, **item)

    def run(self, family, epoch, before, seed=SEED):
        c = validation_challenge(generate_challenge(seed, epoch, family))
        attempts = []
        if self.mode == "broadcast":
            ref, info = check(c, "ref", c.baseline_rtl)
            for i, name in enumerate(("opt", "sweep")):
                if valid(ref) and self.consumed() - before < BUDGET:
                    attempts.append(self.attempt(c, name, i))
        else:
            order = names(family) if self.mode == "blind" else self.order[family]
            future = self.pool.submit(check, c, "ref", c.baseline_rtl)
            attempts.append(self.attempt(c, order[0], 0))
            ref, info = future.result()
            for i in range(1, len(order), 2):
                if not valid(ref) or self.consumed() - before >= BUDGET:
                    break
                if self.mode != "full" and any(
                    valid(v) and v.ppa_cost <= TARGET * ref.ppa_cost for v, _ in attempts
                ):
                    break
                wave = [
                    self.pool.submit(self.attempt, c, n, j % 2)
                    for j, n in enumerate(order[i : i + 2], i)
                ]
                attempts.extend(f.result() for f in wave)
        accepted = [
            (v.ppa_cost, a["name"])
            for v, a in attempts
            if valid(ref)
            and valid(v)
            and v.ppa_cost < ref.ppa_cost
            and v.structural_hash != ref.structural_hash
        ]
        cost, winner = min(accepted, default=(None, None))
        ratio = cost / ref.ppa_cost if winner else None
        return {
            "id": c.public_spec.challenge_id,
            "family": family,
            "epoch": epoch,
            "params": c.public_spec.parameters,
            "vectors": c.num_test_vectors,
            "ref": info,
            "attempts": [a for _, a in attempts],
            "winner": winner,
            "ratio": ratio,
            "hit": ratio is not None and ratio <= TARGET,
            "credits": credits(ref, [(a["name"], v) for v, a in attempts]),
        }


def session(mode):
    order = ranks(
        json.loads((ROOT / "training.json").read_text()), prune=mode.startswith("pruned-")
    )
    validator = Validator(mode.removeprefix("pruned-"), order)
    before = 0
    try:
        for line in sys.stdin:
            family, epoch, *seed = json.loads(line)
            row = validator.run(family, epoch, before, *seed)
            if seed:
                row["seed"] = seed[0]
            after = validator.consumed()
            row.update(cpu=after - before, miner_total=sum(validator.used))
            print(json.dumps(row), flush=True)
            before = after
    finally:
        validator.close()


def batch(mode, cases, block):
    start = now()
    before = cpu()
    rows = []
    with subprocess.Popen(
        [sys.executable, "-m", "experiments.warm.bench", mode],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as p:
        prev = 0
        for i, case in enumerate(cases):
            if i:
                start = now()
            print(json.dumps(case), file=p.stdin, flush=True)
            row = json.loads(p.stdout.readline())
            row.update(
                mode=mode,
                block=block,
                cold=i == 0,
                wall=now() - start,
                miner_cpu=row["miner_total"] - prev,
            )
            prev = row.pop("miner_total")
            rows.append(row)
        p.stdin.close()
        if p.wait():
            raise RuntimeError("validator failed")

    rows[-1]["session_cpu"] = cpu() - before
    for row in rows:
        print(json.dumps(row, separators=(",", ":")), flush=True)


def benchmark():
    cases = [(f, e) for e in TEST for f in ALL_FAMILIES]
    for block in range(2 * len(cases)):
        cold = block % len(cases)
        warm = (cold + (3 if block < len(cases) else 5)) % len(cases)
        modes = MODES[:3]
        if block < len(cases):
            modes += MODES[3:]
        pivot = block % len(modes)
        for mode in modes[pivot:] + modes[:pivot]:
            batch(mode, [cases[cold], cases[warm]], block)


if __name__ == "__main__":
    if len(sys.argv) == 1:
        benchmark()
    elif sys.argv[1] == "stream":
        # Keep each arm alive for two complete passes after a common cold primer.
        cases = [(f, e) for e in TEST for f in ALL_FAMILIES]
        for mode in MODES[:3]:
            batch(mode, [cases[-1], *cases, *cases], 16)
    elif sys.argv[1] == "train":
        print(json.dumps(train(), indent=2))
    else:
        session(sys.argv[1])
