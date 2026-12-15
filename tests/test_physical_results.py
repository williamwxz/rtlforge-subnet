"""Check the archived pair without running Docker or timing a solver search."""

import hashlib
import json
import re
from pathlib import Path

import pytest

from rtlforge.challenges.generator import generate_challenge
from rtlforge.miner.solvers import EvolutionarySolver


def test_physical_results():
    root = Path(__file__).resolve().parents[1]
    evidence = root / "docs/physical"
    data = json.loads((evidence / "results.json").read_text())
    assert data["image"] == (root / "scripts/physical/image.txt").read_text().strip()
    proof = json.loads((evidence / "proof.json").read_text())
    assert proof["challenge_id"] == data["challenge_id"]
    assert len(proof["controls"]) == 8
    assert sorted(proof["checked_route_inputs"]) == sorted(
        f"{r['design']}-{r['period_ns']}" for r in data["runs"]
    )
    ch = generate_challenge(data["seed"], 0)
    assert ch.public_spec.challenge_id == data["challenge_id"]
    assert ch.public_spec.parameters == data["parameters"]
    candidates = dict(EvolutionarySolver()._generate_candidates(ch.public_spec))
    best = min(data["search"], key=lambda item: item["ppa_cost"])
    designs = {"baseline": ch.baseline_rtl, "evolutionary": candidates[best["strategy"]]}
    for name, rtl in designs.items():
        assert proof[name]["sha256"] == data[name]["sha256"]
        assert proof[name]["coefficients"] == [632, -154, 144, 0]
        assert proof[name]["suffix"] == "proved"
        assert hashlib.sha256(rtl.encode()).hexdigest() == data[name]["sha256"]
    runs = data["runs"]
    assert len(runs) == 4
    assert len({row["pins_sha256"] for row in runs}) == 1
    for period in (3.0, 1.7):
        pair = [row for row in runs if row["period_ns"] == period]
        assert {row["design"] for row in pair} == set(designs)
        assert len({row["sdc_sha256"] for row in pair}) == 1
        for row in pair:
            report = (evidence / f"{row['design']}-{period}.rpt").read_text()
            assert "check_setup_ok 1" in report
            assert '"detailedroute__route__drc_errors": 0' in report
            assert [float(x) for x in re.findall(r"([-\d.]+) +slack \(", report)] == [
                row["setup_ns"],
                row["hold_ns"],
            ]
            assert row["critical_period_ns"] == pytest.approx(period - row["setup_ns"])
            if min(row["setup_ns"], row["hold_ns"]) < 0:
                assert row["estimated_pJ_per_result"] is None
            else:
                assert row["estimated_pJ_per_result"] == pytest.approx(period * row["total_mW"])
