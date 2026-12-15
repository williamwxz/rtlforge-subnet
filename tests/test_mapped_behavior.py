"""Cross-check the sampled graph against Icarus on the same Yosys invocation."""

import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from rtlforge.challenges import ALL_FAMILIES, generate_challenge
from rtlforge.challenges.private import validation_challenge
from rtlforge.incentive import MovingAverageWeightTracker, RawSubmission, score_epoch_submissions
from rtlforge.verifier import netlist, run_iverilog_sim, run_yosys_synth, verify_rtl
from rtlforge.verifier.netlist import interface


@pytest.fixture
def mapped_verilog(monkeypatch):
    """Test only. Export an independent simulation view of each measured graph."""
    run = subprocess.run
    exports = []

    def capture(args, *, cwd=None, **kwargs):
        if args[0] != "yosys" or cwd is None:
            return run(args, cwd=cwd, **kwargs)
        with (Path(cwd) / "synth.ys").open("a") as script:
            script.write("write_verilog -noattr mapped.v\n")
        result = run(args, cwd=cwd, **kwargs)
        if result.returncode == 0:
            exports.append((Path(cwd) / "mapped.v").read_text())
        return result

    monkeypatch.setattr(subprocess, "run", capture)
    return exports


@pytest.mark.parametrize("family", ALL_FAMILIES)
def test_source_and_mapped_agreement(family, mapped_verilog):
    ch = validation_challenge(generate_challenge("rtlforge:heldout:v1", 100, family))
    spec = ch.public_spec
    first, *_, out = interface(spec.port_declaration, spec.module_name)

    def check(rtl):
        result = verify_rtl(ch, rtl)
        # One export proves source simulation passed and there was just one synthesis.
        assert len(mapped_verilog) == 1
        sim = run_iverilog_sim(
            mapped_verilog.pop(), ch.hidden_testbench, private_vectors=ch.private_vectors
        )
        assert result.passed == sim.passed
        return result

    base = check(ch.baseline_rtl)
    assert base.passed
    # Benign single-bit faults. Don't assume every tool version resolves an unknown
    # selector the same way. The independent gate simulation determines the verdict.
    failures = []
    for declaration in (
        "reg flag;",
        "reg flag; always @* case (1'b0) 1'b1: flag=0; endcase",
        f"wire [3:0] divisor=0; wire flag=({first}[3:0]/divisor)==0;",
    ):
        rtl = ch.baseline_rtl.replace("always @(*)", declaration + " always @(*)").replace(
            "    end\nendmodule", f"    if (flag == 0) {out}[0]=0;\n    end\nendmodule"
        )
        v = check(rtl)
        if not v.passed:
            assert (
                v.stage_failed == "synthesis" and v.ppa_cost is None and v.structural_hash is None
            )
            failures.append(v)
    if "5628c13240" in subprocess.check_output(["yosys", "-V"], text=True):
        assert len(failures) >= 2
    tracker = MovingAverageWeightTracker()
    tracker.update(
        score_epoch_submissions(
            [RawSubmission(i, str(i), "fixture", i, v) for i, v in enumerate(failures)],
            base.ppa_cost,
        )
    )
    assert tracker.to_subtensor_payload() == ([], [])


def test_missing_checks_and_deadline_fail_closed(monkeypatch):
    ch = validation_challenge(generate_challenge("rtlforge:heldout:v1", 100, "crc_engine"))

    def mapped(c):
        return run_yosys_synth(c.baseline_rtl, c.public_spec.module_name, challenge=c)

    assert not mapped(replace(ch, public_words=())).ok
    assert not mapped(replace(ch, private_vectors="")).ok
    assert not mapped(replace(ch, private_vectors=ch.private_vectors + "0\n")).ok
    # Check both ends of the public and private vectors, including the final row.
    for index in (0, -1):
        words = list(ch.public_words)
        words[index] ^= 1
        assert not mapped(replace(ch, public_words=tuple(words))).ok
        lines = ch.private_vectors.splitlines()
        lines[index] = f"{int(lines[index], 16) ^ 1:x}"
        assert not mapped(replace(ch, private_vectors="\n".join(lines))).ok
    original = netlist._check_samples

    def expired(*args):
        return original(*args[:-1], 0)

    monkeypatch.setattr(netlist, "_check_samples", expired)
    assert not verify_rtl(ch, ch.baseline_rtl).passed
    monkeypatch.setattr(netlist, "_check_samples", lambda *args: None)
    assert not verify_rtl(ch, ch.baseline_rtl).passed
