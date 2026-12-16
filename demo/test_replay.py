import json
import math

from rtlforge.challenges import generate_challenge

from .build import HERE, build, prepare


def test_archive():
    rounds = json.loads((HERE / "rounds.json").read_text())
    assert len({d["spec"]["family"] for d in rounds}) == 4
    for data in rounds:
        s = data["spec"]
        challenge = generate_challenge(s["seed"], s["epoch"], s["family"])
        assert s == challenge.public_spec.model_dump()
        rows = data["rows"]
        assert [r["uid"] for r in rows] == list(range(4))
        assert len({r["commit"] for r in rows}) == 4
        assert rows[2]["rtl"] == challenge.baseline_rtl
        assert rows[2]["check"]["ppa_cost"] == data["reference"]
        assert data["policy"] == "sealed-sampled-top3-v1" and data["samples"] > 4096
        for r in rows:
            v = r["check"]
            assert r["rtl"] and len(r["commit"]) == 64
            if v["passed"]:
                assert v["structural_hash"] and math.isclose(
                    v["ppa_cost"], v["gate_count"] * (1 + 0.15 * v["logic_depth"])
                )
            else:
                assert v["stage_failed"] == "simulation" and data["control"] == "hardcoded_zero"
        for mask, scores in enumerate(prepare(data)["scores"]):
            assert set(scores) == {i for i in range(4) if mask & (1 << i)}
            improving = [i for i in scores if rows[i]["weight"]]
            assert math.isclose(sum(w for _, w in scores.values()), float(bool(improving)))
            for i, (raw, weight) in scores.items():
                assert (raw > 0 and weight > 0) == (i in improving)
            if data["control"] == "plagiarism" and 1 in scores and 3 in scores:
                assert scores[1] == scores[3]
    assert rounds[0]["spec"]["challenge_id"] == "fir_filter_e0_2290511011"
    assert rounds[0]["samples"] == 4197
    assert rounds[0]["reference"] == 15030.6
    assert rounds[0]["rows"][0]["check"]["ppa_cost"] == 8950.7


def test_embedded_data():
    html = build()
    data = json.loads(html.split('id="evidence">')[1].split("</script>")[0])
    assert len(data) == 4 and all(len(d["scores"]) == 16 for d in data)
    assert "{{EVIDENCE}}" not in html
