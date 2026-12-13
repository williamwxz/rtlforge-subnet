"""Unified procedural challenge generator across all 4 hardware families."""

from __future__ import annotations

import hashlib

from rtlforge.challenges.base import ChallengeInstance
from rtlforge.challenges.crc_engine import generate_crc_challenge
from rtlforge.challenges.fir_filter import generate_fir_challenge
from rtlforge.challenges.mac_tile import generate_mac_challenge
from rtlforge.challenges.pid_datapath import generate_pid_challenge
from rtlforge.protocol import ChallengeFamily

ALL_FAMILIES: tuple[ChallengeFamily, ...] = (
    "fir_filter",
    "mac_tile",
    "crc_engine",
    "pid_datapath",
)


def generate_challenge(
    seed: str,
    epoch: int,
    family: ChallengeFamily | None = None,
) -> ChallengeInstance:
    """Deterministically generate a procedural hardware challenge for an epoch."""
    if family is None:
        digest = hashlib.sha256(f"rtlforge:family:{epoch}:{seed}".encode()).digest()
        family = ALL_FAMILIES[digest[0] % len(ALL_FAMILIES)]

    if family == "fir_filter":
        return generate_fir_challenge(seed=seed, epoch=epoch)
    if family == "mac_tile":
        return generate_mac_challenge(seed=seed, epoch=epoch)
    if family == "crc_engine":
        return generate_crc_challenge(seed=seed, epoch=epoch)
    if family == "pid_datapath":
        return generate_pid_challenge(seed=seed, epoch=epoch)
    raise ValueError(f"Unsupported challenge family: {family!r}")
