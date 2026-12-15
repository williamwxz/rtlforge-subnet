"""The verifier measures exactly one fully connected combinational design."""

from pathlib import Path
from subprocess import CompletedProcess

import pytest

from rtlforge.challenges import ALL_FAMILIES, generate_challenge
from rtlforge.challenges.private import validation_challenge
from rtlforge.incentive import MovingAverageWeightTracker, RawSubmission, score_epoch_submissions
from rtlforge.miner.solvers import OptimizedSolver
from rtlforge.verifier import check_rtl_security, run_yosys_synth, verify_rtl
from rtlforge.verifier.netlist import interface, measure_netlist


@pytest.mark.parametrize("family", ALL_FAMILIES)
def test_only_flat_honest_designs_can_score(family):
    c = validation_challenge(generate_challenge("rtlforge:heldout:v1", 100, family))
    s = c.public_spec
    base = verify_rtl(c, c.baseline_rtl)
    opt = verify_rtl(c, OptimizedSolver().solve(s))
    assert base.passed and opt.passed
    assert base.structural_hash != opt.structural_hash
    for result in (base, opt):
        assert result.logic_depth > 1 and result.gate_count == sum(result.cell_counts.values())

    ports = interface(s.port_declaration, s.module_name)
    inner = c.baseline_rtl.replace(s.module_name, "inner")
    wrapper = s.port_declaration + f"\ninner dut({','.join(ports)});\nendmodule"
    rejected = []
    for attr in ("", "(* keep_hierarchy *)", "(* whitebox *)"):
        rtl = attr + inner + "\n" + wrapper
        v = verify_rtl(c, rtl)
        assert not v.passed and v.stage_failed == "security"
        assert not run_yosys_synth(rtl, s.module_name).ok
        rejected.append(v)
    entries = [RawSubmission(i, str(i), "fixture", i, v) for i, v in enumerate([base, *rejected])]
    tracker = MovingAverageWeightTracker()
    tracker.update(score_epoch_submissions(entries, base.ppa_cost))
    assert tracker.to_subtensor_payload() == ([], [])
    entries.append(RawSubmission(4, "4", "honest", 4, opt))
    tracker.update(score_epoch_submissions(entries, base.ppa_cost))
    assert tracker.to_subtensor_payload() == ([4], [1.0])


def test_source_boundaries():
    c = generate_challenge("block_8662294_netuid_723", 0)
    rtl = c.baseline_rtl
    top = c.public_spec.module_name
    assert check_rtl_security("// /*\n/* module unused */" + rtl, top).ok
    for invalid in (
        rtl.replace(top, top + "_other"),
        rtl + "\nmodule unused(); endmodule",
        rtl + "\nmacromodule other(); endmodule",
        rtl.replace("always", "(* keep *) always"),
        rtl.replace("always", "// /*\n(* keep *) always"),
        rtl.replace("always", "(* whitebox *) always"),
    ):
        assert not check_rtl_security(invalid, top).ok
    # Output signedness does not affect the sampled bit patterns.
    unsigned = rtl.replace("output reg  signed", "output reg ")
    result = verify_rtl(c, unsigned)
    assert not result.passed and result.stage_failed == "synthesis"


HEADER = "module unit(input wire [1:0] x, output wire [0:0] y);"
EXPECTED = interface(HEADER, "unit")


@pytest.fixture
def module():
    return {
        "attributes": {},
        "ports": {
            "x": {"direction": "input", "bits": [2, 3]},
            "y": {"direction": "output", "bits": [5]},
        },
        "cells": {
            "last": {
                "type": "$_NOT_",
                "parameters": {},
                "port_directions": {"A": "input", "Y": "output"},
                "connections": {"A": [4], "Y": [5]},
            },
            "first": {
                "type": "$_AND_",
                "parameters": {},
                "port_directions": {"A": "input", "B": "input", "Y": "output"},
                "connections": {"A": [2], "B": [3], "Y": [4]},
            },
        },
    }


def test_graph_measurement(module):
    data = {"modules": {"unit": module}}
    counts, depth, digest = measure_netlist(data, "unit", EXPECTED)
    assert counts == {"$_NOT_": 1, "$_AND_": 1} and depth == 2 and len(digest) == 64
    data["modules"]["other"] = module
    with pytest.raises(ValueError):
        measure_netlist(data, "unit", EXPECTED)


@pytest.mark.parametrize(
    ("path", "value"),
    [
        ("cells", {}),
        ("attributes", {"whitebox": "1"}),
        ("memories", {"memory": {}}),
        ("cells.first.type", "submodule"),
        ("cells.last.type", "$_DFF_P_"),
        ("cells.first.type", "$_UNKNOWN_"),
        ("cells.last.connections.A", ["x"]),
        ("cells.last.connections.A", [99]),
        ("cells.first.connections.A", [5]),
        ("cells.last.connections.A", [2, 3]),
        ("cells.first.connections.Y", [5]),
        ("cells.first.connections.Y", [2]),
        ("cells.last.port_directions.Y", "input"),
        ("ports.x.bits", [2]),
        ("ports.x.bits", [2, 2]),
        ("ports.y.direction", "input"),
        ("ports.y.bits", [4]),
        ("ports.y.bits", ["z"]),
        ("ports.y.offset", 1),
        ("ports.x.upto", 1),
    ],
)
def test_incomplete_or_unsupported_graph(module, path, value):
    *keys, field = path.split(".")
    obj = module
    for key in keys:
        obj = obj[key]
    obj[field] = value
    with pytest.raises(ValueError):
        measure_netlist({"modules": {"unit": module}}, "unit", EXPECTED)


@pytest.mark.parametrize("payload", [None, "{", '{"modules":{"unit":{}}}'])
def test_missing_or_invalid_measurements_fail_closed(monkeypatch, payload):
    def incomplete(args, *, cwd, **kwargs):
        if payload is not None:
            Path(cwd, "netlist.json").write_text(payload)
        return CompletedProcess(args, 0)

    monkeypatch.setattr("rtlforge.verifier.eda.subprocess.run", incomplete)
    result = run_yosys_synth(HEADER + " assign y = &x; endmodule", "unit")
    assert not result.ok and result.structural_hash is None and result.ppa_cost is None
