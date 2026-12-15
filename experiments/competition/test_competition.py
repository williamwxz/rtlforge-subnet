import hashlib
import json

from experiments.competition.bench import ROOT, boundary, cases, design, formal
from experiments.competition.certify import affine, folded_pid
from experiments.competition.incentives import experiment
from experiments.competition.report import POOL, SINGLE, compare, exact


def test_pid_negative_controls():
    c = next(cases())
    rtl = design(c, "ev0")
    assert folded_pid(c, rtl) == "proved"
    assert folded_pid(c, rtl.replace("27'd4", "27'd3")) == "unsupported"
    assert folded_pid(c, rtl.replace("16'sd27487", "16'sd27486")) == "counterexample"
    assert (
        formal(c, c.baseline_rtl.replace("[15:0] ctrl_out", "[14:0] ctrl_out")) == "port_mismatch"
    )
    assert formal(c, c.baseline_rtl.replace("always @(*)", "always @(posedge err[0])")) != "proved"
    assert formal(c, rtl, cap=0.00001) == "wall_timeout"
    assert not exact({"proof": "timeout"})


def test_symbolic_negative_controls():
    _, fir, mac, crc, *_ = cases()
    assert affine(fir, design(fir, "word").replace("(168)", "(167)")) == "counterexample"
    assert affine(crc, crc.baseline_rtl.replace("16'h175f", "16'h175e")) == "counterexample"
    # Bias extremes crossed with nonzero signed products force accumulator wrap.
    tb, n = boundary(mac)
    assert n == 200 and "bias = 16'h8000;" in tb.hidden_testbench


def test_scorer_controls():
    data = experiment()
    assert (
        data == json.loads((ROOT / "incentives.json").read_text(), object_hook=integer_keys)["data"]
    )
    s = data["scenarios"]
    assert s["same_design_x4"]["current"][1] == s["one"]["current"][1]
    assert s["coalition"]["current"][0] < s["one"]["current"][0]
    assert s["first_copy"]["proved_best"][1] == 1
    assert s["coalition"]["proved_best"][0] == 1
    assert s["only_rare"]["best_only"][1] == 1
    assert s["only_rare"]["proved_best"][1] == 0


def integer_keys(d):
    return {int(k) if k.isdigit() else k: v for k, v in d.items()}


def test_evidence_complete():
    frozen = json.loads((ROOT / "cases.json").read_text())
    tasks = []
    seen = {}
    for line in (ROOT / "results.jsonl").read_text().splitlines():
        r = json.loads(line)
        key = (r["case"], r["strategy"])
        assert key not in seen
        seen[key] = r
    for c, spec in zip(cases(), frozen, strict=True):
        assert c.public_spec.model_dump() == spec
        task = {}
        for key in set(SINGLE + POOL + ("stock",) + (("ai",) if spec["epoch"] == 0 else ())):
            r = seen.pop((spec["challenge_id"], key))
            assert r["rtl_sha256"] == hashlib.sha256(design(c, key).encode()).hexdigest()
            assert r["cost"] == round(r["gates"] * (1 + 0.15 * r["depth"]), 4)
            task[key] = r
        tasks.append(task)
    assert not seen
    assert compare(tasks[1:], POOL, "competition")[0] == {"win": 11, "tie": 4, "loss": 1}
    assert compare(tasks[1:], POOL, "retry")[-1] == compare(tasks[1:], POOL, "competition")[-1]


def test_local_comparison_archive():
    from experiments.competition.hardened import Direct, replay

    archive = json.loads((ROOT / "hardened.json").read_text(), object_hook=integer_keys)
    assert archive["weights"] == replay()
    assert (
        Direct().solve(next(cases()).public_spec)
        == (ROOT.parents[1] / "scripts/shift_add/direct.v").read_text()
    )
    assert len(archive["pid"]) == 5
    assert sum(rows[3][2] < rows[2][2] for rows in archive["pid"].values()) == 4
    for rows in archive["pid"].values():
        for gates, depth, cost in rows:
            assert cost == round(gates * (1 + 0.15 * depth), 4)
    assert archive["round"]["vectors"] == 4316
    assert archive["round"]["payload"][0] == [0, 1, 2]
    direct, sweep, optimized, base, zero = archive["round"]["rows"]
    assert direct[3] > sweep[3] > optimized[3] > base[3] == zero[3] == 0
    assert zero[1] == "simulation"
