"""Replay scoring from the archive without regenerating any held-out offer."""

import json
from hashlib import sha256

import pytest

from .report import summarize
from .run import ROOT

FREEZE = "a507c2527fa57048a45885ce4d17714ca8456509"


def test_frozen_archive():
    with (ROOT / "results.jsonl").open() as log:
        plan = json.loads(next(log))
        rows = list(map(json.loads, log))
    assert plan["freeze"] == FREEZE
    assert summarize(plan, rows) == json.loads((ROOT / "summary.json").read_text())
    for row in rows:
        assert row["policy"] == "sealed-sampled-top3-v1"
        assert row["vectors"] >= 4096
        for offer in row["offers"].values():
            assert offer["opened"]
            assert offer["generate"]["solve_cpu"] <= 0.1
    rows[0]["offers"]["invalid"]["weight"] = 1
    with pytest.raises(ValueError, match="score mismatch"):
        summarize(plan, rows)


def test_matching_entry_digest():
    assert sha256((ROOT / "blossom.py").read_bytes()).hexdigest() == (
        "77a87be52d6f3b9880da5c54755dd3c3b0af0a395ee19d9b7321076f0397eff9"
    )
