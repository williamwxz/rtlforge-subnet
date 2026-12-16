"""Verify the archive offline without loading the shared library or solving again."""

import json
from hashlib import sha256

import pytest

from .build import ROOT
from .report import summarize


def test_bridge_snapshot():
    for filename, digest in {
        "bridge.cpp": "ad36da6dab62715121b674fb47b1f1c1e95b2a2899dee2171a095ca3b85e6c44",
        "entry.py": "478167e24dd654250547c0f3df56770a5ee688eea27d185cb8ac4057eca63dfb",
        "build.py": "486f4e5bab2c61c1fade921eb72845c2698880bd0eb70aeccec24aaf56ebf08b",
    }.items():
        assert sha256((ROOT / filename).read_bytes()).hexdigest() == digest


def test_archive_scoring():
    with (ROOT / "results.jsonl").open() as log:
        header = json.loads(next(log))
        rows = list(map(json.loads, log))
    assert header["plan"]["freeze"] == "b3e25120b102ef713cdab30a40be8e16ad6ee0db"
    assert all(row["vectors"] >= 4096 for row in rows)
    assert summarize(header, rows) == json.loads((ROOT / "summary.json").read_text())
    rows[0]["offers"]["invalid"]["raw"] = 1
    with pytest.raises(ValueError, match="score mismatch"):
        summarize(header, rows)
    with pytest.raises(ValueError, match="wrong draw"):
        summarize(header, rows[:-1])
