"""Anti-gaming, security pre-filter, structural-hash plagiarism, and EMA scoring tests."""

from __future__ import annotations

import pytest

from rtlforge.challenges import ALL_FAMILIES, generate_challenge
from rtlforge.incentive import (
    MovingAverageWeightTracker,
    RawSubmission,
    ScoringConfig,
    score_epoch_submissions,
)
from rtlforge.miner.solvers import (
    AdversarialSolver,
    BaselineSolver,
    OptimizedSolver,
    obfuscate_verilog_identifiers,
)
from rtlforge.protocol import ChallengeFamily
from rtlforge.verifier import check_rtl_security, verify_rtl


def test_security_prefilter_blocks_system_injection_and_backdoors() -> None:
    ch = generate_challenge(seed="0xsec_test", epoch=0, family="fir_filter")
    mod = ch.public_spec.module_name

    # 1. $system injection
    adv_rtl = AdversarialSolver(mode="system_injection").solve(ch.public_spec)
    ver_sys = verify_rtl(ch, adv_rtl)
    assert not ver_sys.passed
    assert ver_sys.stage_failed == "security"

    # 2. File I/O ($fopen / $readmemh)
    file_io_rtl = ch.baseline_rtl.replace("endmodule", '    integer f; assign y_out = $fopen("x");\nendmodule')
    assert not check_rtl_security(file_io_rtl, mod).ok

    readmem_rtl = ch.baseline_rtl.replace("endmodule", '    reg [7:0] m[0:3]; wire w = $readmemh("a", m);\nendmodule')
    assert not check_rtl_security(readmem_rtl, mod).ok

    # 3. Synthesis/simulation divergence pragma
    pragma_rtl = "// synopsys translate_off\n" + ch.baseline_rtl
    assert not check_rtl_security(pragma_rtl, mod).ok

    # 4. Non-synthesizable delay control
    delay_rtl = ch.baseline_rtl.replace("y_out = ", "#5 y_out = ", 1)
    assert not check_rtl_security(delay_rtl, mod).ok

    # 5. Hidden testbench redefinition attempt
    tb_redef = ch.baseline_rtl + "\nmodule tb_hidden; endmodule\n"
    assert not check_rtl_security(tb_redef, mod).ok

    # 6. Oversized payload
    huge_rtl = ch.baseline_rtl + ("// " + "A" * 1000 + "\n") * 300
    assert not check_rtl_security(huge_rtl, mod).ok


def test_hardcoded_zero_fails_simulation_gate() -> None:
    ch = generate_challenge(seed="0xwrong_logic", epoch=1, family="pid_datapath")
    bad_rtl = AdversarialSolver(mode="hardcoded_zero").solve(ch.public_spec)
    res = verify_rtl(ch, bad_rtl)
    assert not res.passed
    assert res.stage_failed == "simulation"


@pytest.mark.parametrize("family", ALL_FAMILIES)
def test_structural_hash_catches_renamed_plagiarism(family: ChallengeFamily) -> None:
    ch = generate_challenge(seed="0xplag_check", epoch=3, family=family)
    orig_rtl = OptimizedSolver().solve(ch.public_spec)
    copy_rtl = obfuscate_verilog_identifiers(orig_rtl, tag="sneaky_clone")

    assert orig_rtl != copy_rtl
    res_orig = verify_rtl(ch, orig_rtl)
    res_copy = verify_rtl(ch, copy_rtl)

    assert res_orig.passed and res_copy.passed
    assert res_orig.structural_hash == res_copy.structural_hash


def test_incentive_scoring_penalizes_duplicates_and_rewards_ppa() -> None:
    ch = generate_challenge(seed="0xscore_epoch", epoch=0, family="fir_filter")
    opt_ver = verify_rtl(ch, OptimizedSolver().solve(ch.public_spec))
    base_ver = verify_rtl(ch, BaselineSolver().solve(ch.public_spec))
    plag_ver = verify_rtl(
        ch, AdversarialSolver(mode="plagiarism", copy_source=OptimizedSolver()).solve(ch.public_spec)
    )
    inj_ver = verify_rtl(ch, AdversarialSolver(mode="system_injection").solve(ch.public_spec))
    assert base_ver.ppa_cost is not None

    submissions = [
        RawSubmission(uid=0, hotkey="hk_opt", solver_name="opt", submitted_at_ns=100, verification=opt_ver),
        RawSubmission(uid=1, hotkey="hk_base", solver_name="base", submitted_at_ns=150, verification=base_ver),
        RawSubmission(uid=2, hotkey="hk_plag", solver_name="plag", submitted_at_ns=200, verification=plag_ver),
        RawSubmission(uid=3, hotkey="hk_inj", solver_name="inj", submitted_at_ns=250, verification=inj_ver),
    ]

    records = score_epoch_submissions(submissions, baseline_ppa_cost=base_ver.ppa_cost, config=ScoringConfig())
    by_uid = {r.uid: r for r in records}

    assert by_uid[0].raw_score > by_uid[1].raw_score > 0.0
    assert by_uid[0].normalized_weight > by_uid[1].normalized_weight
    assert by_uid[2].is_duplicate is True
    assert by_uid[2].duplicate_of_hotkey == "hk_opt"
    assert by_uid[2].raw_score == 0.0 and by_uid[2].normalized_weight == 0.0
    assert by_uid[3].raw_score == 0.0 and by_uid[3].normalized_weight == 0.0
    assert pytest.approx(sum(r.normalized_weight for r in records), abs=1e-5) == 1.0

    tracker = MovingAverageWeightTracker(alpha=0.4)
    tracker.update(records)
    uids, weights = tracker.to_subtensor_payload()
    assert uids == [0, 1, 2, 3]
    assert pytest.approx(sum(weights), abs=1e-6) == 1.0
    assert weights[0] > weights[1] > 0.0
    assert weights[2] == 0.0 and weights[3] == 0.0
