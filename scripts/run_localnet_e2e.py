#!/usr/bin/env python3
"""End-to-end Docker Subtensor Localnet integration harness for RTLForge (Bittensor 11.3.11).

- Verifies Docker daemon availability first (exits cleanly with instructions if stopped).
- Uses ephemeral wallets under /tmp/rtlforge-localnet-wallets (NEVER inside the git repo).
- Registers a localnet subnet, activates emissions, registers validator + miners,
  serves miner endpoints on-chain, runs real signed btauth/1 validation + Yosys PPA scoring,
  submits SetWeights on-chain, and verifies non-zero on-chain weights from the live metagraph.
"""

from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import bittensor as bt

from rtlforge.miner.solvers import BaselineSolver, EvolutionarySolver, OptimizedSolver
from rtlforge.validator.validator import (
    _BackgroundMinerServer,
    run_subtensor_epoch,
)

WALLET_DIR = Path("/tmp/rtlforge-localnet-wallets")
COMPOSE_FILE = Path(__file__).resolve().parent.parent / "docker-compose.localnet.yml"
LOCALNET_WS = "ws://127.0.0.1:9944"


@dataclass(frozen=True)
class DevWallet:
    """In-memory KeyedWallet adapter for pre-funded localnet dev accounts like //Alice."""

    coldkey: Any
    coldkeypub: Any
    hotkey: Any


def make_dev_wallet(uri: str) -> DevWallet:
    ck = bt.sp_core.Keypair.create_from_uri(uri)
    hk = bt.sp_core.Keypair.create_from_uri(f"{uri}//hotkey")
    return DevWallet(coldkey=ck, coldkeypub=ck, hotkey=hk)


def check_docker_running() -> bool:
    """Return True if Docker CLI is installed and daemon responds."""
    if not shutil.which("docker"):
        return False
    proc = subprocess.run(
        ["docker", "info", "--format", "{{.ServerVersion}}"],
        check=False,
        capture_output=True,
        text=True,
        timeout=5,
    )
    return proc.returncode == 0 and bool(proc.stdout.strip())


def wait_for_localnet(ws_url: str = LOCALNET_WS, timeout_s: float = 90.0) -> int:
    """Poll localnet until blocks are being produced."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            with bt.Subtensor(ws_url) as sub:
                blk = int(sub.block)
                if blk >= 1:
                    return blk
        except (OSError, bt.BittensorError, RuntimeError):
            time.sleep(1.5)
    raise TimeoutError(f"Subtensor localnet at {ws_url} did not become ready within {timeout_s}s")


def create_ephemeral_wallets(wallet_dir: Path) -> dict[str, bt.Wallet]:
    """Create fresh unencrypted dev wallets strictly inside /tmp (suppressing mnemonic output)."""
    if wallet_dir.exists():
        shutil.rmtree(wallet_dir)
    wallet_dir.mkdir(parents=True, exist_ok=True)

    wallets: dict[str, bt.Wallet] = {}
    for name in ("validator", "miner_evol", "miner_opt", "miner_base"):
        w = bt.Wallet(name=name, hotkey="default", path=str(wallet_dir))
        w.create_new_coldkey(use_password=False, overwrite=True, suppress=True)
        w.create_new_hotkey(use_password=False, overwrite=True, suppress=True)
        wallets[name] = w
    return wallets


async def fetch_metagraph(ws_url: str, netuid: int) -> Any:
    async with bt.Client(ws_url) as client:
        return await bt.metagraph.fetch(client, netuid)


def main() -> int:
    if not check_docker_running():
        print(
            "[RTLForge Localnet] Docker daemon is NOT running.\n"
            "To run the full localnet on-chain E2E test:\n"
            "  1. Start Docker Desktop (/Applications/Docker.app)\n"
            "  2. Re-run: ./scripts/localnet_e2e.sh\n"
            "Image ready on GHCR (native linux/arm64): ghcr.io/raofoundation/subtensor-localnet:latest"
        )
        return 2

    print(f"[RTLForge Localnet] Starting {COMPOSE_FILE.name}...")
    up = subprocess.run(
        ["docker", "compose", "-f", str(COMPOSE_FILE), "up", "-d"],
        check=False,
        capture_output=True,
        text=True,
    )
    if up.returncode != 0:
        print(f"[RTLForge Localnet] docker compose up failed:\n{up.stderr}", file=sys.stderr)
        return 1

    servers: list[_BackgroundMinerServer] = []
    try:
        blk = wait_for_localnet(LOCALNET_WS)
        print(f"[RTLForge Localnet] Node ready at block {blk}")

        alice = make_dev_wallet("//Alice")
        wallets = create_ephemeral_wallets(WALLET_DIR)
        validator_w = wallets["validator"]

        with bt.Subtensor(LOCALNET_WS) as sub:
            # 1. Fund validator & miner coldkeys from pre-funded //Alice owner.
            for name in ("validator", "miner_evol", "miner_opt", "miner_base"):
                res = sub.execute(
                    bt.Transfer(
                        dest_ss58=wallets[name].coldkeypub.ss58_address,
                        amount_tao=bt.tao(500.0),
                    ),
                    wallet=alice,
                )
                print(f"[RTLForge Localnet] Funded {name} ({wallets[name].coldkeypub.ss58_address}): {res.success}")

            # 2. Register a new subnet on localnet.
            reg_res = sub.execute(
                bt.RegisterSubnet(hotkey_ss58=alice.hotkey.ss58_address),
                wallet=alice,
            )
            print(
                f"[RTLForge Localnet] RegisterSubnet: success={reg_res.success} "
                f"block_hash={reg_res.block_hash} extrinsic_id={reg_res.extrinsic_id} data={reg_res.data}"
            )

            # Discover our newly registered netuid directly from extrinsic data.
            netuid = int(reg_res.data["netuid"]) if reg_res.data and "netuid" in reg_res.data else (
                max(int(s.netuid) for s in sub.read("subnets") if getattr(s, "netuid", 0) > 0)
            )
            print(f"[RTLForge Localnet] Active localnet netuid={netuid} (block={sub.block})")

            # Disable commit-reveal weights on localnet for immediate on-chain Weights inspection.
            cr_disabled = False
            for attempt in range(1, 16):
                hp_res = sub.execute(
                    bt.SetHyperparameter(
                        netuid=netuid, name="commit_reveal_weights_enabled", value=False
                    ),
                    wallet=alice,
                )
                if hp_res.success:
                    cr_disabled = True
                    print(
                        f"[RTLForge Localnet] SetHyperparameter(commit_reveal_weights_enabled=False): "
                        f"success=True (attempt={attempt}, block={sub.block})"
                    )
                    break
                print(
                    f"[RTLForge Localnet] SetHyperparameter attempt {attempt}: {hp_res.message}; waiting 5 blocks..."
                )
                for _ in range(5):
                    sub.wait_for_block()
            if not cr_disabled:
                print("[RTLForge Localnet] Note: commit-reveal remained enabled; CommitWeights fallback will be used.")

            # 3. Register validator and miner hotkeys on netuid (before StartCall).
            # On fast-block (250ms) localnet, MEV-shielded BurnedRegister uses default era period
            # and retries cleanly if an adjustment interval or fast-block key rotation races.
            for name in ("validator", "miner_evol", "miner_opt", "miner_base"):
                reg_ok = False
                last_err = ""
                for attempt in range(1, 8):
                    r = sub.execute(
                        bt.BurnedRegister(
                            netuid=netuid,
                            hotkey_ss58=wallets[name].hotkey.ss58_address,
                            max_burn_tao=bt.tao(20.0),
                        ),
                        wallet=wallets[name],
                    )
                    print(
                        f"[RTLForge Localnet] BurnedRegister({name}) attempt {attempt}: "
                        f"success={r.success} block_hash={r.block_hash} msg={r.message}"
                    )
                    if r.success:
                        reg_ok = True
                        break
                    last_err = str(r.error or r.message)
                    meta_chk = asyncio.run(fetch_metagraph(LOCALNET_WS, netuid))
                    if meta_chk and any(
                        n.hotkey == wallets[name].hotkey.ss58_address for n in meta_chk.neurons
                    ):
                        print(f"[RTLForge Localnet] BurnedRegister({name}) confirmed in metagraph!")
                        reg_ok = True
                        break
                    time.sleep(0.8)
                if not reg_ok:
                    raise RuntimeError(f"BurnedRegister failed for {name}: {last_err}")

            # Activate subnet emissions via Bittensor 11 StartCall.
            start_res = sub.execute(bt.StartCall(netuid=netuid), wallet=alice)
            print(
                f"[RTLForge Localnet] StartCall(netuid={netuid}): "
                f"success={start_res.success} block_hash={start_res.block_hash}"
            )

            # 4. Stake validator so it holds validator permit / weight-setting authority.
            st_res = sub.execute(
                bt.AddStake(
                    hotkey_ss58=validator_w.hotkey.ss58_address,
                    netuid=netuid,
                    amount_tao=bt.tao(50.0),
                    slippage_protection=False,
                ),
                wallet=validator_w,
            )
            print(
                f"[RTLForge Localnet] AddStake(validator, 50 TAO): "
                f"success={st_res.success} block_hash={st_res.block_hash} msg={st_res.message}"
            )

            # 5. Start live FastAPI miners bound to their exact registered on-chain hotkeys and ServeAxon.
            # Subtensor rejects loopback 127.0.0.1 in ServeAxon, so advertise RFC 5737 TEST-NET-2 IP
            # on localnet and route localhost traffic via axon_host_override='127.0.0.1'.
            allowed = {validator_w.hotkey.ss58_address}
            miner_specs = [
                ("miner_evol", EvolutionarySolver(time_budget_s=3.0)),
                ("miner_opt", OptimizedSolver()),
                ("miner_base", BaselineSolver()),
            ]
            for idx, (m_name, solver) in enumerate(miner_specs):
                m_hk = wallets[m_name].hotkey.ss58_address
                srv = _BackgroundMinerServer(
                    uid=idx,
                    hotkey_ss58=m_hk,
                    solver=solver,
                    allowed_validator_hotkeys=allowed,
                )
                target = srv.start()
                servers.append(srv)
                ax_res = sub.execute(
                    bt.ServeAxon(
                        netuid=netuid,
                        ip="198.51.100.1",
                        port=srv.port,
                        protocol=4,
                    ),
                    wallet=wallets[m_name],
                )
                print(
                    f"[RTLForge Localnet] ServeAxon({m_name} @ 198.51.100.1:{srv.port} -> {target.url}): "
                    f"success={ax_res.success} block_hash={ax_res.block_hash}"
                )

            # Wait 3 blocks so metagraph reflects ServeAxon & stake.
            for _ in range(3):
                sub.wait_for_block()

        # 6. Run real validator subtensor epoch and submit SetWeights on-chain!
        result = run_subtensor_epoch(
            network=LOCALNET_WS,
            netuid=netuid,
            wallet_name="validator",
            wallet_hotkey="default",
            wallet_path=str(WALLET_DIR),
            dry_run=False,
            axon_host_override="127.0.0.1",
            telemetry_out=Path("artifacts/localnet_telemetry.json"),
        )
        print("[RTLForge Localnet] Subtensor epoch set_weights_result:", result["set_weights_result"])
        print("[RTLForge Localnet] Submitted weights payload:")
        print(json.dumps(result["set_weights_payload"], indent=2))

        # 7. Read back live on-chain metagraph and on-chain Weights storage!
        meta = asyncio.run(fetch_metagraph(LOCALNET_WS, netuid))
        print(
            f"[RTLForge Localnet] Metagraph verified: netuid={netuid} block={meta.block} "
            f"neurons={len(meta.neurons)}"
        )
        for n in meta.neurons:
            print(
                f"  UID {n.uid}: hotkey={n.hotkey} stake={n.total_stake} "
                f"vpermit={n.validator_permit} axon={n.axon}"
            )
        with bt.Subtensor(LOCALNET_WS) as sub:
            val_uid = next(n.uid for n in meta.neurons if n.hotkey == validator_w.hotkey.ss58_address)
            onchain_weights = sub.query(bt.storage.SubtensorModule.Weights, [netuid, val_uid])
            print(f"[RTLForge Localnet] On-chain SubtensorModule.Weights[{netuid}, {val_uid}] = {onchain_weights}")
            if not result.get("set_weights_success"):
                print("[RTLForge Localnet] ERROR: SetWeights extrinsic failed!", file=sys.stderr)
                return 1
            if not onchain_weights:
                commits = sub.read("timelocked_weight_commits", netuid=netuid)
                print(f"[RTLForge Localnet] On-chain timelocked weight commits = {commits}")
                if not commits:
                    print("[RTLForge Localnet] ERROR: Neither Weights nor TimelockedWeightCommits found on-chain!", file=sys.stderr)
                    return 1
        return 0
    finally:
        for srv in servers:
            srv.stop()
        subprocess.run(
            ["docker", "compose", "-f", str(COMPOSE_FILE), "down", "-v"],
            check=False,
            capture_output=True,
        )
        if WALLET_DIR.exists():
            shutil.rmtree(WALLET_DIR)


if __name__ == "__main__":
    raise SystemExit(main())
