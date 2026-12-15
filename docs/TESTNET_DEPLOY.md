# RTLForge Testnet & Localnet Deployment Guide (Bittensor 11.3.11)

For **read-only verification** of the two finalized votes, use the [NetUID 723 evidence](TESTNET_PROOF.md#verify-the-finalized-block). The setup steps below describe a separate deployment with Bittensor 11.3.11. They can change chain state. They are unnecessary for viewing V3 or replaying the filter locally.

> **Security Rule:** Never store wallet files, mnemonics, or private keys inside this repository. Localnet tests use ephemeral wallets in `/tmp/rtlforge-localnet-wallets`; Testnet wallets stay in `~/.bittensor/wallets/` (gitignored).

---

## Option A: One-Command Subtensor Localnet E2E (Zero tTAO Required)

Requires Docker Desktop running (`/Applications/Docker.app`). Uses `ghcr.io/raofoundation/subtensor-localnet:latest` (native `linux/arm64` on Apple Silicon).

```bash
chmod +x scripts/localnet_e2e.sh
./scripts/localnet_e2e.sh
```

This harness automatically:
1. Verifies Docker daemon availability and launches `docker-compose.localnet.yml`.
2. Creates ephemeral dev wallets (`//Alice` owner, `//Bob` validator, `//Charlie`/`//Dave`/`//Eve` miners) in `/tmp/rtlforge-localnet-wallets`.
3. Registers a localnet subnet, registers validator & miners, stakes validator, starts live `btauth/1` FastAPI miners, and publishes their endpoints via `bt.ServeAxon`.
4. Executes `rtlforge-validator` against `ws://127.0.0.1:9944`, submits real on-chain `SetWeights`, verifies the updated metagraph, and tears down cleanly.

---

## Option B: Live Bittensor Testnet Deployment (HackQuest Track 1 NetUID)

### Step 1 — Check Live Testnet Registration Lock Cost
```bash
.venv/bin/btcli --network test subnet create-cost
# Verified 2026-12-13: create_cost = τ1.000000000 (1.0 tTAO)
```
Or via helper script: `./scripts/testnet_deploy.sh check-cost`.

### Step 2 — Create Wallets Outside the Repo & Fund with Testnet TAO (`tTAO`)
```bash
./scripts/testnet_deploy.sh create-wallets
```
Copy the `rtlforge_owner` coldkey SS58 address and request **≥ 2.5 tTAO** (1.0 tTAO subnet lock + registration burns + validator stake + tx fees) from the official Bittensor Discord (`https://discord.gg/bittensor`, `#testnet` channel). Verify receipt:
```bash
./scripts/testnet_deploy.sh show-balances
```

### Step 3 — Create & Activate Your RTLForge Testnet Subnet
```bash
# 1. Create the subnet and record the assigned <NETUID>
.venv/bin/btcli --network test subnet create --wallet rtlforge_owner

# 2. Check post-registration waiting period, then activate emissions (Bittensor 11 syntax!)
.venv/bin/btcli --network test hparams check-start --netuid <NETUID>
.venv/bin/btcli --network test hparams start --netuid <NETUID> --wallet rtlforge_owner
```
> **Bittensor 11.3.11 note:** Subnet activation moved from legacy `subnet start` to `btcli --network test hparams start --netuid <NETUID>`.

### Step 4 — Register Validator & Miner Hotkeys and Stake Validator
```bash
# Transfer a small tTAO buffer from owner to validator and miner coldkeys, then:
./scripts/testnet_deploy.sh register-neurons <NETUID>

# Stake validator hotkey on <NETUID> so it holds weight-setting permission:
.venv/bin/btcli --network test stake add --netuid <NETUID> --wallet rtlforge_validator --wallet-hotkey default --amount 0.5
```

The current miner requires one designated validator and the [sealed protocol](SEALED_ROUNDS.md). The [15 December FIR round](TESTNET_PROOF.md) used registered miners over loopback with one validator, then submitted only the vote to Testnet 723. The 14 December PID round predates sealing. Use protected transport for any nonlocal use.

### Step 5 — Launch Live `btauth/1` Miner & Publish Its Endpoint
```bash
# Terminal 1: Start the Evolutionary Yosys-search miner
.venv/bin/rtlforge-miner \
  --host 0.0.0.0 --port 8091 \
  --validator "<VALIDATOR_HOTKEY_SS58>" \
  --solver evolutionary \
  --wallet-name rtlforge_miner --wallet-hotkey default

# Terminal 2: Publish the miner's reachable IP:port to the Testnet metagraph
./scripts/testnet_deploy.sh serve-miner <NETUID> <PUBLIC_IP> 8091
```

### Step 6 — Run Live Validator & Submit On-Chain Weights (`SetWeights`)
```bash
# Dry-run first to verify metagraph discovery, btauth/1 signing, and Yosys generic-gate proxy scoring:
.venv/bin/rtlforge-validator \
  --mode subtensor --network test --netuid <NETUID> \
  --wallet-name rtlforge_validator --wallet-hotkey default \
  --dry-run

# Submit live weights on-chain:
.venv/bin/rtlforge-validator \
  --mode subtensor --network test --netuid <NETUID> \
  --wallet-name rtlforge_validator --wallet-hotkey default \
  --no-dry-run
```

### Step 7 — Capture Evidence for HackQuest Submission
```bash
./scripts/testnet_deploy.sh inspect <NETUID>
```
Record the following in your HackQuest Track 1 submission:
- **Testnet `NetUID`** and owner coldkey SS58 address
- Output of `btcli --network test subnet show <NETUID>` showing `state: started`
- Output of `btcli --network test subnet metagraph <NETUID>` showing active validator + miner UIDs with non-zero weights/incentives
- Explorer link / screenshot from `rtlforge-dashboard` (`http://127.0.0.1:8080`)
