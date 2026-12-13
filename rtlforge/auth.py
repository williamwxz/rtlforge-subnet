"""Bittensor 11 native btauth/1 cryptographic HTTP signing and verification helpers."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import bittensor as bt
from bittensor import http_auth


class UnauthorizedHotkeyError(Exception):
    """Raised when a cryptographically valid btauth/1 caller is not on the allowed hotkey list."""


def make_dev_keypair(uri: str | None = None) -> Any:
    """Create an in-memory SR25519 keypair (never writes private keys to disk).

    Uses Substrate dev derivation `uri` (e.g. '//RTLForgeValidator') when provided,
    or a fresh random mnemonic otherwise.
    """
    if uri:
        return bt.sp_core.Keypair.create_from_uri(uri)
    mnemonic = bt.sp_core.Keypair.generate_mnemonic()
    return bt.sp_core.Keypair.create_from_mnemonic(mnemonic)


def resolve_hotkey_ss58(wallet_or_signer: Any) -> str:
    """Extract the SS58 hotkey address from a Bittensor Wallet, Keypair, or Signer."""
    signer = bt.resolve_signer(wallet_or_signer, role="hotkey")
    return str(signer.ss58_address)


def sign_btauth_request(
    wallet_or_signer: Any,
    *,
    method: str,
    path: str,
    body: bytes,
    receiver_ss58: str,
    nonce_ns: int | None = None,
) -> dict[str, str]:
    """Generate genuine Bittensor 11 `btauth/1` signed HTTP headers bound to receiver_ss58."""
    return http_auth.sign(
        wallet_or_signer,
        method=method.upper(),
        path=path,
        body=body,
        receiver_ss58=receiver_ss58,
        nonce_ns=nonce_ns,
    )


def verify_btauth_request(
    headers: Mapping[str, str],
    body: bytes,
    *,
    method: str,
    path: str,
    self_hotkey_ss58: str,
    nonce_store: http_auth.InMemoryNonceStore,
    allowed_hotkeys: set[str] | None = None,
    expected_crypto_type: int = bt.CRYPTO_SR25519,
    max_age: float = http_auth.DEFAULT_MAX_AGE,
    require_receiver: bool = True,
) -> http_auth.Caller:
    """Verify incoming `btauth/1` signed HTTP request using Bittensor 11's native verifier.

    Raises:
        bittensor.http_auth.AuthError: on malformed headers, bad signature, wrong receiver,
            stale timestamp, or replayed nonce.
        UnauthorizedHotkeyError: if `allowed_hotkeys` is set and caller is not permitted.
    """
    caller = http_auth.verify(
        headers,
        body,
        method=method.upper(),
        path=path,
        self_hotkey_ss58=self_hotkey_ss58,
        expected_crypto_type=expected_crypto_type,
        max_age=max_age,
        require_receiver=require_receiver,
        nonce_store=nonce_store,
    )
    if allowed_hotkeys is not None and caller.hotkey_ss58 not in allowed_hotkeys:
        raise UnauthorizedHotkeyError(
            f"Hotkey {caller.hotkey_ss58} is not in the miner's permitted validator set"
        )
    return caller
