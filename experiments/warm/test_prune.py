import json
from collections import Counter

from rtlforge.challenges import ALL_FAMILIES, generate_challenge

from .bench import ranks
from .prune import ARMS, cases
from .prune_report import compare
from .report import ROOT, read
from .search import SEED, TARGET


def test_training_only_pruning_and_fallback():
    rows = json.loads((ROOT / "training.json").read_text())
    base = ranks(rows)
    assert base["mac_tile"] == ["e2", "opt", "e0", "e1"]
    assert ranks(rows, prune=True) == {**base, "mac_tile": ["e2", "opt"]}
    for row in rows:
        if row["family"] == "mac_tile":
            for a in row["attempts"]:
                a["valid"] = False
    assert ranks(rows, prune=True) == base


def test_comparison_includes_misses():
    a = {"id": "a", "ratio": 0.75, "winner": "opt", "hit": True}
    b = {"id": "b", "ratio": 0.7, "winner": "e0", "hit": True}
    diff = compare(
        [{**a, "winner": None, "ratio": None, "hit": False}, {**b, "ratio": 0.9, "hit": False}],
        [a, b],
    )
    assert diff["lost_acceptance"] == ["a"] and diff["higher"] == ["b"]
    assert diff["lost_target"] == ["a", "b"]


def test_frozen_pruning_archive():
    rows = read("pruned.jsonl")
    expected = {
        (arm, block, i == 0, f, e, seed)
        for block in range(4)
        for arm in ARMS
        for i, (f, e, seed) in enumerate(cases(block))
    }
    actual = {(r["mode"], r["block"], r["cold"], r["family"], r["epoch"], r["seed"]) for r in rows}
    assert len(rows) == len(actual) == 176 and actual == expected
    warm = [r for r in rows if not r["cold"]]
    assert len({r["id"] for r in warm}) == 40
    assert Counter(r["family"] for r in warm) == {f: 40 for f in ALL_FAMILIES}
    paired = {}
    for r in rows:
        assert r["seed"] != SEED
        spec = generate_challenge(r["seed"], r["epoch"], r["family"]).public_spec
        assert (r["id"], r["params"]) == (spec.challenge_id, spec.parameters)
        assert r["vectors"] > 4096 and r["cpu"] > 0 and r["wall"] > 0
        assert r["hit"] == (r["ratio"] is not None and r["ratio"] <= TARGET)
        ref = r["ref"]
        valid = [
            (a["ppa_cost"], a["name"])
            for a in r["attempts"]
            if ref["valid"]
            and a["valid"]
            and a["ppa_cost"] < ref["ppa_cost"]
            and a["structural_hash"] != ref["structural_hash"]
        ]
        best, winner = min(valid, default=(None, None))
        assert winner == r["winner"]
        assert r["ratio"] == (best / ref["ppa_cost"] if winner else None)
        if r["mode"].startswith("pruned-"):
            if r["family"] == "mac_tile":
                assert all(a["name"] in ("opt", "e2") for a in r["attempts"])
            outcome = (r["ratio"], r["winner"], [a["structural_hash"] for a in r["attempts"]])
            assert paired.setdefault(r["id"], outcome) == outcome
