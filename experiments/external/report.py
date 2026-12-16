"""Check archived production scores and summarize all scheduled slots."""

import json
import sys
from collections import Counter
from statistics import mean

from experiments.diversity.ledger import complete
from rtlforge.challenges import generate_challenge
from rtlforge.incentive import RawSubmission, score_epoch_submissions
from rtlforge.protocol import VerificationResult

from .run import FAMILY, ROSTER, draw


def summarize(plan, rows):
    if plan != draw(plan["freeze"]) or [r["epoch"] for r in rows] != plan["epochs"]:
        raise ValueError("wrong draw or missing rows")
    stats = {n: Counter() for n in ROSTER}
    costs = {n: [] for n in ROSTER}
    paired = Counter()
    for r in rows:
        spec = generate_challenge(plan["seed"], r["epoch"], FAMILY).public_spec
        if r["id"] != spec.challenge_id or set(r["offers"]) != set(ROSTER):
            raise ValueError("wrong case or roster")
        submissions = []
        for i, (name, item) in enumerate(r["offers"].items()):
            v = VerificationResult.model_validate(item["result"])
            submissions.append(RawSubmission(i, name, name, 0, v))
            if v.passed and (not complete(v) or not item["opened"]):
                raise ValueError("incomplete validation")
            gen = item["generate"]
            s = stats[name]
            s["slots"] += 1
            s["opened"] += item["opened"]
            s["pass" if v.passed else f"failed_{v.stage_failed}"] += 1
            s[gen.get("status", "no_worker")] += 1
            s["worker_cpu"] += gen.get("worker_cpu", 0)
            s["solve_cpu"] += gen.get("solve_cpu", 0)
            s["max_solve_cpu"] = max(s["max_solve_cpu"], gen.get("solve_cpu", 0))
            s["verification_ms"] += v.sim_time_ms + v.synth_time_ms
            s["raw"] += item["raw"]
            s["weights"] += item["weight"]
            ratio = v.ppa_cost / r["ref"] if v.passed else 1.0
            costs[name].append(min(1.0, ratio))
            s["improved"] += ratio < 1
        for rec in score_epoch_submissions(submissions, r["ref"]):
            item = r["offers"][rec.solver_name]
            if (rec.raw_score, rec.normalized_weight) != (item["raw"], item["weight"]):
                raise ValueError("score mismatch")
        bad = r["offers"]["invalid"]
        if (
            not bad["opened"]
            or bad["result"]["stage_failed"] != "simulation"
            or bad["raw"]
            or bad["weight"]
        ):
            raise ValueError("invalid control failed")
        current = costs["blossom"][-1]
        others = {n: costs[n][-1] for n in ("opt", "marlin", "e0", "greedy")}
        others["best_incumbent"] = min(others[n] for n in ("opt", "marlin", "e0"))
        for n, cost in others.items():
            result = "win" if current < cost else "loss" if current > cost else "tie"
            paired[f"{n}_{result}"] += 1
        paired["distinct_from_greedy"] += (
            r["offers"]["blossom"]["sha256"] != r["offers"]["greedy"]["sha256"]
        )
    for n, s in stats.items():
        s["mean_fallback_ratio"] = mean(costs[n])
        s["mean_weight"] = s["weights"] / len(rows)
    return {
        "rounds": len(rows),
        "slots": len(rows) * len(stats),
        "stats": stats,
        "paired": paired,
        "cpu": sum(r["total"]["cpu"] for r in rows),
        "wall": sum(r["total"]["wall"] for r in rows),
    }


if __name__ == "__main__":
    with open(sys.argv[1]) as log:
        print(
            json.dumps(
                summarize(json.loads(next(log)), list(map(json.loads, log))),
                indent=2,
                sort_keys=True,
            )
        )
