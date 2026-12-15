"""Replay the same checked offers with separate availability and reward controls."""

import json
import sys
from collections import Counter, defaultdict
from math import ceil, fsum
from pathlib import Path
from statistics import median

from experiments.warm.bench import ROOT
from rtlforge.protocol import VerificationResult

from .ledger import award, best, complete, ledgers, normalize, probes
from .worker import NEW


def unpack(item):
    if "result" not in item:
        return VerificationResult(passed=False, stage_failed=item["status"])
    v = VerificationResult.model_validate(item["result"])
    if (item["status"] == "pass") != complete(v):
        raise ValueError("Inconsistent verification")
    return v


def value(ref, offers):
    return float(sum(award(ref, offers).values()))


def analyze(rows):
    arms = defaultdict(list)
    solvers = defaultdict(Counter)
    rewards = defaultdict(Counter)
    raw = defaultdict(Counter)
    stress = defaultdict(lambda: defaultdict(list))
    for r in rows:
        ref = unpack(r["ref"])
        if not complete(ref):
            raise ValueError("Unusable reference")
        labels = r["order"]
        incumbent = labels[:-3]
        if (
            labels[-3:] != list(NEW)
            or len(set(labels)) != len(labels)
            or set(labels) != r["offers"].keys()
        ):
            raise ValueError("Wrong roster")
        offers = {n: unpack(r["offers"][n]) for n in labels}
        for arm, names in {
            "incumbent": incumbent,
            "new": NEW,
            "combined": labels,
            "central3": incumbent[:3],
            "equal": labels[::-1],
        }.items():
            pool = {n: offers[n] for n in names}
            costs = [r["setup"], r["ref"]["verify"]]
            for n in names:
                item = r["offers"][n]
                costs.append(item["generate"])
                if "verify" in item:
                    costs.append(item["verify"])
            arms[arm].append(
                {
                    "ratio": best(ref, pool) / ref.ppa_cost,
                    "value": value(ref, pool),
                    "slots": len(pool),
                    "cpu": fsum(c["cpu"] for c in costs),
                    "wall": fsum(c["wall"] for c in costs),
                    "checked": sum("verify" in r["offers"][n] for n in names),
                }
            )
        if arms["combined"][-1] != arms["equal"][-1]:
            raise AssertionError("Equal-access mismatch")
        for n, v in offers.items():
            m = solvers[n]
            item = r["offers"][n]
            m["slots"] += 1
            m[item["status"]] += 1
            m["generate_cpu"] += item["generate"]["cpu"]
            m["verify_cpu"] += item.get("verify", {}).get("cpu", 0)
            m["solve_cpu"] += item.get("solve_cpu", 0)
            if complete(v):
                m[
                    "better"
                    if v.ppa_cost < ref.ppa_cost
                    else "tie"
                    if v.ppa_cost == ref.ppa_cost
                    else "worse"
                ] += 1
            rest = {k: x for k, x in offers.items() if k != n}
            delta = (best(ref, rest) - best(ref, offers)) / ref.ppa_cost
            gain = value(ref, offers) - value(ref, rest)
            m["unique_best"] += int(delta > 0)
            m["ratio_gain_sum"] += delta
            m["value_gain_sum"] += gain
            m["unique_value"] += int(gain > 0)
        for rule, paid in ledgers(ref, offers).items():
            rewards[rule].update(normalize(paid))
            raw[rule].update(paid)
        for rule, tests in probes(ref, offers).items():
            for metric, diff in tests.items():
                stress[rule][metric].append(diff)
    out = {"arms": {}, "solvers": solvers, "rewards": {}, "comparisons": {}}
    for arm, data in arms.items():
        count = len(data)
        times = sorted(d["wall"] for d in data)
        improved = sum(d["ratio"] < 1 for d in data)
        cpu = sum(d["cpu"] for d in data)
        out["arms"][arm] = {
            "slots": sum(d["slots"] for d in data),
            "checked": sum(d["checked"] for d in data),
            "improved": improved,
            "cpu": cpu,
            "cpu_per_improvement": cpu / improved if improved else None,
            "elapsed": sum(times),
            "mean": sum(times) / count,
            "median": median(times),
            "p95": times[ceil(0.95 * count) - 1],
            "mean_ratio": sum(d["ratio"] for d in data) / count,
            "mean_value": sum(d["value"] for d in data) / count,
        }
    for a, b in (("combined", "incumbent"), ("new", "central3"), ("new", "incumbent")):
        pairs = list(zip(arms[a], arms[b], strict=True))
        out["comparisons"][a + " vs " + b] = {
            "lower": sum(x["ratio"] < y["ratio"] for x, y in pairs),
            "higher": sum(x["ratio"] > y["ratio"] for x, y in pairs),
            "equal": sum(x["ratio"] == y["ratio"] for x, y in pairs),
            "new_winner": sum(x["ratio"] < 1 == y["ratio"] for x, y in pairs),
            "preference_gain": sum(x["value"] > y["value"] for x, y in pairs),
        }
    for rule, counts in rewards.items():
        shares = normalize(counts)
        out["rewards"][rule] = {
            "raw": raw[rule],
            "average": {k: v / len(rows) for k, v in counts.items()},
            "largest": max(shares.values(), default=0),
            "effective": 1 / fsum(x * x for x in shares.values()) if shares else 0,
            "stress": {
                k: {"max": max(ds), "affected": sum(d > 1e-12 for d in ds), "tested": len(ds)}
                for k, ds in stress[rule].items()
            },
        }
    return out


def report(path):
    from rtlforge.challenges import generate_challenge

    from .run import draw, ranks

    plan, *rows = map(json.loads, path.read_text().splitlines())
    if plan != draw([plan["shas"][n] for n in NEW], plan["declared"]) or plan["cases"] != [
        [r["family"], r["epoch"]] for r in rows
    ]:
        raise ValueError("Wrong or incomplete split")
    order = ranks(json.loads((ROOT / "training.json").read_text()))
    for row in rows:
        spec = generate_challenge(plan["seed"], row["epoch"], row["family"]).public_spec
        if (row["id"], row["params"], row["order"]) != (
            spec.challenge_id,
            spec.parameters,
            order[spec.family] + list(NEW),
        ):
            raise ValueError("Unexpected parameters or roster")
    result = analyze(rows)
    result["historical_training_cpu"] = sum(
        t["cpu"] for t in json.loads((ROOT / "training.json").read_text())
    )
    return result


if __name__ == "__main__":
    print(json.dumps(report(Path(sys.argv[1])), indent=2))
