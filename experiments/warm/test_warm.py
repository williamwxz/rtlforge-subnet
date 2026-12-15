import json
from collections import Counter

import pytest

from rtlforge.challenges import ALL_FAMILIES, generate_challenge
from rtlforge.miner.solvers import EvolutionarySolver
from rtlforge.protocol import VerificationResult
from rtlforge.verifier import verify_rtl

from .bench import MODES, ROOT, Validator, ranks
from .report import read
from .search import SEED, TARGET, TEST, TRAIN, credits, direct, names, shifts, template


def test_credits():
    def score(h, cost):
        return VerificationResult(
            passed=True, structural_hash=h, ppa_cost=cost, gate_count=1, logic_depth=1
        )

    ref = score("ref", 100)
    first = score("a", 80)
    last = score("b", 60)
    bad = VerificationResult(passed=False, stage_failed="simulation")
    offers = [
        ("baseline", ref),
        ("noise", score("n", 99)),
        ("first", first),
        ("copy", first),
        ("fake", bad),
        ("tie", score("t", 80)),
        ("second", last),
        ("late", score("l", 70)),
    ]
    assert credits(ref, offers) == pytest.approx({"first": 0.19, "second": 0.19})
    assert credits(bad, offers) == {}
    assert credits(ref, [("copy", last), *offers]) == pytest.approx({"copy": 0.39})
    assert sum(credits(ref, offers).values()) < sum(credits(ref, [("one", last)]).values())


def test_templates_match_original():
    for family in ALL_FAMILIES:
        s = generate_challenge(SEED, 10, family).public_spec
        options = EvolutionarySolver()._generate_candidates(s)
        assert [template(s, f"e{i}") for i in range(len(options))] == [code for _, code in options]


def test_cached_digits_require_fresh_verification():
    shifts.cache_clear()
    c = generate_challenge(SEED, 10, "pid_datapath")
    code = direct(c.public_spec)
    assert direct(c.public_spec) == code and shifts.cache_info().hits >= 3
    assert verify_rtl(c, code).passed
    assert not verify_rtl(c, code.replace("raw >>>", "raw <<<")).passed


def test_reference_failure(monkeypatch):
    from . import bench

    seen = []

    def reject(c, code):
        seen.append(c)
        return VerificationResult(passed=False, stage_failed="simulation")

    monkeypatch.setattr(bench, "verify_rtl", reject)
    validator = Validator("central", {"pid_datapath": names("pid_datapath")})
    try:
        for _ in range(2):
            r = validator.run("pid_datapath", 10, validator.consumed())
            assert not r["winner"] and not r["hit"] and not r["credits"]
    finally:
        validator.close()
    assert seen[0] is seen[1] and seen[2] is seen[3]
    assert seen[0].private_vectors != seen[2].private_vectors


def test_archive():
    history = json.loads((ROOT / "training.json").read_text())
    order = ranks(history)
    assert set(TRAIN).isdisjoint(TEST)
    with pytest.raises(ValueError):
        ranks(history + [dict(history[0], epoch=10)])
    rows = read("results.jsonl")
    paired = {}
    expected = Counter()
    for mode in MODES:
        for f in ALL_FAMILIES:
            for e in TEST:
                for cold in (True, False):
                    expected[mode, f, e, cold] = 1 if mode in ("full", "blind") else 2
    assert Counter((r["mode"], r["family"], r["epoch"], r["cold"]) for r in rows) == expected
    for r in rows:
        s = generate_challenge(SEED, r["epoch"], r["family"]).public_spec
        assert s.challenge_id == r["id"] and s.parameters == r["params"]
        assert r["vectors"] > 4096 and r["cpu"] > 0 and r["wall"] > 0
        seq = [a["name"] for a in r["attempts"]]
        assert len(seq) == len(set(seq))
        if r["mode"] in ("central", "ipc"):
            assert seq == order[s.family][: len(seq)]
            assert all(a["lane"] == i % 2 for i, a in enumerate(r["attempts"]))
            key = r["block"], r["cold"]
            result = (seq, r["ratio"], r["credits"], [a["structural_hash"] for a in r["attempts"]])
            assert paired.setdefault(key, result) == result
        assert r["hit"] == (r["ratio"] is not None and r["ratio"] <= TARGET)
        assert not r["winner"] or (r["ref"]["valid"] and r["ratio"] < 1)
    stream = read("stream.jsonl")
    for mode in MODES[:3]:
        batch = [r for r in stream if r["mode"] == mode]
        assert len(batch) == 17 and [r["cold"] for r in batch] == [True] + [False] * 16
        for r in batch:
            baseline = next(x for x in rows if x["mode"] == mode and x["id"] == r["id"])
            assert r["ratio"] == baseline["ratio"] and r["winner"] == baseline["winner"]
