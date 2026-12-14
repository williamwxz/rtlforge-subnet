#!/usr/bin/env python3
"""Live Bittensor Testnet deployment & on-chain SetWeights runner for RTLForge (Bittensor 11.3.11).

Strictly Testnet-only. Never prints or logs mnemonics, seeds, or private keys.
Saves public deployment state (NetUID, block hashes, extrinsic IDs, public SS58s)
to `artifacts/testnet_deploy_state.json` (gitignored) so steps are idempotent.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path
from typing import Any

import bittensor as bt

from rtlforge.miner.solvers import EvolutionarySolver
from rtlforge.validator.validator import _BackgroundMinerServer, run_subtensor_epoch

STATE_FILE = Path("artifacts/testnet_deploy_state.json")
NETWORK = "test"


def load_state() -> dict[str, Any]:
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {"network": NETWORK, "steps": {}}


def save_state(state: dict[str, Any]) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2, default=str) + "\n", encoding="utf-8")


async def fetch_metagraph(netuid: int) -> Any:
    async with bt.Client(NETWORK) as client:
        return await bt.metagraph.fetch(client, netuid)


def get_next_open_block(sub: bt.Subtensor) -> tuple[int, int, int]:
    """Return (current_block, last_registered_block, next_open_block)."""
    blk = int(sub.block)
    rl = int(sub.query(bt.storage.SubtensorModule.NetworkRateLimit, []) or 0)
    reg_at = sub.query_map(bt.storage.SubtensorModule.NetworkRegisteredAt)
    pairs = reg_at.items() if isinstance(reg_at, dict) else reg_at
    last_blk = max((int(v) for _, v in pairs), default=0)
    return blk, last_blk, last_blk + rl


def main() -> int:
    parser = argparse.ArgumentParser(description="Deploy RTLForge to live Bittensor Testnet.")
    parser.add_argument(
        "--netuid",
        type=int,
        default=None,
        help="Existing Testnet NetUID to resume from (skips RegisterSubnet).",
    )
    parser.add_argument(
        "--max-wait-blocks",
        type=int,
        default=35,
        help="Max blocks to wait for NetworkRateLimit opening before failing.",
    )
    args = parser.parse_args()

    owner = bt.Wallet(name="rtlforge_owner", hotkey="default")
    validator_w = bt.Wallet(name="rtlforge_validator", hotkey="default")
    miner_w = bt.Wallet(name="rtlforge_miner", hotkey="default")

    state = load_state()
    state["wallets"] = {
        "owner_coldkey": owner.coldkeypub.ss58_address,
        "owner_hotkey": owner.hotkey.ss58_address,
        "validator_coldkey": validator_w.coldkeypub.ss58_address,
        "validator_hotkey": validator_w.hotkey.ss58_address,
        "miner_coldkey": miner_w.coldkeypub.ss58_address,
        "miner_hotkey": miner_w.hotkey.ss58_address,
    }
    if args.netuid is not None:
        state["netuid"] = args.netuid
    save_state(state)

    with bt.Subtensor(NETWORK) as sub:
        # Step 1: Register subnet if not yet created.
        if "netuid" not in state:
            blk, last_blk, next_open = get_next_open_block(sub)
            rem = next_open - blk
            print(
                f"[Testnet] block={blk}, last_registered={last_blk}, "
                f"next_open={next_open}, remaining={rem} blocks"
            )
            if rem > args.max_wait_blocks:
                print(
                    f"[Testnet] Cooldown too far ({rem} > {args.max_wait_blocks} blocks). Exiting cleanly.",
                    file=sys.stderr,
                )
                return 2

            while int(sub.block) < next_open:
                print(f"[Testnet] Waiting for block {next_open} (now {sub.block})...")
                sub.wait_for_block()

            reg_res = None
            for attempt in range(1, 5):
                cur = int(sub.block)
                print(f"[Testnet] Submitting RegisterSubnet attempt {attempt} at block {cur}...")
                reg_res = sub.execute(
                    bt.RegisterSubnet(hotkey_ss58=owner.hotkey.ss58_address),
                    wallet=owner,
                )
                print(
                    f"[Testnet] RegisterSubnet attempt {attempt}: success={reg_res.success} "
                    f"block_hash={reg_res.block_hash} extrinsic_id={reg_res.extrinsic_id} "
                    f"data={reg_res.data} msg={reg_res.message}"
                )
                if reg_res.success:
                    break
                if "rate limit" in str(reg_res.message).lower():
                    # Check if someone else beat us or if strict '>' needs +1 block.
                    _blk2, last2, next2 = get_next_open_block(sub)
                    if next2 > next_open + 10:
                        print(
                            f"[Testnet] Another registration landed at block {last2}; next window is {next2}.",
                            file=sys.stderr,
                        )
                        return 3
                    sub.wait_for_block()
                else:
                    return 1

            if reg_res is None or not reg_res.success:
                return 1

            netuid = int(reg_res.data["netuid"])
            state["netuid"] = netuid
            state["steps"]["register_subnet"] = {
                "netuid": netuid,
                "block_hash": reg_res.block_hash,
                "extrinsic_id": reg_res.extrinsic_id,
                "data": reg_res.data,
            }
            save_state(state)
        else:
            netuid = int(state["netuid"])
            print(f"[Testnet] Resuming with existing netuid={netuid}")

        # Step 2: Set subnet identity on Testnet.
        if "set_identity" not in state["steps"]:
            id_res = sub.execute(
                bt.SetSubnetIdentity(
                    netuid=netuid,
                    subnet_name="RTLForge",
                    github_repo="https://github.com/williamwxz/rtlforge-subnet",
                    description=(
                        "Decentralized Hardware RTL & Embedded Kernel Optimization Subnet "
                        "(Bittensor 11 btauth/1 + real Icarus Verilog & Yosys PPA verification)"
                    ),
                ),
                wallet=owner,
            )
            print(
                f"[Testnet] SetSubnetIdentity(netuid={netuid}): success={id_res.success} "
                f"block_hash={id_res.block_hash} extrinsic_id={id_res.extrinsic_id} msg={id_res.message}"
            )
            state["steps"]["set_identity"] = {
                "success": id_res.success,
                "block_hash": id_res.block_hash,
                "extrinsic_id": id_res.extrinsic_id,
                "message": id_res.message,
            }
            save_state(state)

        # Step 3: Disable commit-reveal if allowed (otherwise validator falls back to CommitWeights).
        if "disable_commit_reveal" not in state["steps"]:
            hp_res = sub.execute(
                bt.SetHyperparameter(
                    netuid=netuid, name="commit_reveal_weights_enabled", value=False
                ),
                wallet=owner,
            )
            print(
                f"[Testnet] SetHyperparameter(commit_reveal_weights_enabled=False): "
                f"success={hp_res.success} msg={hp_res.message}"
            )
            state["steps"]["disable_commit_reveal"] = {
                "success": hp_res.success,
                "block_hash": hp_res.block_hash,
                "extrinsic_id": hp_res.extrinsic_id,
                "message": hp_res.message,
            }
            save_state(state)

        # Step 4: Attempt StartCall (activate emissions).
        if "start_call" not in state["steps"] or not state["steps"]["start_call"].get("success"):
            st_res = sub.execute(bt.StartCall(netuid=netuid), wallet=owner)
            print(
                f"[Testnet] StartCall(netuid={netuid}): success={st_res.success} "
                f"block_hash={st_res.block_hash} extrinsic_id={st_res.extrinsic_id} msg={st_res.message}"
            )
            state["steps"]["start_call"] = {
                "success": st_res.success,
                "block_hash": st_res.block_hash,
                "extrinsic_id": st_res.extrinsic_id,
                "message": st_res.message,
            }
            save_state(state)

        # Step 5: Fund rtlforge_validator (0.45 tTAO) and rtlforge_miner (0.15 tTAO) leanly.
        if "fund_wallets" not in state["steps"]:
            fund_results: dict[str, Any] = {}
            for label, target_w, amount in (
                ("validator", validator_w, 0.45),
                ("miner", miner_w, 0.15),
            ):
                tr = sub.execute(
                    bt.Transfer(
                        dest_ss58=target_w.coldkeypub.ss58_address,
                        amount_tao=bt.tao(amount),
                    ),
                    wallet=owner,
                )
                print(
                    f"[Testnet] Transfer({label}, {amount} tTAO): success={tr.success} "
                    f"block_hash={tr.block_hash} extrinsic_id={tr.extrinsic_id} msg={tr.message}"
                )
                fund_results[label] = {
                    "amount_tao": amount,
                    "success": tr.success,
                    "block_hash": tr.block_hash,
                    "extrinsic_id": tr.extrinsic_id,
                    "message": tr.message,
                }
            state["steps"]["fund_wallets"] = fund_results
            save_state(state)

        # Step 6: Burn-register validator & miner onto live Testnet netuid.
        if "register_neurons" not in state["steps"]:
            reg_neurons: dict[str, Any] = {}
            for label, w in (("validator", validator_w), ("miner", miner_w)):
                r = sub.execute(
                    bt.BurnedRegister(
                        netuid=netuid,
                        hotkey_ss58=w.hotkey.ss58_address,
                        max_burn_tao=bt.tao(0.1),
                    ),
                    wallet=w,
                )
                print(
                    f"[Testnet] BurnedRegister({label}): success={r.success} "
                    f"block_hash={r.block_hash} extrinsic_id={r.extrinsic_id} msg={r.message}"
                )
                reg_neurons[label] = {
                    "success": r.success,
                    "block_hash": r.block_hash,
                    "extrinsic_id": r.extrinsic_id,
                    "message": r.message,
                }
            state["steps"]["register_neurons"] = reg_neurons
            save_state(state)

        # Step 7: Stake validator (0.35 tTAO) on our netuid.
        if "stake_validator" not in state["steps"]:
            stk = sub.execute(
                bt.AddStake(
                    hotkey_ss58=validator_w.hotkey.ss58_address,
                    netuid=netuid,
                    amount_tao=bt.tao(0.35),
                    slippage_protection=False,
                ),
                wallet=validator_w,
            )
            print(
                f"[Testnet] AddStake(validator, 0.35 tTAO): success={stk.success} "
                f"block_hash={stk.block_hash} extrinsic_id={stk.extrinsic_id} msg={stk.message}"
            )
            state["steps"]["stake_validator"] = {
                "success": stk.success,
                "block_hash": stk.block_hash,
                "extrinsic_id": stk.extrinsic_id,
                "message": stk.message,
            }
            save_state(state)

    # Step 8: Start local EvolutionarySolver FastAPI miner, ServeAxon on Testnet, run live epoch!
    meta_pre = asyncio.run(fetch_metagraph(netuid))
    val_has_permit = any(
        n.hotkey == validator_w.hotkey.ss58_address and n.validator_permit
        for n in meta_pre.neurons
    )
    owner_has_permit = any(
        n.hotkey == owner.hotkey.ss58_address and n.validator_permit
        for n in meta_pre.neurons
    )
    print(
        f"[Testnet] Pre-epoch metagraph block={meta_pre.block} neurons={len(meta_pre.neurons)} "
        f"val_vpermit={val_has_permit} owner_vpermit={owner_has_permit}"
    )

    active_val_name = "rtlforge_validator" if val_has_permit or not owner_has_permit else "rtlforge_owner"
    active_val_hk = (
        validator_w.hotkey.ss58_address
        if active_val_name == "rtlforge_validator"
        else owner.hotkey.ss58_address
    )
    allowed_hks = {validator_w.hotkey.ss58_address, owner.hotkey.ss58_address}

    srv = _BackgroundMinerServer(
        uid=2,
        hotkey_ss58=miner_w.hotkey.ss58_address,
        solver=EvolutionarySolver(time_budget_s=4.0),
        allowed_validator_hotkeys=allowed_hks,
    )
    try:
        target = srv.start()
        with bt.Subtensor(NETWORK) as sub:
            ax = sub.execute(
                bt.ServeAxon(netuid=netuid, ip="198.51.100.1", port=srv.port, protocol=4),
                wallet=miner_w,
            )
            print(
                f"[Testnet] ServeAxon(miner @ 198.51.100.1:{srv.port} -> {target.url}): "
                f"success={ax.success} block_hash={ax.block_hash} extrinsic_id={ax.extrinsic_id}"
            )
            state["steps"]["serve_axon"] = {
                "success": ax.success,
                "port": srv.port,
                "block_hash": ax.block_hash,
                "extrinsic_id": ax.extrinsic_id,
            }
            save_state(state)
            sub.wait_for_block()

        print(f"[Testnet] Running live validation epoch using validator={active_val_name} ({active_val_hk})...")
        epoch_res = run_subtensor_epoch(
            network=NETWORK,
            netuid=netuid,
            wallet_name=active_val_name,
            wallet_hotkey="default",
            dry_run=False,
            axon_host_override="127.0.0.1",
            telemetry_out=Path("artifacts/testnet_telemetry.json"),
        )
        print("[Testnet] Live set_weights_result:", epoch_res["set_weights_result"])
        print("[Testnet] Submitted weights payload:", json.dumps(epoch_res["set_weights_payload"]))
        state["steps"]["live_epoch"] = {
            "validator_wallet": active_val_name,
            "set_weights_success": epoch_res["set_weights_success"],
            "set_weights_block_hash": epoch_res["set_weights_block_hash"],
            "set_weights_extrinsic_id": epoch_res["set_weights_extrinsic_id"],
            "set_weights_result": epoch_res["set_weights_result"],
            "set_weights_payload": epoch_res["set_weights_payload"],
        }
        save_state(state)
    finally:
        srv.stop()

    # Step 9: Read back final Testnet metagraph & balances.
    time.sleep(2.0)
    meta_post = asyncio.run(fetch_metagraph(netuid))
    neurons_summary = [
        {
            "uid": int(n.uid),
            "hotkey": str(n.hotkey),
            "coldkey": str(n.coldkey),
            "total_stake": str(n.total_stake),
            "validator_permit": bool(n.validator_permit),
            "axon": str(n.axon) if n.axon else None,
        }
        for n in meta_post.neurons
    ]
    state["final_metagraph"] = {
        "block": int(meta_post.block),
        "neurons": neurons_summary,
    }
    with bt.Subtensor(NETWORK) as sub:
        val_uid = next(
            (int(n.uid) for n in meta_post.neurons if n.hotkey == active_val_hk),
            None,
        )
        if val_uid is not None:
            onchain_w = sub.query(bt.storage.SubtensorModule.Weights, [netuid, val_uid])
            state["onchain_weights"] = {"val_uid": val_uid, "weights": onchain_w}
            print(f"[Testnet] SubtensorModule.Weights[{netuid}, {val_uid}] = {onchain_w}")
        state["remaining_balances"] = {
            "owner": str(sub.read("balance", address=owner.coldkeypub.ss58_address)),
            "validator": str(sub.read("balance", address=validator_w.coldkeypub.ss58_address)),
            "miner": str(sub.read("balance", address=miner_w.coldkeypub.ss58_address)),
        }
    save_state(state)
    print("[Testnet] Final balances:", json.dumps(state["remaining_balances"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
