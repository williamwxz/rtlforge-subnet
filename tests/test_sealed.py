"""Production-path sealed-round regressions. In-memory keys, no external calls."""

import json
import secrets
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from fastapi.testclient import TestClient

from experiments.sealed.check import archive, score, total
from rtlforge.auth import make_dev_keypair, sign_btauth_request
from rtlforge.challenges import generate_challenge
from rtlforge.dashboard.app import create_dashboard_app
from rtlforge.miner.server import Nonces, create_miner_app
from rtlforge.miner.solvers import OptimizedSolver
from rtlforge.protocol import VerificationResult
from rtlforge.sealed import Opening, Reveal, Round, authenticate_reply, encode, seal, signed_reply
from rtlforge.validator import validator as val

SPEC = generate_challenge("sealed-fixture", 3, "crc_engine").public_spec


def test_archived_controls():
    out = archive()
    assert out["tasks"] == out["exact_raw_and_normalized"] == out["no_commit_exact_rounds"] == 48
    assert out["source_digests"] == 312 and out["paying"] == 47
    assert out["late_substitutions_rejected"] == 264


def test_commitment_identity_domain_and_exact_source():
    a, c = make_dev_keypair(), make_dev_keypair()
    validator = make_dev_keypair().ss58_address
    r = Round.fresh(SPEC, 2)
    original = Opening(nonce=secrets.token_hex(32), rtl="module top; endmodule")
    digest = seal(validator, a.ss58_address, r, original)
    sig, body = signed_reply(a, validator, r, digest)
    with pytest.raises(ValueError):
        authenticate_reply(validator, c.ss58_address, r, sig, body)
    # A different signer can sign the copied digest but cannot open it.
    wrong = Reveal(round=r, digest=digest.digest)
    with pytest.raises(ValueError):
        authenticate_reply(
            validator, c.ss58_address, wrong, *signed_reply(c, validator, wrong, original)
        )
    for altered in [
        original.model_copy(update={"rtl": original.rtl + " "}),
        original.model_copy(update={"nonce": secrets.token_hex(32)}),
    ]:
        with pytest.raises(ValueError):
            authenticate_reply(
                validator, a.ss58_address, wrong, *signed_reply(a, validator, wrong, altered)
            )
    for changed in [
        Round.fresh(SPEC, 2),
        r.model_copy(update={"challenge": SPEC.model_copy(update={"epoch": 7})}),
        wrong,
    ]:
        with pytest.raises(ValueError):
            authenticate_reply(validator, a.ss58_address, changed, sig, body)
    with pytest.raises(ValueError):
        authenticate_reply(c.ss58_address, a.ss58_address, r, sig, body)


def test_one_shot_and_no_plaintext(caplog):
    v, m = make_dev_keypair(), make_dev_keypair()
    app = create_miner_app(
        signer=m, solver=OptimizedSolver(), allowed_validator_hotkeys={v.ss58_address}
    )
    with TestClient(app) as client:

        def post(path, req, caller=v):
            body = encode(req)
            h = sign_btauth_request(
                caller, method="POST", path=path, body=body, receiver_ss58=m.ss58_address
            )
            return client.post(path, content=body, headers=h)

        r = Round.fresh(SPEC, 2)
        resp = post("/commit", r)
        assert set(resp.json()) == {"digest"}
        frame = Reveal(round=r, digest=resp.json()["digest"])
        assert post("/commit", r).status_code == 409
        assert post("/solve", r).status_code == 404
        assert post("/reveal", frame, make_dev_keypair()).status_code == 403
        assert post("/reveal", frame.model_copy(update={"digest": "0" * 64})).status_code == 409
        assert "rtl" not in client.get("/health").json()
        resp = post("/reveal", frame)
        assert resp.status_code == 200
        assert post("/reveal", frame).status_code == 409
        assert post("/commit", r).status_code == 409
        assert resp.json()["nonce"] not in caplog.text and SPEC.module_name not in caplog.text
        assert post("/commit", r.model_copy(update={"commit_by": 0})).status_code == 408
    nonces = Nonces()
    assert all(nonces.check_and_store("x", i) for i in range(2048))
    assert not nonces.check_and_store("x", 2048)


def test_barrier_timeout_and_missing(monkeypatch):
    v = val.RTLForgeValidator(make_dev_keypair(), http_timeout_s=0.25)
    keys = [make_dev_keypair() for _ in range(4)]
    peers = [val.MinerTarget(i, k.ss58_address, f"http://peer{i}") for i, k in enumerate(keys)]
    openings = [Opening(nonce=secrets.token_hex(32), rtl=f"secret-{i}") for i in range(4)]
    events = []
    release = threading.Event()

    def respond(req):
        i = int(req.url.host[-1])
        key = keys[i]
        if req.url.path == "/commit":
            r = Round.model_validate_json(req.content)
            if i == 3:
                release.wait(2)
            payload = seal(v.hotkey_ss58, key.ss58_address, r, openings[i])
            events.append(("commit", i))
        else:
            r = Reveal.model_validate_json(req.content)
            events.append(("reveal", i))
            if i == 2:
                release.wait(2)
            payload = opening = openings[i]
            if i == 1:
                payload = opening.model_copy(update={"rtl": openings[0].rtl})
        signature, data = signed_reply(key, v.hotkey_ss58, r, payload)
        return httpx.Response(200, content=data, headers={"X-RTLForge-Signature": signature})

    calls = []

    def check(c, rtl):
        calls.append(rtl)
        return VerificationResult(
            passed=True, structural_hash=rtl, ppa_cost=100 if rtl == c.baseline_rtl else 50
        )

    monkeypatch.setattr(val, "verify_rtl", check)
    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        t = time.monotonic()
        try:
            result = v.run_epoch(epoch=0, seed="test", targets=peers, client=client)
            assert 0.45 <= time.monotonic() - t < 1.5
            assert [r.normalized_weight for r in result.submissions] == [1, 0, 0, 0]
            assert calls[1:] == ["secret-0"]
            assert set(events[:3]) == {("commit", i) for i in range(3)}
            assert ("reveal", 3) not in events
        finally:
            release.set()
        with httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(404))) as empty:
            assert not any(
                r.raw_score
                for r in v.run_epoch(epoch=1, seed="test", targets=peers, client=empty).submissions
            )
        assert v.weight_tracker.to_subtensor_payload() == ([], [])


def test_convergence_and_residual():
    v = VerificationResult(passed=True, ppa_cost=50, structural_hash="same")
    solo = score({"a": v}, 100)
    tie = score({"a": v, "b": v}, 100)
    assert tie == score({"b": v, "a": v}, 100)
    assert tie["a"] == tie["b"] == (solo["a"][0] / 2, 0.5)
    group = score(dict.fromkeys("abcd", v), 100)
    assert sum(group[n][1] for n in "bcd") == 0.75
    assert total(group) == total(tie) == total(solo)
    assert score({"a": v}, 50) == {"a": (0, 0)}


def test_dashboard_during_open_round(monkeypatch, tmp_path):
    path = tmp_path / "status.json"
    app = create_dashboard_app(path)
    gate = threading.Event()
    release = threading.Event()
    original = val.score_epoch_submissions

    def pause(*args, **kwargs):
        gate.set()
        assert release.wait(5)
        return original(*args, **kwargs)

    monkeypatch.setattr(val, "score_epoch_submissions", pause)
    with TestClient(app) as c, ThreadPoolExecutor(1) as pool:
        before = c.get("/api/telemetry").json()
        future = pool.submit(
            c.post, "/api/run-epoch", json={"family": "crc_engine", "seed": "sealed"}
        )
        try:
            assert gate.wait(45)
            assert c.get("/api/telemetry").json() == before
            assert not path.exists()
        finally:
            release.set()
        result = future.result().json()["epoch"]
        assert result["validation_policy"] == val.POLICY
        assert "nonce" not in json.dumps(result) and path.exists()
        servers = list(app.state.dashboard._servers)
    assert len(servers) == 4 and not any(srv._thread.is_alive() for srv in servers)


def test_solver_overrun_never_opens():
    class Slow:
        name = "slow"

        def solve(self, spec):
            time.sleep(0.2)
            return "private output"

    v, m = make_dev_keypair(), make_dev_keypair()
    app = create_miner_app(signer=m, solver=Slow(), allowed_validator_hotkeys={v.ss58_address})
    with TestClient(app) as client:

        def send(path, frame):
            body = encode(frame)
            headers = sign_btauth_request(
                v, method="POST", path=path, body=body, receiver_ss58=m.ss58_address
            )
            return client.post(path, content=body, headers=headers)

        r = Round.fresh(SPEC, 0.08)
        response = send("/commit", r)
        assert response.status_code == 503 and "private" not in response.text
        assert send("/reveal", Reveal(round=r, digest="0" * 64)).status_code == 409
        assert send("/commit", Round.fresh(SPEC, 1)).status_code == 409
