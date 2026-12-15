"""End-to-end 3-stage sampled RTL verification pipeline."""

from __future__ import annotations

from rtlforge.challenges.base import ChallengeInstance
from rtlforge.challenges.private import validation_challenge
from rtlforge.protocol import VerificationResult
from rtlforge.verifier.eda import canonicalize_verilog_layout, run_iverilog_sim, run_yosys_synth
from rtlforge.verifier.security import check_rtl_security


def verify_rtl(
    challenge: ChallengeInstance,
    rtl_code: str,
    *,
    compile_timeout_s: float = 10.0,
    sim_timeout_s: float = 10.0,
    synth_timeout_s: float = 20.0,
) -> VerificationResult:
    """Run Security Pre-Filter -> Icarus Verilog Simulation -> Yosys mapping, functional check and fingerprint."""
    module_name = challenge.public_spec.module_name

    # Stage 0: Static security pre-filter before touching any EDA binary.
    sec = check_rtl_security(rtl_code, expected_module_name=module_name)
    if not sec.ok:
        return VerificationResult(
            passed=False,
            stage_failed="security",
            error_message=sec.reason,
        )

    # Give Icarus and Yosys identical source bytes after comment and layout normalization.
    rtl_code = canonicalize_verilog_layout(rtl_code)

    # Stage 1: Functional correctness against hidden golden testbench.
    challenge = validation_challenge(challenge)
    sim = run_iverilog_sim(
        private_vectors=challenge.private_vectors,
        rtl_code=rtl_code,
        testbench_code=challenge.hidden_testbench,
        compile_timeout_s=compile_timeout_s,
        sim_timeout_s=sim_timeout_s,
    )
    if not sim.passed:
        return VerificationResult(
            passed=False,
            stage_failed="simulation",
            error_message="Sampled simulation failed or timed out",
            sim_time_ms=round(sim.elapsed_ms, 2),
        )

    # Stage 2 + Stage 3: Yosys standard-cell synthesis, PPA extraction & canonical structural hash.
    synth = run_yosys_synth(
        rtl_code=rtl_code,
        top_module=module_name,
        challenge=challenge,
        synth_timeout_s=synth_timeout_s,
    )
    if not synth.ok or synth.mapped_checked is not True:
        return VerificationResult(
            passed=False,
            stage_failed="synthesis",
            error_message=synth.error or "Missing mapped functional check",
            sim_time_ms=round(sim.elapsed_ms, 2),
            synth_time_ms=round(synth.elapsed_ms, 2),
        )

    return VerificationResult(
        passed=True,
        stage_failed=None,
        error_message=None,
        gate_count=synth.gate_count,
        logic_depth=synth.logic_depth,
        ppa_cost=synth.ppa_cost,
        cell_counts=synth.cell_counts,
        structural_hash=synth.structural_hash,
        sim_time_ms=round(sim.elapsed_ms, 2),
        synth_time_ms=round(synth.elapsed_ms, 2),
    )
