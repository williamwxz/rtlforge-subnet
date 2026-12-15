"""Typed wire protocol & domain models shared between RTLForge miners and validators."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

ChallengeFamily = Literal["fir_filter", "mac_tile", "crc_engine", "pid_datapath"]


class PublicChallengeSpec(BaseModel):
    """Public specification sent from validator to miners over signed HTTP (btauth/1)."""

    challenge_id: str = Field(..., description="Unique deterministic challenge identifier.")
    epoch: int = Field(..., ge=0, description="Epoch index for this challenge.")
    family: ChallengeFamily = Field(..., description="Hardware kernel challenge family.")
    seed: str = Field(..., description="Epoch seed (e.g. block hash or deterministic nonce).")
    module_name: str = Field(..., description="Required top-level Verilog module name.")
    port_declaration: str = Field(..., description="Exact Verilog module header & port list.")
    specification: str = Field(
        ..., description="Human/LLM-readable functional specification and constraints."
    )
    parameters: dict[str, Any] = Field(
        default_factory=dict,
        description="Structured challenge parameters (taps, widths, coefficients, polynomials, etc.).",
    )


class SolveRequest(BaseModel):
    """Request payload POSTed by validator to a miner's /solve endpoint."""

    challenge: PublicChallengeSpec


class SolveResponse(BaseModel):
    """Response payload returned by a miner's /solve endpoint."""

    challenge_id: str
    miner_hotkey: str
    solver_name: str
    rtl_code: str
    generation_time_ms: float = Field(ge=0.0)


class VerificationResult(BaseModel):
    """Sampled output of the EDA verification pipeline."""

    passed: bool
    stage_failed: str | None = None
    error_message: str | None = None
    gate_count: int | None = None
    logic_depth: int | None = None
    ppa_cost: float | None = None
    cell_counts: dict[str, int] = Field(default_factory=dict)
    structural_hash: str | None = None
    sim_time_ms: float = 0.0
    synth_time_ms: float = 0.0


class MinerSubmissionRecord(BaseModel):
    """Evaluated miner submission for a single epoch challenge."""

    uid: int
    hotkey: str
    solver_name: str
    submitted_at_ns: int
    verification: VerificationResult
    is_duplicate: bool = False
    duplicate_of_hotkey: str | None = None
    raw_score: float = 0.0
    normalized_weight: float = 0.0
    ema_weight: float = 0.0
    rtl_code: str | None = None


class EpochTelemetry(BaseModel):
    """Structured telemetry snapshot for one validator epoch."""

    epoch: int
    seed: str
    challenge_id: str
    family: ChallengeFamily
    module_name: str
    validation_policy: str = "legacy"
    sampled_vectors: int = 0
    baseline_gate_count: int
    baseline_logic_depth: int
    baseline_ppa_cost: float
    baseline_structural_hash: str
    baseline_cell_counts: dict[str, int] = Field(default_factory=dict)
    baseline_rtl: str | None = None
    submissions: list[MinerSubmissionRecord]
