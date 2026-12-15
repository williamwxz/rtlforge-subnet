"""Offline controls for sampled simulation, round scoring and payment eligibility."""

import math
import re
from dataclasses import replace

import httpx
import pytest

from rtlforge.auth import make_dev_keypair
from rtlforge.challenges import ALL_FAMILIES, generate_challenge
from rtlforge.challenges.private import SAMPLES, validation_challenge
from rtlforge.incentive import MovingAverageWeightTracker, RawSubmission, score_epoch_submissions
from rtlforge.protocol import VerificationResult
from rtlforge.sealed import Opening, Reveal, Round, seal, signed_reply
from rtlforge.validator import validator as val
from rtlforge.verifier import verify_rtl
from rtlforge.verifier.eda import run_iverilog_sim

SEED = "block_8662294_netuid_723"


def entry(uid, cost, fingerprint=None):
    return RawSubmission(
        uid,
        str(uid),
        "test",
        uid,
        VerificationResult(passed=True, ppa_cost=cost, structural_hash=fingerprint or str(uid)),
    )


@pytest.mark.parametrize("family", ALL_FAMILIES)
def test_private_per_round(family):
    c = generate_challenge(SEED, 0, family)
    a, b = validation_challenge(c), validation_challenge(c)
    assert a.public_spec == b.public_spec == c.public_spec
    assert a.private_vectors != b.private_vectors
    assert a.private_vectors.splitlines()[-1] not in repr(a)
    assert a.num_test_vectors == len(a.private_vectors.splitlines()) + c.num_test_vectors
    assert a.num_test_vectors >= c.num_test_vectors + 4096
    assert verify_rtl(a, a.baseline_rtl).passed


def test_public_table_misses_new_cases():
    # Benign lookup control for the old, public PID samples only.
    c = generate_challenge(SEED, 0)
    rows = re.findall(
        r"err\s*= (\S+);\s+err_prev\s*= (\S+);\s+err_integ\s*= (\S+);\s+#1;\s+if \(ctrl_out !== (\S+)\)",
        c.hidden_testbench,
    )
    assert len(rows) == c.num_test_vectors
    a = validation_challenge(c)
    # Include every deterministic boundary too, so only fresh cases distinguish this control.
    for word in a.private_vectors.splitlines()[:-SAMPLES]:
        rows.append(tuple(f"16'h{(int(word, 16) >> shift) & 65535:x}" for shift in (48, 32, 16, 0)))
    table = "\n".join("{" + ",".join(row[:3]) + "}: ctrl_out=" + row[3] + ";" for row in rows)
    rtl = (
        c.public_spec.port_declaration.replace("output wire", "output reg")
        + """
always @(*) begin
case ({err,err_prev,err_integ})
"""
        + table
        + """
default: ctrl_out=0;
endcase
end
endmodule"""
    )
    assert run_iverilog_sim(rtl, c.hidden_testbench).passed
    result = verify_rtl(a, rtl)
    assert not result.passed and result.stage_failed == "simulation"
    assert result.error_message == "Sampled simulation failed or timed out"
    assert not verify_rtl(replace(a, private_vectors="0\n"), c.baseline_rtl).passed


def test_signed_public_requests_and_shared_checks(monkeypatch):
    validator = val.RTLForgeValidator(make_dev_keypair("//TestValidator"))
    c = generate_challenge(SEED, 0)
    calls = []

    keys = [make_dev_keypair() for _ in range(2)]
    opening = Opening(nonce="a" * 64, rtl=c.baseline_rtl)

    def handle(req):
        key = keys[int(req.url.host[-1])]
        if req.url.path == "/commit":
            frame = Round.model_validate_json(req.content)
            assert frame.challenge == c.public_spec
            reply = seal(validator.hotkey_ss58, key.ss58_address, frame, opening)
        else:
            frame = Reveal.model_validate_json(req.content)
            reply = opening
        sig, body = signed_reply(key, validator.hotkey_ss58, frame, reply)
        return httpx.Response(200, content=body, headers={"X-RTLForge-Signature": sig})

    def check(ch, rtl):
        calls.append(ch)
        return entry(0, 100).verification

    monkeypatch.setattr(val, "verify_rtl", check)
    targets = [val.MinerTarget(i, k.ss58_address, f"http://test{i}") for i, k in enumerate(keys)]
    with httpx.Client(transport=httpx.MockTransport(handle)) as client:
        for _ in range(2):
            telemetry = validator.run_epoch(epoch=0, seed=SEED, targets=targets, client=client)
            assert calls[-1].private_vectors.splitlines()[-1] not in telemetry.model_dump_json()
            assert validator.weight_tracker.to_subtensor_payload() == ([], [])
    assert len(calls) == 6 and calls[0] is calls[1] is calls[2]
    assert calls[0].private_vectors != calls[-1].private_vectors


def test_identity_risk_and_poll_invariance():
    group = [
        entry(0, 84),
        entry(1, 85.75),
        entry(2, 85.75, "1"),
        entry(3, 85.75),
        entry(4, 86),
        entry(5, 87),
    ]
    scores = score_epoch_submissions(group, 586.3)
    reverse = score_epoch_submissions(
        [replace(r, submitted_at_ns=-r.uid) for r in reversed(group)], 586.3
    )
    assert [r.normalized_weight for r in scores] == [r.normalized_weight for r in reverse]
    a, b, c, d, e, f = [r.normalized_weight for r in scores]
    assert a >= 16 / 21 and b == c and d == 2 * b and e > 0 and f == 0
    assert not any(r.raw_score for r in score_epoch_submissions(group * 2, 586.3))


@pytest.mark.parametrize("bad", [0, -1, math.inf, math.nan])
def test_bad_cost_and_no_stale_weight(bad):
    tracker = MovingAverageWeightTracker()
    tracker.update(score_epoch_submissions([entry(1, 1)], 10))
    assert tracker.to_subtensor_payload() == ([1], [1])
    for rows, base in (
        ([entry(1, 10), entry(2, 11), entry(3, bad)], 10),
        ([entry(4, 1)], bad),
        ([], 10),
    ):
        result = tracker.update(score_epoch_submissions(rows, base))
        assert not any(result.values())
        assert tracker.to_subtensor_payload() == ([], [])
    records = score_epoch_submissions([entry(1, 1), entry(2, 2)], 10)
    records[0].normalized_weight = bad
    tracker.update(records)
    assert tracker.to_subtensor_payload() == ([], [])


def test_skip_submission_and_abort_invalid_reference(monkeypatch, tmp_path):
    signer = make_dev_keypair("//TestValidator")
    monkeypatch.setattr(val.bt, "Wallet", lambda **kwargs: signer)
    monkeypatch.setattr(val, "_discover_subtensor_targets", lambda *a, **kw: (SEED, []))
    monkeypatch.setattr(val.bt, "Subtensor", lambda *a: pytest.fail("unexpected submission"))
    result = val.run_subtensor_epoch(
        network="mock",
        netuid=1,
        wallet_name="",
        wallet_hotkey="",
        dry_run=False,
        telemetry_out=tmp_path / "vote.json",
    )
    assert result["set_weights_result"].startswith("skipped")
    assert result["set_weights_payload"] == {"uids": [], "weights": []}
    validator = val.RTLForgeValidator(signer)
    validator.weight_tracker.update(score_epoch_submissions([entry(1, 1)], 10))
    monkeypatch.setattr(val, "verify_rtl", lambda *args: entry(0, math.inf).verification)
    with pytest.raises(RuntimeError):
        validator.run_epoch(epoch=0, seed=SEED, targets=[])
    assert validator.weight_tracker.to_subtensor_payload() == ([], [])


def test_rank_bound_and_duplicate_theft():
    rows = [entry(0, 100)] + [entry(i, 100 + i) for i in range(1, 101)]
    scored = score_epoch_submissions(rows, 1000)
    assert sum(r.normalized_weight for r in scored[1:]) < 5 / 21
    assert sum(r.raw_score > 0 for r in scored) == 3
    clones = score_epoch_submissions([entry(i, 100, "same") for i in range(5)], 1000)
    assert clones[0].normalized_weight == pytest.approx(0.2)


def test_ema_does_not_restore_unearned_credit():
    tracker = MovingAverageWeightTracker()
    tracker.update(score_epoch_submissions([entry(1, 1), entry(2, 5)], 10))
    records = score_epoch_submissions([entry(1, 10), entry(2, 5)], 10)
    assert tracker.update(records) == {1: 0, 2: 1}
    assert tracker.to_subtensor_payload() == ([2], [1])
    assert tracker.update([]) == {}
    assert tracker.to_subtensor_payload() == ([], [])
