"""Base dataclasses and deterministic RNG utilities for RTLForge challenges."""

from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass, field

from rtlforge.protocol import ChallengeFamily, PublicChallengeSpec


@dataclass(frozen=True)
class ChallengeInstance:
    """Complete validator-side challenge bundle (public spec + private golden testbench)."""

    public_spec: PublicChallengeSpec
    hidden_testbench: str
    baseline_rtl: str
    num_test_vectors: int
    public_inputs: tuple[tuple[int, ...], ...] = field(default=(), repr=False)
    public_words: tuple[int, ...] = field(default=(), repr=False)
    private_vectors: str = field(default="", repr=False)


def derive_rng(seed: str, family: ChallengeFamily, epoch: int) -> tuple[random.Random, str]:
    """Derive a deterministic PRNG and unique challenge ID from (seed, family, epoch)."""
    digest = hashlib.sha256(f"rtlforge:v1:{epoch}:{family}:{seed}".encode()).hexdigest()
    rng = random.Random(int(digest[:16], 16))
    challenge_id = f"{family}_e{epoch}_{digest[:10]}"
    return rng, challenge_id


def to_signed(value: int, width: int) -> int:
    """Interpret an unsigned integer bit-pattern as two's-complement signed of given width."""
    mask = (1 << width) - 1
    v = value & mask
    if v >= (1 << (width - 1)):
        v -= 1 << width
    return v


def to_unsigned(value: int, width: int) -> int:
    """Convert a Python int to an unsigned two's-complement bit-pattern of given width."""
    return value & ((1 << width) - 1)


def verilog_hex(value: int, width: int) -> str:
    """Format a Python int as a Verilog sized hex literal (width'h...)."""
    u = to_unsigned(value, width)
    hex_digits = (width + 3) // 4
    return f"{width}'h{u:0{hex_digits}x}"
