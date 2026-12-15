"""Cross-check the incremental comparison without requiring Docker."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from scripts.physical.collect import digest
from scripts.shift_add.check import ARCHIVE, DIRECT, check

EVIDENCE = Path("docs/shift_add")


def test_shift_add_results():
    original = json.loads(ARCHIVE.read_text())
    data = json.loads((EVIDENCE / "results.json").read_text())
    assert digest(ARCHIVE) == data["anchor_results_sha256"]
    for key in ("seed", "challenge_id", "parameters", "baseline", "evolutionary", "image"):
        assert data[key] == original[key]
    assert data["direct"]["sha256"] == digest(DIRECT)
    reports = (EVIDENCE / "readback.rpt").read_text().strip().split("\n\n")
    assert len(data["runs"]) == len(reports) == 8
    for row, report in zip(data["runs"], reports, strict=True):
        assert report.startswith(f"seed {row['seed']} {row['design']}-{row['period_ns']}\n")
        assert "check_setup_ok 1" in report and '"detailedroute__route__drc_errors": 0' in report
        assert [float(s) for s in re.findall(r"([-\d.]+) +slack \(", report)] == [
            row["setup_ns"],
            row["hold_ns"],
        ]
        assert float(re.search(r'area__stdcell": ([\d.]+)', report)[1]) == row["area_um2"]
        assert float(
            re.search(r"^Total +(.+)$", report, re.MULTILINE)[1].split()[3]
        ) * 1000 == pytest.approx(row["total_mW"])
        assert row["unconstrained_endpoints"] == row["drc"] == 0
        if min(row["setup_ns"], row["hold_ns"]) < 0:
            assert row["estimated_pJ_per_result"] is None
        else:
            assert row["estimated_pJ_per_result"] == pytest.approx(
                row["total_mW"] * row["period_ns"]
            )
    rows = [dict(seed=42, **r) for r in original["runs"]] + data["runs"]
    for seed in (42, 43):
        for ns in (3.0, 1.7):
            group = [r for r in rows if r["seed"] == seed and r["period_ns"] == ns]
            assert {r["design"] for r in group} == {"baseline", "evolutionary", "direct"}
            assert len({r["sdc_sha256"] for r in group}) == 1
    assert len({r["pins_sha256"] for r in rows}) == 1


def test_shift_add_replay():
    # Word shapes and generic gate scores are version-dependent.
    if not shutil.which("yosys") or "5628c13240" not in subprocess.check_output(
        ["yosys", "-V"], text=True
    ):
        pytest.skip("replay requires the archived Yosys revision")
    expected = json.loads((EVIDENCE / "results.json").read_text())["direct"]
    actual = check()
    for key, value in expected.items():
        if not key.endswith("_seconds"):
            assert actual[key] == value
