"""Summarize all work, including unsuccessful attempts and missed targets."""

import json
from math import ceil
from statistics import mean, median

from .bench import MODES, ROOT, ranks
from .search import BUDGET


def read(name):
    return list(map(json.loads, (ROOT / name).read_text().splitlines()))


def stats(rows):
    wall = sorted(r["wall"] for r in rows)
    attempts = [a for r in rows for a in r["attempts"]]
    checks = attempts + [r["ref"] for r in rows]
    estimates = [t for a in attempts for t in a["trace"]]
    ratios = [r["ratio"] for r in rows if r["winner"]]
    hits = sum(r["hit"] for r in rows)
    cpu = sum(r["cpu"] for r in rows)
    return {
        "n": len(rows),
        "p50": median(wall),
        "p95": wall[ceil(0.95 * len(rows)) - 1],
        "wall": sum(wall),
        "cpu": cpu,
        "session": sum(r.get("session_cpu", 0) for r in rows),
        "miner_cpu": sum(r["miner_cpu"] for r in rows),
        "cpu/accepted": cpu / len(ratios) if ratios else None,
        "cpu/hit": cpu / hits if hits else None,
        "wall/hit": sum(wall) / hits if hits else None,
        "accepted": len(ratios),
        "hit": hits,
        "mean_ratio": mean(ratios) if ratios else None,
        "attempts": len(attempts),
        "estimates": len(estimates),
        "failures": sum(not a["valid"] for a in checks) + sum(t[1] is None for t in estimates),
        "over": sum(r["cpu"] > BUDGET for r in rows),
        "verification": sum(a["verify_s"] for a in checks),
        "solve": sum(a["solve_s"] for a in attempts),
        "dispatch_less_solve": sum(a["dispatch_s"] - a["solve_s"] for a in attempts),
    }


def main():
    history = json.loads((ROOT / "training.json").read_text())
    print(ranks(history))
    print("train", sum(a["cpu"] for a in history), sum(a["wall"] for a in history))
    rows = read("results.jsonl")
    for cold in (True, False, None):
        print({True: "cold", False: "warm", None: "pooled"}[cold])
        for mode in MODES:
            group = [r for r in rows if r["mode"] == mode and (cold is None or cold == r["cold"])]
            if group:
                print(
                    mode, " ".join(f"{k}={v:.4f}" for k, v in stats(group).items() if v is not None)
                )
    for mode in MODES:
        print(
            "matched blocks 0-7",
            mode,
            stats([r for r in rows if r["block"] < 8 and r["mode"] == mode]),
        )
    for cold in (True, False, None):

        def select(arm, cold=cold):
            return stats(
                [r for r in rows if r["mode"] == arm and (cold is None or cold == r["cold"])]
            )

        ipc = select("ipc")
        for other in ("broadcast", "central"):
            baseline = select(other)
            print(
                "IPC savings vs",
                other,
                "cold",
                cold,
                {
                    k: round(100 * (1 - ipc[k] / baseline[k]), 2)
                    for k in ("p50", "p95", "wall", "cpu/accepted", "cpu/hit")
                },
            )
    for cid in sorted({r["id"] for r in rows}):
        print(cid)
        for mode in MODES:
            group = [r for r in rows if r["mode"] == mode and r["id"] == cid]
            if group:
                print(
                    mode,
                    {(r["winner"], r["ratio"], len(r["attempts"])) for r in group},
                    round(mean(r["cpu"] for r in group), 3),
                )
    print("pilot, excluded", stats(read("pilot.jsonl")))
    stream = read("stream.jsonl")
    for mode in MODES[:3]:
        group = [r for r in stream if r["mode"] == mode]
        print("stream", mode, "primer", group[0]["cpu"], group[0]["wall"], "warm", stats(group[1:]))


if __name__ == "__main__":
    main()
