"""Anti-gaming PPA incentive scoring, duplicate suppression, and EMA weight smoothing."""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field

from rtlforge.protocol import MinerSubmissionRecord, VerificationResult


@dataclass(frozen=True)
class ScoringConfig:
    """Hyperparameters governing RTLForge Pareto PPA scoring and EMA smoothing."""

    pareto_gamma: float = 2.5
    ema_alpha: float = 0.35

    def __post_init__(self):
        if not 0 < self.pareto_gamma < math.inf or not 0 < self.ema_alpha <= 1:
            raise ValueError("Expected finite positive exponent and EMA alpha in (0, 1]")


@dataclass(frozen=True)
class RawSubmission:
    """Verified miner submission before epoch-level deduplication and scoring."""

    uid: int
    hotkey: str
    solver_name: str
    submitted_at_ns: int
    verification: VerificationResult
    rtl_code: str | None = None


def compute_pareto_score(
    ppa_cost: float,
    baseline_ppa_cost: float,
    config: ScoringConfig = ScoringConfig(),
) -> float:
    """Reward strictly positive savings without saturating at a fixed cost ratio."""
    if not (math.isfinite(baseline_ppa_cost) and 0 < ppa_cost < baseline_ppa_cost):
        return 0.0
    return ((baseline_ppa_cost - ppa_cost) / baseline_ppa_cost) ** config.pareto_gamma


def score_epoch_submissions(
    submissions: list[RawSubmission],
    baseline_ppa_cost: float,
    config: ScoringConfig = ScoringConfig(),
) -> list[MinerSubmissionRecord]:
    """Share each improving cost tier across hashes, then across equal-hash claims."""
    records = [MinerSubmissionRecord(**vars(s)) for s in sorted(submissions, key=lambda s: s.uid)]
    if len({r.uid for r in records}) != len(records) or any(r.uid < 0 for r in records):
        return records
    groups = defaultdict(lambda: defaultdict(list))
    costs = {}
    for r in records:
        v = r.verification
        if not v.passed or v.stage_failed or not v.structural_hash or v.ppa_cost is None:
            continue
        cost = v.ppa_cost
        if not compute_pareto_score(cost, baseline_ppa_cost, config):
            continue
        if costs.setdefault(v.structural_hash, cost) != cost:
            return records  # inconsistent evidence
        groups[cost][v.structural_hash].append(r)

    # At most 5/21 of round credit can go to strictly inferior costs combined.
    for cost, multiplier in zip(sorted(groups), (1, 0.25, 0.0625)):
        tier = groups[cost]
        mass = multiplier * compute_pareto_score(cost, baseline_ppa_cost, config)
        for claims in tier.values():
            for r in claims:
                r.is_duplicate = len(claims) > 1
                r.raw_score = mass / len(tier) / len(claims)
    total = math.fsum(r.raw_score for r in records)
    if total > 0 and math.isfinite(total):
        for r in records:
            r.normalized_weight = r.raw_score / total
    return records


def _normalize(weights: dict[int, float]) -> dict[int, float]:
    if any(not math.isfinite(w) or w < 0 for w in weights.values()):
        return {}
    total = sum(weights.values())
    if not math.isfinite(total) or total <= 0:
        return {}
    return {u: weights[u] / total for u in sorted(weights)}


@dataclass
class MovingAverageWeightTracker:
    """Display EMA only. Chain proposals use unsmoothed current-round weights."""

    alpha: float = 0.35
    weights: dict[int, float] = field(default_factory=dict)
    _current: dict[int, float] = field(default_factory=dict, init=False)

    def update(self, records: list[MinerSubmissionRecord]) -> dict[int, float]:
        """Drop history for missing, invalid or unpaid entries, including empty rounds."""
        current = {r.uid: r.normalized_weight for r in records}
        if (
            len(current) != len(records)
            or any(
                r.uid < 0
                or (
                    r.normalized_weight
                    and (
                        not r.verification.passed
                        or not r.verification.structural_hash
                        or r.verification.stage_failed
                        or not 0 < r.raw_score < math.inf
                    )
                )
                for r in records
            )
            or not math.isclose(sum(current.values()), 1.0, abs_tol=1e-6)
        ):
            current = {}
        self._current = _normalize(current)
        self.weights = {
            r.uid: (
                (1 - self.alpha) * self.weights.get(r.uid, 0.0) + self.alpha * self._current[r.uid]
                if self._current.get(r.uid)
                else 0.0
            )
            for r in records
        }
        normalized = self.normalized_weights()
        for r in records:
            r.ema_weight = normalized[r.uid]
        return normalized

    def normalized_weights(self) -> dict[int, float]:
        return _normalize(self.weights) or dict.fromkeys(self.weights, 0.0)

    def to_subtensor_payload(self) -> tuple[list[int], list[float]]:
        norm = _normalize(self._current)
        uids = [u for u, w in norm.items() if w > 0]
        return uids, [norm[u] for u in uids]
