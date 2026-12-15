"""Off-chain comparisons on trusted measurements, never on miner-declared metrics."""

from collections import defaultdict
from fractions import Fraction
from itertools import combinations
from math import fsum

from experiments.warm.search import credits, valid
from rtlforge.incentive import RawSubmission, score_epoch_submissions
from rtlforge.protocol import VerificationResult
from rtlforge.verifier import compute_ppa_cost


def complete(v):
    return valid(v) and v.ppa_cost == compute_ppa_cost(v.gate_count, v.logic_depth)


def award(ref, offers):
    if not complete(ref):
        return {}
    seen = {ref.structural_hash: (ref.gate_count, ref.logic_depth)}
    groups = defaultdict(lambda: defaultdict(list))
    for name, v in offers.items():
        if not valid(v):
            continue
        point = (v.gate_count, v.logic_depth)
        if not complete(v) or seen.setdefault(v.structural_hash, point) != point:
            return {}
        groups[point][v.structural_hash].append(name)
    if not groups:
        return {}
    paid = defaultdict(Fraction)
    for area in (8, 5, 2):
        ratios = {
            p: (
                area * Fraction(p[0], ref.gate_count)
                + (10 - area) * Fraction(p[1], ref.logic_depth)
            )
            / 10
            for p in groups
        }
        cost = min(ratios.values())
        if cost >= Fraction(99, 100):
            continue
        winners = [p for p in groups if ratios[p] == cost]
        mass = (Fraction(99, 100) - cost) / (3 * len(winners))
        for p in winners:
            for claims in groups[p].values():
                for name in claims:
                    paid[name] += mass / (len(groups[p]) * len(claims))
    return dict(paid)


def ledgers(ref, offers):
    if not complete(ref):
        return {k: {} for k in ("preferences", "sequential", "production")}
    records = score_epoch_submissions(
        [RawSubmission(i, n, n, i, v) for i, (n, v) in enumerate(offers.items())], ref.ppa_cost
    )
    return {
        "preferences": {n: float(v) for n, v in award(ref, offers).items()},
        "sequential": credits(ref, offers.items()),
        "production": {r.solver_name: r.raw_score for r in records if r.raw_score},
    }


def normalize(paid):
    total = fsum(paid.values())
    return {n: v / total for n, v in paid.items()} if total else {}


def best(ref, offers):
    if not complete(ref):
        return None
    return min([ref.ppa_cost] + [v.ppa_cost for v in offers.values() if complete(v)])


def probes(ref, offers):
    """Return per-round maxima over all pairs, with identities distinct from methods."""
    original = ledgers(ref, offers)
    result = {k: {} for k in original}

    def trial(label, alternative, members=(), extra=()):
        for rule, paid in ledgers(ref, alternative).items():
            base = original[rule]
            old, new = normalize(base), normalize(paid)

            def record(metric, gain, rule=rule):
                key = label + "_" + metric
                result[rule][key] = max(result[rule].get(key, 0), gain)

            record("raw_inflation", fsum(paid.values()) - fsum(base.values()))
            if members:
                record(
                    "share_gain",
                    fsum(new.get(n, 0) for n in (*members, *extra))
                    - fsum(old.get(n, 0) for n in members),
                )
            else:
                record(
                    "shift", max((abs(old.get(n, 0) - new.get(n, 0)) for n in offers), default=0)
                )

    trial("reverse", dict(reversed(offers.items())))
    trial("invalid", {**offers, "bad": VerificationResult(passed=False, stage_failed="simulation")})
    # Renaming alone preserves insertion order, while reversing changes UID and polling order.
    rename = dict(zip(offers, reversed(offers), strict=True))
    swapped = ledgers(ref, {rename[n]: v for n, v in offers.items()})
    for rule, paid in original.items():
        new = normalize(swapped[rule])
        old = normalize(paid)
        result[rule]["rename_shift"] = max(
            (abs(old.get(n, 0) - new.get(rename[n], 0)) for n in offers), default=0
        )
    good = [n for n, v in offers.items() if complete(v)]
    if not good:
        return result
    leader = min(good, key=lambda n: offers[n].ppa_cost)
    copies = {f"copy{i}": offers[leader] for i in range(3)}
    trial("self_clone", {**offers, **copies}, (leader,), copies)
    trial("copy_first", {**copies, **offers}, tuple(copies))
    for pair in combinations(offers, 2):
        for n in pair:
            trial("withhold", {k: v for k, v in offers.items() if k != n}, pair)
            if leader not in pair:
                trial("collude", {**offers, n: offers[leader]}, pair)
    return result
