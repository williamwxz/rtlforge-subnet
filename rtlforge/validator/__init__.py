"""RTLForge Bittensor 11 validator and btauth/1 auth re-exports."""

from rtlforge.auth import (
    UnauthorizedHotkeyError,
    make_dev_keypair,
    resolve_hotkey_ss58,
    sign_btauth_request,
    verify_btauth_request,
)
from rtlforge.validator.validator import (
    MinerTarget,
    RTLForgeValidator,
    run_local_multi_epoch,
    run_subtensor_epoch,
)

__all__ = [
    "MinerTarget",
    "RTLForgeValidator",
    "UnauthorizedHotkeyError",
    "make_dev_keypair",
    "resolve_hotkey_ss58",
    "run_local_multi_epoch",
    "run_subtensor_epoch",
    "sign_btauth_request",
    "verify_btauth_request",
]
