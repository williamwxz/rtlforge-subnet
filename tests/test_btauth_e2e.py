"""Real Bittensor 11 btauth/1 FastAPI miner <-> httpx validator end-to-end tests."""

from __future__ import annotations

from pathlib import Path

import bittensor as bt
import pytest
from fastapi.testclient import TestClient

from rtlforge.auth import make_dev_keypair, resolve_hotkey_ss58, sign_btauth_request
from rtlforge.challenges import generate_challenge
from rtlforge.miner.server import create_miner_app
from rtlforge.miner.solvers import OptimizedSolver
from rtlforge.sealed import Reveal, Round, authenticate_reply, encode
from rtlforge.validator.validator import run_local_multi_epoch
from rtlforge.verifier import verify_rtl


def test_btauth_fastapi_miner_valid_and_rejected_requests() -> None:
    validator_kp = make_dev_keypair("//TestValidator")
    rogue_kp = make_dev_keypair("//RogueCaller")
    miner_kp = make_dev_keypair("//TestMiner")
    other_miner_kp = make_dev_keypair("//OtherMiner")

    val_ss58 = resolve_hotkey_ss58(validator_kp)
    miner_ss58 = resolve_hotkey_ss58(miner_kp)
    other_miner_ss58 = resolve_hotkey_ss58(other_miner_kp)

    app = create_miner_app(
        signer=miner_kp,
        solver=OptimizedSolver(),
        allowed_validator_hotkeys={val_ss58},
    )
    client = TestClient(app)

    # 0. Health check
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["hotkey"] == miner_ss58
    assert health.json()["auth_protocol"] == bt.http_auth.VERSION

    ch = generate_challenge(seed="0xbtauth_test", epoch=0, family="crc_engine")
    r = Round.fresh(ch.public_spec, 5)
    req_bytes = encode(r)

    # 1. Unsigned request -> 401
    r_unsigned = client.post(
        "/commit", content=req_bytes, headers={"Content-Type": "application/json"}
    )
    assert r_unsigned.status_code == 401

    # 2. Valid btauth/1 signed request -> 200 + verified RTL
    valid_headers = sign_btauth_request(
        validator_kp,
        method="POST",
        path="/commit",
        body=req_bytes,
        receiver_ss58=miner_ss58,
    )
    valid_headers["Content-Type"] = "application/json"
    r_ok = client.post("/commit", content=req_bytes, headers=valid_headers)
    assert r_ok.status_code == 200, r_ok.text
    commitment = authenticate_reply(
        val_ss58, miner_ss58, r, r_ok.headers["X-RTLForge-Signature"], r_ok.content
    )
    assert set(r_ok.json()) == {"digest"}
    frame = Reveal(round=r, digest=commitment.digest)
    headers = sign_btauth_request(
        validator_kp, method="POST", path="/reveal", body=encode(frame), receiver_ss58=miner_ss58
    )
    revealed = client.post("/reveal", headers=headers, content=encode(frame))
    opening = authenticate_reply(
        val_ss58, miner_ss58, frame, revealed.headers["X-RTLForge-Signature"], revealed.content
    )
    ver = verify_rtl(ch, opening.rtl)
    assert ver.passed

    # 3. Replay of exact same signed request (same nonce) -> 401 ReplayedRequest
    r_replay = client.post("/commit", content=req_bytes, headers=valid_headers)
    assert r_replay.status_code == 401
    assert "ReplayedRequest" in r_replay.json()["detail"]

    # 4. Tampered payload body with freshly signed headers -> 401 BadSignature
    tamper_headers = sign_btauth_request(
        validator_kp,
        method="POST",
        path="/commit",
        body=req_bytes,
        receiver_ss58=miner_ss58,
    )
    tamper_headers["Content-Type"] = "application/json"
    tampered_bytes = req_bytes + b" "
    r_tamper = client.post("/commit", content=tampered_bytes, headers=tamper_headers)
    assert r_tamper.status_code == 401
    assert "BadSignature" in r_tamper.json()["detail"]

    # 5. Wrong receiver hotkey binding -> 401 WrongReceiver
    wrong_recv_headers = sign_btauth_request(
        validator_kp,
        method="POST",
        path="/commit",
        body=req_bytes,
        receiver_ss58=other_miner_ss58,
    )
    wrong_recv_headers["Content-Type"] = "application/json"
    r_wrong_recv = client.post("/commit", content=req_bytes, headers=wrong_recv_headers)
    assert r_wrong_recv.status_code == 401
    assert "WrongReceiver" in r_wrong_recv.json()["detail"]

    # 6. Cryptographically valid signature from unauthorized hotkey -> 403 Forbidden
    rogue_headers = sign_btauth_request(
        rogue_kp,
        method="POST",
        path="/commit",
        body=req_bytes,
        receiver_ss58=miner_ss58,
    )
    rogue_headers["Content-Type"] = "application/json"
    r_rogue = client.post("/commit", content=req_bytes, headers=rogue_headers)
    assert r_rogue.status_code == 403


def test_local_multi_epoch_e2e_convergence(tmp_path: Path) -> None:
    out_file = tmp_path / "telemetry.json"
    summary = run_local_multi_epoch(
        num_epochs=4,
        seed_prefix="0xe2e_pytest",
        telemetry_out=out_file,
    )
    assert out_file.exists()
    assert summary["auth_protocol"] == bt.http_auth.VERSION
    assert len(summary["epochs"]) == 4

    w = summary["final_ema_weights"]
    assert w["0"] > w["2"] == 0.0
    assert w["1"] > w["2"] == 0.0
    assert w["3"] > 0.0
    assert summary["epochs"][-1]["submissions"][3]["is_duplicate"]
    assert pytest.approx(sum(w.values()), abs=1e-4) == 1.0
