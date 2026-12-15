"""Include unsuccessful work and compare the same public tasks by ID."""

import json
from statistics import mean

from .prune import ARMS
from .report import ROOT, read, stats


def compare(new, old):
    a = {r["id"]: r for r in new}
    b = {r["id"]: r for r in old}
    if a.keys() != b.keys() or len(a) != len(new) or len(b) != len(old):
        raise ValueError("Unpaired data")
    pairs = [(a[k], b[k]) for k in a]
    return {
        "lost_acceptance": [x["id"] for x, y in pairs if y["winner"] and not x["winner"]],
        "gained_target": [x["id"] for x, y in pairs if x["hit"] and not y["hit"]],
        "lost_target": [x["id"] for x, y in pairs if y["hit"] and not x["hit"]],
        "higher": [
            x["id"] for x, y in pairs if x["winner"] and y["winner"] and x["ratio"] > y["ratio"]
        ],
        "lower": [
            x["id"] for x, y in pairs if x["winner"] and y["winner"] and x["ratio"] < y["ratio"]
        ],
        "gained_acceptance": [x["id"] for x, y in pairs if x["winner"] and not y["winner"]],
        "same_cost": sum(x["ratio"] == y["ratio"] and x["winner"] is not None for x, y in pairs),
    }


def summarize(rows, training):
    s = stats(rows)
    s["wall_mean"] = s["wall"] / len(rows)
    s["cpu/accepted+training"] = (s["cpu"] + training) / s["accepted"] if s["accepted"] else None
    s["no_gain"] = sum(
        a["valid"] and a["ppa_cost"] >= r["ref"]["ppa_cost"]
        for r in rows
        if r["ref"]["valid"]
        for a in r["attempts"]
    )
    for i in (0, 1):
        s[f"lane{i}"] = sum(
            r["credits"].get(a["name"], 0) for r in rows for a in r["attempts"] if a["lane"] == i
        )
    return s


def main():
    training = sum(r["cpu"] for r in json.loads((ROOT / "training.json").read_text()))
    rows = read("pruned.jsonl")
    if len(rows) != 176:
        raise ValueError("Expected four arms on 44 cases each")
    for cold in (True, False):
        groups = {arm: [r for r in rows if r["mode"] == arm and r["cold"] == cold] for arm in ARMS}
        totals = {}
        for arm, group in groups.items():
            s = summarize(group, training if arm != "broadcast" and not cold else 0)
            totals[arm] = s
            print(
                "primer" if cold else "warm",
                arm,
                {k: round(v, 5) for k, v in s.items() if v is not None},
            )
            if not cold:
                print(
                    "slowest three",
                    [
                        (r["id"], round(r["wall"], 3))
                        for r in sorted(group, key=lambda r: r["wall"])[-3:]
                    ],
                )
                mac = [r for r in group if r["family"] == "mac_tile"]
                print(
                    "MAC checks",
                    sum(len(r["attempts"]) for r in mac),
                    "mean CPU",
                    mean(r["cpu"] for r in mac),
                )
        for arm in ("broadcast", "ipc", "pruned-central"):
            print("against", arm, compare(groups["pruned-ipc"], groups[arm]))
            if not cold:
                print(
                    "percent saved",
                    {
                        k: round(100 * (1 - totals["pruned-ipc"][k] / totals[arm][k]), 2)
                        for k in (
                            "p50",
                            "p95",
                            "wall_mean",
                            "cpu/accepted",
                            "cpu/accepted+training",
                        )
                    },
                )


if __name__ == "__main__":
    main()
