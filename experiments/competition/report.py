"""Report charged compute, winner coverage and gate/depth frontiers from measured attempts."""

import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

from rtlforge.protocol import VerificationResult

from .incentives import replay

SINGLE = ("ev0", "ev1", "ev2", "ev3")
POOL = ("ev0", "ev1", "opt", "word")


def exact(r):
    return r.get("secondary", r["proof"]) == "proved"


def time_sum(rows, phases, unit):
    return sum(r.get(k + "_" + unit, 0) for r in rows for k in phases.split())


def frontier(rows):
    designs = [r for r in rows if exact(r)]
    return [
        r["strategy"]
        for r in designs
        if not any(
            a["gates"] <= r["gates"]
            and a["depth"] <= r["depth"]
            and (a["gates"], a["depth"]) != (r["gates"], r["depth"])
            for a in designs
        )
    ]


def compete(tested, base):
    entries = [
        (
            i,
            VerificationResult(
                passed=exact(r), ppa_cost=r.get("cost"), structural_hash=r.get("fingerprint")
            ),
        )
        for i, r in enumerate(tested)
    ]
    weights, _ = replay(entries, base)
    if not any(weights.values()):
        return None
    return tested[max(weights, key=weights.get)]


def compare(tasks, names, select, cap=20):
    wins = Counter()
    totals = Counter()
    times = []
    checks = []
    changes = []
    choices = []
    for task in tasks:
        # Replay a common CPU deadline, including verifying the reference once per case.
        ref_cpu = time_sum([task["stock"]], "verify", "cpu")
        totals["reference"] += ref_cpu
        slate = [task[key] for key in names]
        left = cap - ref_cpu - time_sum(slate, "generate search", "cpu")
        times.append(time_sum(slate, "generate search", "wall"))
        totals["search"] += time_sum(slate, "generate search", "cpu")
        tested = sorted(
            [r for r in slate if r["estimate"] and not r["proof"].startswith("search_")],
            key=lambda r: r["estimate"],
        )
        if select == "single_output":
            tested = tested[:1]
        elif select == "retry":
            tested = tested[: next((i + 1 for i, r in enumerate(tested) if exact(r)), len(tested))]
        if select == "competition":
            tested = [r for r in slate if r in tested]  # validator requests in fixed UID order
        complete = []
        for trial in tested:
            left -= time_sum([trial], "verify formal secondary", "cpu")
            if left < 0:
                break
            complete.append(trial)
        checks.append(time_sum(tested, "verify formal secondary", "wall"))
        totals["verify"] += time_sum(tested, "verify", "cpu")
        totals["formal"] += time_sum(tested, "formal secondary", "cpu")
        totals["checks"] += len(tested)
        winner = (
            compete(complete, task["stock"]["cost"])
            if select == "competition"
            else next((r for r in complete if exact(r)), None)
        )
        choices.append(winner["strategy"] if winner else "-")
        if not winner:
            wins["missing"] += 1
            continue
        delta = 100 * (1 - winner["cost"] / task["stock"]["cost"])
        changes.append(delta)
        wins["win" if delta > 0 else "loss" if delta < 0 else "tie"] += 1

    def pct(values):
        return [
            round(median(values), 3),
            round(sorted(values)[math.ceil(0.95 * len(values)) - 1], 3),
        ]

    bill = totals["reference"] + totals["search"] + totals["verify"] + totals["formal"]
    return (
        dict(wins),
        pct(times),
        pct(checks),
        [round(totals[k], 3) for k in ("search", "verify", "formal", "checks")],
        round(bill / wins["win"], 3) if wins["win"] else None,
        round(median(changes), 2) if changes else None,
        choices,
    )


def report(path):
    data = defaultdict(dict)
    rows = list(map(json.loads, path.read_text().splitlines()))
    for r in rows:
        data[r["case"]][r["strategy"]] = r
    assert len(data) == 17 and len(rows) == 120
    tasks = [t for name, t in data.items() if "_e0_" not in name]
    print(
        "primary",
        Counter(r["proof"] for r in rows),
        "secondary",
        Counter((r["method"], r["secondary"]) for r in rows if "secondary" in r),
    )
    for phase in ("generate search", "verify", "formal", "secondary"):
        print(phase, time_sum(rows, phase, "cpu"), time_sum(rows, phase, "wall"))
    print(
        "strict W/L/T/missing vs stock, solve median/p95, check median/p95, search/verify/formal CPU, checks, CPU/win, median % reduction including ties/losses among returned, winners"
    )
    for names in [("stock",), SINGLE, POOL]:
        for select in (
            ["all"] if len(names) == 1 else ["single_output", "retry", "all", "competition"]
        ):
            print(names, select, *compare(tasks, names, select))
    primary = [
        {key: {k: v for k, v in r.items() if not k.startswith("secondary")} for key, r in t.items()}
        for t in tasks
    ]
    for names in (SINGLE, POOL):
        print("unassisted SAT", names, compare(primary, names, "retry")[0])
    for cap in (4, 8, 12, 20):
        for names in (SINGLE, POOL):
            for select in ("retry", "competition"):
                print(
                    "combined CPU deadline",
                    cap,
                    names,
                    select,
                    compare(tasks, names, select, cap)[0],
                )
    for name, t in data.items():
        print(
            name,
            "frontier",
            frontier(t.values()),
            "cost (unproved marked ?)",
            " ".join(f"{key}={r.get('cost')}{'' if exact(r) else '?'}" for key, r in t.items()),
        )


if __name__ == "__main__":
    report(Path(sys.argv[1]))
