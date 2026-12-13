"""Anti-gaming PPA incentive scoring, duplicate suppression, and EMA weight smoothing."""

from __future__ import annotations

from dataclasses import dataclass, field

from rtlforge.protocol import MinerSubmissionRecord, VerificationResult


@dataclass(frozen=True)
class ScoringConfig:
    """Hyperparameters governing RTLForge Pareto PPA scoring and EMA smoothing."""

    pareto_gamma: float = 2.5
    min_passing_score: float = 0.05
    max_raw_score: float = 25.0
    ema_alpha: float = 0.35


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
    """Compute bounded baseline-relative Pareto PPA reward.

    S(c) = clip((C_base / max(c, 1e-6)) ** gamma, min_passing_score, max_raw_score)
    """
    if ppa_cost <= 0.0 or baseline_ppa_cost <= 0.0:
        return 0.0
    ratio = baseline_ppa_cost / max(ppa_cost, 1e-6)
    raw = ratio**config.pareto_gamma
    return round(min(config.max_raw_score, max(config.min_passing_score, raw)), 6)


def score_epoch_submissions(
    submissions: list[RawSubmission],
    baseline_ppa_cost: float,
    config: ScoringConfig = ScoringConfig(),
) -> list[MinerSubmissionRecord]:
    """Score a batch of verified submissions for one epoch with anti-plagiarism deduplication.

    Rules:
    1. Any submission failing security, simulation, or synthesis scores 0.0.
    2. Within an epoch, passing submissions are ordered deterministically by
       (submitted_at_ns, uid). If two miners share the same canonical Yosys
       structural hash, only the earliest valid submission keeps its reward;
       subsequent copies are flagged `is_duplicate=True` and scored 0.0.
    3. Raw scores are normalized across all submissions to sum to 1.0 (or all 0.0 if none pass).
    """
    # Deterministic earliest-timestamp ordering for anti-plagiarism tie-breaking.
    ordered = sorted(submissions, key=lambda s: (s.submitted_at_ns, s.uid))
    seen_hashes: dict[str, str] = {}
    records_by_uid: dict[int, MinerSubmissionRecord] = {}

    for sub in ordered:
        ver = sub.verification
        if not ver.passed or ver.ppa_cost is None or ver.structural_hash is None:
            records_by_uid[sub.uid] = MinerSubmissionRecord(
                uid=sub.uid,
                hotkey=sub.hotkey,
                solver_name=sub.solver_name,
                submitted_at_ns=sub.submitted_at_ns,
                verification=ver,
                is_duplicate=False,
                raw_score=0.0,
                rtl_code=sub.rtl_code,
            )
            continue

        existing_owner = seen_hashes.get(ver.structural_hash)
        if existing_owner is not None:
            records_by_uid[sub.uid] = MinerSubmissionRecord(
                uid=sub.uid,
                hotkey=sub.hotkey,
                solver_name=sub.solver_name,
                submitted_at_ns=sub.submitted_at_ns,
                verification=ver,
                is_duplicate=True,
                duplicate_of_hotkey=existing_owner,
                raw_score=0.0,
                rtl_code=sub.rtl_code,
            )
            continue

        seen_hashes[ver.structural_hash] = sub.hotkey
        raw = compute_pareto_score(
            ppa_cost=ver.ppa_cost,
            baseline_ppa_cost=baseline_ppa_cost,
            config=config,
        )
        records_by_uid[sub.uid] = MinerSubmissionRecord(
            uid=sub.uid,
            hotkey=sub.hotkey,
            solver_name=sub.solver_name,
            submitted_at_ns=sub.submitted_at_ns,
            verification=ver,
            is_duplicate=False,
            raw_score=raw,
            rtl_code=sub.rtl_code,
        )

    # Preserve UID order in final records and normalize epoch weights.
    records = [records_by_uid[s.uid] for s in sorted(submissions, key=lambda x: x.uid)]
    total_raw = sum(r.raw_score for r in records)
    if total_raw > 0.0:
        for r in records:
            r.normalized_weight = round(r.raw_score / total_raw, 6)
    else:
        for r in records:
            r.normalized_weight = 0.0
    return records


@dataclass
class MovingAverageWeightTracker:
    """Tracks multi-epoch EMA moving-average weights per UID for subtensor set_weights."""

    alpha: float = 0.35
    weights: dict[int, float] = field(default_factory=dict)

    def update(self, records: list[MinerSubmissionRecord]) -> dict[int, float]:
        """Update EMA weights from one scored epoch and write `ema_weight` onto each record."""
        epoch_uids = {r.uid for r in records}
        for uid in list(self.weights.keys()):
            if uid not in epoch_uids:
                self.weights[uid] = (1.0 - self.alpha) * self.weights[uid]

        for r in records:
            prev = self.weights.get(r.uid, 0.0)
            self.weights[r.uid] = (1.0 - self.alpha) * prev + self.alpha * r.normalized_weight

        normalized = self.normalized_weights()
        for r in records:
            r.ema_weight = round(normalized.get(r.uid, 0.0), 6)
        return normalized

    def normalized_weights(self) -> dict[int, float]:
        """Return current EMA weights normalized to sum to 1.0."""
        total = sum(v for v in self.weights.values() if v > 0.0)
        if total <= 0.0:
            return {uid: 0.0 for uid in sorted(self.weights)}
        return {uid: self.weights[uid] / total for uid in sorted(self.weights)}

    def to_subtensor_payload(self) -> tuple[list[int], list[float]]:
        """Return `(uids, weights)` vectors ready for `bittensor.SetWeights`."""
        norm = self.normalized_weights()
        uids = sorted(norm.keys())
        weights = [float(norm[u]) for u in uids]
        return uids, weights
