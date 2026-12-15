import json
from collections import Counter
from fractions import Fraction

import pytest

from experiments.warm.search import names
from rtlforge.challenges import ALL_FAMILIES, generate_challenge
from rtlforge.protocol import VerificationResult
from rtlforge.verifier import compute_ppa_cost

from . import run, worker
from .ledger import award, ledgers, probes
from .report import analyze


def measured(g, d, h):
    return VerificationResult(
        passed=True, gate_count=g, logic_depth=d, structural_hash=h, ppa_cost=compute_ppa_cost(g, d)
    )


def test_materiality_dominance_and_copying():
    ref = measured(100, 100, "ref")
    a, b = measured(60, 95, "a"), measured(96, 55, "b")
    invalid = VerificationResult(passed=False, stage_failed="simulation")
    pool = {"area": a, "depth": b, "inferior": measured(60, 96, "d"), "invalid": invalid}
    paid = award(ref, pool)
    assert set(paid) == {"area", "depth"} and paid["area"] != paid["depth"]
    assert award(ref, dict(reversed(pool.items()))) == paid
    copied = award(ref, {**pool, "copy": a, "same_metrics": measured(60, 95, "x")})
    assert sum(copied.values()) == sum(paid.values())
    assert copied["copy"] == copied["area"] == paid["area"] / 4
    assert not award(ref, {**pool, "conflict": measured(45, 66, "a")})
    assert not award(ref, {"noise": measured(99, 99, "n"), "ref": ref})
    assert not any(ledgers(invalid, pool).values())
    assert not any(ledgers(ref, {"bad": invalid}).values())
    assert award(ref, {"better": measured(98, 98, "s")}) == {"better": Fraction(1, 100)}
    checks = probes(ref, pool)
    assert checks["preferences"]["reverse_shift"] == 0
    assert checks["preferences"]["rename_shift"] == 0
    assert checks["preferences"]["self_clone_raw_inflation"] < 1e-12
    assert checks["preferences"]["collude_share_gain"] > 0
    assert checks["sequential"]["reverse_shift"] > 0


def test_fixture_split_and_declared_collision():
    fake = [s * 40 for s in "abc"]
    trial = run.draw(fake, [])
    f, e = trial["cases"][0]
    declared = [{"seed": trial["seed"], "epoch": e, "family": f}]
    plan = run.draw(fake, declared)
    assert plan == run.draw(fake, declared)
    assert [f, e] not in plan["cases"]
    assert any(reason == "declared" for _, reason in plan["rejected"])
    assert Counter(f for f, e in plan["cases"]) == {f: 12 for f in ALL_FAMILIES}
    keys = {
        run.key(f, generate_challenge(plan["seed"], i, f).public_spec.parameters)
        for f, i in plan["cases"]
    }
    assert len(keys) == 48 and not keys.intersection(run.exclusions(declared))


def test_limits(monkeypatch):
    assert worker.generate(lambda _: None, None)["status"] == "abstain"
    assert worker.generate(lambda _: 123, None)["status"] == "wrong_type"
    assert worker.generate(lambda _: "x" * (worker.MAX_RTL_BYTES + 1), None)["status"] == "oversize"
    assert worker.generate(lambda _: 1 / 0, None)["status"] == "exception"
    times = iter((0, 0.101))
    monkeypatch.setattr(worker, "process_time", lambda: next(times))
    assert worker.generate(lambda _: "x", None)["status"] == "cpu_limit"


@pytest.mark.parametrize("family", ALL_FAMILIES)
def test_real_fixture(family, monkeypatch):
    # No contributor module is loaded. Exercise one real cold worker, copy,
    # malformed offer and abstention against a fresh full reference.
    real = run.offer
    checked = []
    verify = run.verify_rtl

    def observe(c, rtl):
        checked.append(c)
        return verify(c, rtl)

    def substitute(name, spec):
        assert not hasattr(spec, "private_vectors")
        if name in ("opt", worker.NEW[0]):
            return real("opt", spec)
        if name == worker.NEW[1]:
            return worker.generate(lambda _: "bad", spec)
        return worker.generate(lambda _: None, spec)

    monkeypatch.setattr(run, "offer", substitute)
    monkeypatch.setattr(run, "verify_rtl", observe)
    row = run.task("diversity:fixture", family, 500, names(family) + list(worker.NEW), 2)
    assert len(checked) == 4 and all(c is checked[0] for c in checked)
    assert row["vectors"] > 4096 and "private_vectors" not in json.dumps(row)
    a, b, c = worker.NEW
    assert row["offers"][a]["status"] == "pass"
    assert row["offers"][b]["result"]["stage_failed"] == "security"
    assert row["offers"][c]["status"] == "abstain"
    report = analyze([row])
    assert report["arms"]["combined"] == report["arms"]["equal"]
    assert report["arms"]["central3"]["slots"] == report["arms"]["new"]["slots"] == 3
    assert report["solvers"][a]["unique_best"] == 0
    assert report["solvers"][a]["unique_value"] == 0
