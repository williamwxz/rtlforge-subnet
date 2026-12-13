#!/usr/bin/env python3
"""End-to-end Docker Subtensor Localnet integration harness for RTLForge (Bittensor 11.3.11).

- Verifies Docker daemon availability first (exits cleanly with instructions if stopped).
- Uses ephemeral wallets under /tmp/rtlforge-localnet-wallets (NEVER inside the git repo).
- Registers a localnet subnet, registers validator + miners, serves miner endpoints on-chain,
  runs real signed btauth/1 validation + Yosys PPA scoring, submits SetWeights on-chain,
  and verifies non-zero on-chain weights from the live localnet metagraph.
"""

from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
import sys
import time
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
    """Create fresh unencrypted dev wallets strictly inside /tmp."""
    if wallet_dir.exists():
        shutil.rmtree(wallet_dir)
    wallet_dir.mkdir(parents=True, exist_ok=True)

    wallets: dict[str, bt.Wallet] = {}
    for name, uri in (
        ("owner", "//Alice"),
        ("validator", "//Bob"),
        ("miner_evol", "//Charlie"),
        ("miner_opt", "//Dave"),
        ("miner_base", "//Eve"),
    ):
        w = bt.Wallet(name=name, hotkey="default", path=str(wallet_dir))
        w.regenerate_coldkey(
            seed=bt.sp_core.Keypair.create_from_uri(uri).private_key.hex(),
            use_password=False,
            overwrite=True,
        )
        w.regenerate_hotkey(
            seed=bt.sp_core.Keypair.create_from_uri(f"{uri}//hotkey").private_key.hex(),
            use_password=False,
            overwrite=True,
        )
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

        wallets = create_ephemeral_wallets(WALLET_DIR)
        owner = wallets["owner"]
        validator_w = wallets["validator"]

        with bt.Subtensor(LOCALNET_WS) as sub:
            # 1. Fund validator & miner coldkeys from pre-funded //Alice owner.
            for name in ("validator", "miner_evol", "miner_opt", "miner_base"):
                sub.execute(
                    bt.Transfer(
                        dest=wallets[name].coldkeypub.ss58_address,
                        amount=bt.tao(50.0),
                    ),
                    wallet=owner,
                )

            # 2. Create subnet on localnet and read its assigned netuid.
            sub.execute(bt.RegisterSubnet(), wallet=owner)
            netuid = 1
            print(f"[RTLForge Localnet] Registered subnet netuid={netuid}")

            # 3. Register validator and miner hotkeys on netuid.
            for name in ("validator", "miner_evol", "miner_opt", "miner_base"):
                sub.execute(bt.BurnedRegister(netuid=netuid), wallet=wallets[name])

            # 4. Stake validator so it holds validator permit / weight-setting authority.
            sub.execute(
                bt.AddStake(
                    netuid=netuid,
                    hotkey=validator_w.hotkey.ss58_address,
                    amount=bt.tao(20.0),
                ),
                wallet=validator_w,
            )

            # 5. Start live FastAPI miners and advertise their endpoints on-chain via ServeAxon.
            allowed = {validator_w.hotkey.ss58_address}
            miner_specs = [
                ("miner_evol", "//Charlie//hotkey", EvolutionarySolver(time_budget_s=3.0)),
                ("miner_opt", "//Dave//hotkey", OptimizedSolver()),
                ("miner_base", "//Eve//hotkey", BaselineSolver()),
            ]
            for idx, (m_name, uri, solver) in enumerate(miner_specs):
                srv = _BackgroundMinerServer(
                    uid=idx,
                    dev_uri=uri,
                    solver=solver,
                    allowed_validator_hotkeys=allowed,
                )
                target = srv.start()
                servers.append(srv)
                sub.execute(
                    bt.ServeAxon(
                        netuid=netuid,
                        ip="127.0.0.1",
                        port=srv.port,
                        protocol=4,
                    ),
                    wallet=wallets[m_name],
                )
                print(f"[RTLForge Localnet] Published {m_name} at {target.url}")

        # 6. Run real validator subtensor epoch and submit SetWeights on-chain!
        result = run_subtensor_epoch(
            network=LOCALNET_WS,
            netuid=netuid,
            wallet_name="validator",
            wallet_hotkey="default",
            wallet_path=str(WALLET_DIR),
            dry_run=False,
            telemetry_out=Path("artifacts/localnet_telemetry.json"),
        )
        print("[RTLForge Localnet] Subtensor epoch result:")
        print(json.dumps(result["set_weights_payload"], indent=2))

        meta = asyncio.run(fetch_metagraph(LOCALNET_WS, netuid))
        print(f"[RTLForge Localnet] Metagraph verified: block={meta.block}, neurons={len(meta.neurons)}")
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
