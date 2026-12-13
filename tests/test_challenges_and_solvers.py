"""End-to-end verification tests for all 4 hardware challenge families & solvers."""

from __future__ import annotations

import pytest

from rtlforge.challenges import ALL_FAMILIES, generate_challenge
from rtlforge.miner.solvers import BaselineSolver, EvolutionarySolver, LLMSolver, OptimizedSolver
from rtlforge.protocol import ChallengeFamily
from rtlforge.verifier import verify_rtl


@pytest.mark.parametrize("family", ALL_FAMILIES)
def test_challenge_determinism_and_uniqueness(family: ChallengeFamily) -> None:
    ch_a1 = generate_challenge(seed="0xepoch_seed_alpha", epoch=1, family=family)
    ch_a2 = generate_challenge(seed="0xepoch_seed_alpha", epoch=1, family=family)
    ch_b = generate_challenge(seed="0xepoch_seed_beta", epoch=1, family=family)

    assert ch_a1.public_spec == ch_a2.public_spec
    assert ch_a1.hidden_testbench == ch_a2.hidden_testbench
    assert ch_a1.public_spec.challenge_id != ch_b.public_spec.challenge_id
    assert ch_a1.num_test_vectors >= 75


@pytest.mark.parametrize("family", ALL_FAMILIES)
def test_baseline_and_optimized_solvers_pass_and_optimized_beats_baseline(
    family: ChallengeFamily,
) -> None:
    challenge = generate_challenge(seed="0xtest_ppa_seed_2026", epoch=2, family=family)
    baseline_rtl = BaselineSolver().solve(challenge.public_spec)
    optimized_rtl = OptimizedSolver().solve(challenge.public_spec)

    res_base = verify_rtl(challenge, baseline_rtl)
    res_opt = verify_rtl(challenge, optimized_rtl)

    assert res_base.passed, f"Baseline failed for {family}: {res_base.stage_failed} {res_base.error_message}"
    assert res_opt.passed, f"Optimized failed for {family}: {res_opt.stage_failed} {res_opt.error_message}"

    assert res_base.gate_count is not None and res_base.gate_count > 0
    assert res_opt.gate_count is not None and res_opt.gate_count > 0
    assert res_base.ppa_cost is not None and res_opt.ppa_cost is not None

    # Core hardware value proposition: OptimizedSolver strictly beats BaselineSolver on Yosys PPA.
    assert res_opt.ppa_cost < res_base.ppa_cost, (
        f"Expected Optimized PPA ({res_opt.ppa_cost}) < Baseline PPA ({res_base.ppa_cost}) for {family}"
    )

    # Distinct architectures must yield distinct canonical WL structural hashes.
    assert res_base.structural_hash is not None
    assert res_opt.structural_hash is not None
    assert res_base.structural_hash != res_opt.structural_hash


def test_llm_solver_fallback_without_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("RTLFORGE_LLM_API_KEY", raising=False)
    ch = generate_challenge(seed="0xllm_fallback", epoch=0, family="fir_filter")
    rtl = LLMSolver(api_key=None).solve(ch.public_spec)
    res = verify_rtl(ch, rtl)
    assert res.passed


@pytest.mark.parametrize("family", ALL_FAMILIES)
def test_evolutionary_solver_passes_and_beats_baseline(family: ChallengeFamily) -> None:
    challenge = generate_challenge(seed="0xevol_bench_2026", epoch=1, family=family)
    evol = EvolutionarySolver(time_budget_s=5.0)
    evol_rtl = evol.solve(challenge.public_spec)
    base_rtl = BaselineSolver().solve(challenge.public_spec)

    res_evol = verify_rtl(challenge, evol_rtl)
    res_base = verify_rtl(challenge, base_rtl)

    assert res_evol.passed, f"EvolutionarySolver failed {family}: {res_evol.stage_failed} {res_evol.error_message}"
    assert res_base.passed
    assert len(evol.last_search_trace) >= 2
    assert res_evol.ppa_cost is not None and res_base.ppa_cost is not None
    assert res_evol.ppa_cost < res_base.ppa_cost
    assert res_evol.structural_hash != res_base.structural_hash


def test_evolutionary_solver_beats_optimized_on_prefix_dominated_families() -> None:
    opt = OptimizedSolver()
    evol = EvolutionarySolver(time_budget_s=5.0)
    for fam in ("fir_filter", "pid_datapath"):
        ch = generate_challenge(seed="0xrtlforge2026_demo_0", epoch=0, family=fam)
        res_opt = verify_rtl(ch, opt.solve(ch.public_spec))
        res_evol = verify_rtl(ch, evol.solve(ch.public_spec))
        assert res_opt.passed and res_evol.passed
        assert res_evol.ppa_cost is not None and res_opt.ppa_cost is not None
        assert res_evol.ppa_cost < res_opt.ppa_cost, (
            f"Expected Evolutionary ({res_evol.ppa_cost}) < Optimized ({res_opt.ppa_cost}) on {fam}"
        )
        assert res_evol.structural_hash != res_opt.structural_hash
