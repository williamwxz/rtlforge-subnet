"""Versioned, canonical frames for signed miner commitments and openings."""

from __future__ import annotations

import json
import secrets
import time
from hashlib import sha256
from typing import Annotated, Any

import bittensor as bt
from pydantic import BaseModel, ConfigDict, Field

from rtlforge.protocol import PublicChallengeSpec
from rtlforge.verifier.security import MAX_RTL_BYTES

Hex32 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
MAX_PHASE_S = 60
MAX_REQUEST = 32768
MAX_REPLY = 6 * MAX_RTL_BYTES + 1024


class Frame(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Round(Frame):
    token: Hex32
    challenge: PublicChallengeSpec
    commit_by: int
    reveal_by: int

    @classmethod
    def fresh(cls, spec, seconds):
        if not 0 < seconds <= MAX_PHASE_S:
            raise ValueError("invalid phase duration")
        interval = int(seconds * 1e9)
        end = time.time_ns() + interval
        return cls(
            token=secrets.token_hex(32), challenge=spec, commit_by=end, reveal_by=end + interval
        )


class Reveal(Frame):
    round: Round
    digest: Hex32


class Opening(Frame):
    nonce: Hex32
    rtl: str = Field(max_length=MAX_RTL_BYTES)


class Commitment(Frame):
    digest: Hex32


def encode(frame: Frame) -> bytes:
    return json.dumps(
        frame.model_dump(),
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    ).encode()


def binding(domain: str, validator: str, miner: str, request: Frame, payload: Frame) -> bytes:
    # JSON array with explicit field boundaries; no RTL normalization before hashing.
    values = [
        "rtlforge/sealed/v1",
        domain,
        validator,
        miner,
        sha256(encode(request)).hexdigest(),
        sha256(encode(payload)).hexdigest(),
    ]
    return sha256(json.dumps(values, separators=(",", ":")).encode()).digest()


def seal(validator, miner, round_, opening):
    return Commitment(digest=binding("commitment", validator, miner, round_, opening).hex())


def signed_reply(key: Any, validator: str, request: Round | Reveal, payload: Commitment | Opening):
    domain = "commit-response" if isinstance(request, Round) else "reveal-response"
    signature = key.sign(binding(domain, validator, key.ss58_address, request, payload))
    return signature.hex(), encode(payload)


def authenticate_reply(validator, miner, request, signature, body):
    committing = isinstance(request, Round)
    model = Commitment if committing else Opening
    payload = model.model_validate_json(body)
    if body != encode(payload) or len(signature) != 128:
        raise ValueError("invalid envelope")
    domain = "commit-response" if committing else "reveal-response"
    public = bt.sp_core.Keypair(ss58_address=miner)
    if not public.verify(
        binding(domain, validator, miner, request, payload), bytes.fromhex(signature)
    ):
        raise ValueError("invalid signature")
    if not committing and (
        len(payload.rtl.encode()) > MAX_RTL_BYTES
        or seal(validator, miner, request.round, payload).digest != request.digest
    ):
        raise ValueError("opening mismatch")
    return payload
