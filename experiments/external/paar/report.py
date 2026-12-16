"""Recompute production awards and paired outcomes from the sealed archive."""

import json
import sys
from collections import Counter
from statistics import mean

from experiments.diversity.ledger import complete
from rtlforge.challenges import generate_challenge
from rtlforge.incentive import RawSubmission, score_epoch_submissions
from rtlforge.protocol import VerificationResult

from .run import FAMILY, NAMES, draw


def summarize(header, rows):
    plan = header["plan"]
    if plan != draw(plan["freeze"]) or [r["epoch"] for r in rows] != plan["epochs"]:
        raise ValueError("wrong draw")
    stats = {n: Counter() for n in NAMES}
    paired = {n: Counter() for n in (*NAMES[1:-1], "portfolio")}
    best, union = [], []
    for i, row in enumerate(rows):
        spec = generate_challenge(plan["seed"], row["epoch"], FAMILY).public_spec
        j = i % len(NAMES)
        if (
            row["id"] != spec.challenge_id
            or row["policy"] != "sealed-sampled-top3-v1"
            or tuple(row["offers"]) != NAMES[j:] + NAMES[:j]
        ):
            raise ValueError("unexpected round")
        costs = {}
        submissions = []
        for uid, (n, item) in enumerate(row["offers"].items()):
            v = VerificationResult.model_validate(item["result"])
            submissions.append(RawSubmission(uid, n, n, 0, v))
            gen = item["generate"]
            if v.passed and not (
                complete(v)
                and item["opened"]
                and gen["status"] == "offered"
                and gen["solve_cpu"] <= 0.1
            ):
                raise ValueError("invalid pass")
            s = stats[n]
            s["slots"] += 1
            s["opened"] += item["opened"]
            s[gen.get("status", "no_worker")] += 1
            s["pass" if v.passed else f"failed_{v.stage_failed}"] += 1
            s["worker_cpu"] += gen.get("worker_cpu", 0)
            s["solve_cpu"] += gen.get("solve_cpu", 0)
            s["max_solve_cpu"] = max(s["max_solve_cpu"], gen.get("solve_cpu", 0))
            s["raw"] += item["raw"]
            s["weight_sum"] += item["weight"]
            costs[n] = min(1, v.ppa_cost / row["ref"]) if v.passed else 1
            s["improved"] += costs[n] < 1
            s["ratio_sum"] += costs[n]
        for rec in score_epoch_submissions(submissions, row["ref"]):
            item = row["offers"][rec.solver_name]
            if (rec.raw_score, rec.normalized_weight) != (item["raw"], item["weight"]):
                raise ValueError("score mismatch")
        bad = row["offers"]["invalid"]
        if (
            not bad["opened"]
            or bad["result"]["stage_failed"] != "simulation"
            or bad["raw"]
            or bad["weight"]
        ):
            raise ValueError("invalid control")
        costs["portfolio"] = min(costs[n] for n in NAMES[1:-1])
        best.append(costs["portfolio"])
        union.append(min(costs["portfolio"], costs["paar"]))
        for name, counts in paired.items():
            a, b = costs["paar"], costs[name]
            counts["win" if a < b else "loss" if a > b else "tie"] += 1
    for s in stats.values():
        s["mean_ratio"] = s.pop("ratio_sum") / len(rows)
        s["mean_weight"] = s.pop("weight_sum") / len(rows)
    return {
        "rounds": len(rows),
        "slots": len(rows) * len(stats),
        "stats": stats,
        "paired": paired,
        "portfolio": mean(best),
        "union": mean(union),
        "build": header["build"],
        "round_cpu": sum(r["total"]["cpu"] for r in rows),
        "round_wall": sum(r["total"]["wall"] for r in rows),
    }


if __name__ == "__main__":
    with open(sys.argv[1]) as log:
        print(
            json.dumps(
                summarize(json.loads(next(log)), list(map(json.loads, log))),
                sort_keys=True,
                indent=2,
            )
        )
