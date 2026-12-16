"""Audit frozen results with no Docker or network access."""

import hashlib
import json
import re
import zlib
from pathlib import Path

import pytest

from experiments.ethernet.generate import CASES, HERE, VARIANTS, WIDTHS, check_sources, digest

DATA = json.loads((HERE / "results.json").read_text())


def test_crc_matrices():
    # signature() orders input bits alphabetically by port (data, then state).
    # Restore the raw LFSR state around zlib's complemented API.
    masks = []
    for width in WIDTHS:
        rows = [0] * 32
        for bit in range(64):
            data = (1 << bit) & ((1 << width) - 1)
            state = (1 << bit) >> 32
            result = (
                zlib.crc32(data.to_bytes(width // 8, "little"), state ^ 0xFFFFFFFF) ^ 0xFFFFFFFF
            )
            for k in range(32):
                rows[k] |= ((result >> k) & 1) << (bit + 1)
        masks.extend(rows)
    expected = hashlib.sha256(json.dumps(masks).encode()).hexdigest()
    for name in VARIANTS:
        assert DATA["proof"][name]["matrix_sha256"] == expected
    assert DATA["proof"]["stock"]["sha256"] == digest(HERE / "upstream/lfsr.v")
    assert all(DATA["proof"][f"control_{i}"]["different_rows"] > 0 for i in range(3))


def test_frozen_experiment():
    check_sources()
    for path, sha in DATA["inputs_sha256"].items():
        assert digest(Path(path)) == sha
    for width in WIDTHS:
        trace = DATA["trace"][str(width)]
        assert len(trace["scores"]) == 4
        assert trace["selected"] == min(trace["scores"], key=lambda v: v["ppa_cost"])["strategy"]
    for case in CASES:
        traces = [DATA["sim"][case + "_" + name] for name in VARIANTS]
        assert len({r["trace"] for r in traces}) == 1
        assert all(r["frames"] == 65 for r in traces)
        if case == "checker":
            assert all(r["errors"] == 32 and r["stalls"] > 0 for r in traces)
        rows = DATA["runs"][case]
        assert len(rows) == 6
        assert {(r["seed"], r["design"]) for r in rows} == {
            (s, v) for s in (42, 43) for v in VARIANTS
        }
        for field in ("sdc", "pins", "registers"):
            assert len({r[field] for r in rows}) == 1


def test_postroute_readbacks():
    reports = (HERE / "readback.rpt").read_text().strip().split("\n\n")
    rows = [(case, row) for case in CASES for row in DATA["runs"][case]]
    for (case, row), report in zip(rows, reports, strict=True):
        assert report.startswith(f"{case} {row['seed']} {row['design']}\n")
        assert row["rtl"] == DATA["sim"][case + "_" + row["design"]]["rtl"]
        assert "check_setup_ok 1" in report
        assert f'area__stdcell": {row["area_um2"]}' in report
        assert f'drc_errors": {row["drc"]}' in report
        for key in (
            "drc",
            "antenna_nets",
            "setup_violations",
            "hold_violations",
            "slew",
            "cap",
            "unconstrained_endpoints",
        ):
            assert row[key] == 0
        assert [float(s) for s in re.findall(r"([-\d.]+) +slack \(", report)] == [
            row["setup_ns"],
            row["hold_ns"],
        ]
        assert row["critical_period_ns"] == pytest.approx(1.5 - row["setup_ns"])
        assert row["estimated_mW"] == pytest.approx(
            float(report.split("Total ")[-1].split()[3]) * 1000
        )
