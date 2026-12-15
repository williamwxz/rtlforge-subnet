"""Replay summary from the fixed measurements without rerunning a solver or EDA tool."""

import json
from hashlib import sha256
from pathlib import Path

from .report import report

ROOT = Path(__file__).parent


def test_archived_comparison():
    path = ROOT / "results.jsonl"
    text = path.read_text()
    assert all(field not in text for field in ("private_vectors", "hidden_testbench", "rtl_code"))
    plan, *rows = map(json.loads, text.splitlines())
    assert plan["declared"] == json.loads((ROOT / "development.json").read_text())
    assert len({r["id"] for r in rows}) == 48
    assert all(r["vectors"] > 4096 for r in rows)
    assert report(path) == json.loads((ROOT / "summary.json").read_text())


def test_frozen_source_bytes():
    for name, digest in {
        "cedar": "543cc95d485893cf8792ab0d68e2ab0a936f1daae19ab1e390b433fb15de8364",
        "quartz": "d736c8dc7c8e8fb46d18d45b78f9ddb5fc620c8f8929f7fd98d0eebd9fa44b21",
        "marlin": "1e3a919dd73edad6c7687608deea9508d709d1a182c15de5c12b9616d333b6b4",
    }.items():
        assert sha256((ROOT / f"{name}.py").read_bytes()).hexdigest() == digest
