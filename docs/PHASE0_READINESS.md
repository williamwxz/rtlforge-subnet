# Phase 0 Readiness Report — 2026 Bittensor Global Hackathon (Track 1)

> Historical pre-deployment snapshot. For the subsequent registration and both finalized votes see [Testnet 723 evidence](TESTNET_PROOF.md).

- **Linear Ticket:** WIL-152
- **Deadline:** 2027-01-12
- **Audit Date:** 2026-12-13
- **Host:** macOS `27.2.1` (`arm64` / Apple Silicon, dodeca-core)
- **Branch:** `phase0-bootstrap`

---

## 1. Local Toolchain Audit (`arm64`)

| Tool | Status | Version / Details |
| :--- | :--- | :--- |
| System `python3` | Installed (incompatible with `bittensor`) | `Python 3.15.2` (`/opt/homebrew/bin/python3`) — `bittensor 11.3.11` requires `<3.15,>=3.10` |
| `uv` | Installed | `uv 0.13.10` (`/opt/homebrew/bin/uv`), with `CPython 3.12.16` and `3.10.22` available |
| Project `.venv` | Created (gitignored) | `Python 3.12.16` via `uv venv .venv --python 3.12` |
| Homebrew | Installed | `Homebrew 7.0.21` (`/opt/homebrew/bin/brew`) |
| Docker Desktop | Installed, **daemon stopped** | CLI `29.9.2`, Desktop `4.98.0` (`/Applications/Docker.app`); `docker.sock` absent until app is started |
| `btcli` (global) | Not installed globally | Installed in `.venv/bin/btcli` (`11.3.11`, bundled in `bittensor==11.3.11`) |
| `yosys` | Not installed yet | Native `arm64_golden_gate` bottle `0.71` available via `brew` |
| `iverilog` (`icarus-verilog`) | Not installed yet | Native `arm64_golden_gate` bottle `13.0` available via `brew` |
| `verilator` | Not installed yet | Native `arm64_golden_gate` bottle `5.054` available via `brew` |

---

## 2. Bittensor Subnet Template & SDK Findings (Critical Architecture Note)

The official `RaoFoundation/bittensor-subnet-template` (`main` @ `539b77c`) was scaffolded cleanly into this repository (without nested `.git`, preserving our repo's git history; upstream README archived at `docs/UPSTREAM_TEMPLATE_README.md`).

### Critical Day-1 Discovery: Bittensor 11 Architecture Shift
1. **Upstream template is archived (legacy v10):** `RaoFoundation/bittensor-subnet-template` commit `539b77c` explicitly marks the repository **archived and superseded by Bittensor 11**. It targets the removed `Axon`/`Dendrite`/`Synapse` networking stack.
2. **Bittensor `11.3.11` removes `Axon`/`Dendrite`/`Synapse`:** Verified in `.venv`:
   - `bittensor.__version__ == "11.3.11"` (backed by `bittensor-core==0.1.18`)
   - `hasattr(bt, "Axon") == False`, `hasattr(bt, "Dendrite") == False`, `hasattr(bt, "Synapse") == False`
   - **Bittensor 11 replacement:** Bring-your-own HTTP stack (e.g., **FastAPI** for miners, **httpx** for validators) authenticated with `bittensor.http_auth` (`sign`, `verify`, `InMemoryNonceStore`, `btauth/1`), plus `bt.Subtensor`, `bt.Metagraph`, `bt.SetWeights`, and `bt.CommitWeights`.
3. **`bittensor-cli` is now superseded by `bittensor`:** PyPI `bittensor-cli==9.23.2` has metadata `Superseded-by: https://pypi.org/project/bittensor/` and `RaoFoundation/btcli` was archived on 2026-12-06. Installing `bittensor==11.3.11` directly provides `.venv/bin/btcli` (`11.3.11`). Do **not** install legacy `bittensor-cli` into `.venv` or it will overwrite `btcli` 11.3.11.
4. **Legacy `setup.py` packaging note:** Upstream `setup.py` has an unused `from pkg_resources import parse_requirements`, which fails under `setuptools==84.2.1` (Python 3.12). In Phase 1, replace `setup.py` with a modern `pyproject.toml` and build miners/validators natively on Bittensor 11 (`FastAPI` + `httpx` + `bittensor.http_auth`) rather than legacy `template/base/*`.

### Verified `.venv` Commands
```bash
# Recreate local environment
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python bittensor -r requirements.txt

# Verified outputs (2026-12-13)
.venv/bin/python -c "import bittensor; print(bittensor.__version__)"
# -> 11.3.11

.venv/bin/btcli --version
# -> 11.3.11
```

---

## 3. Live Testnet & Localnet Readiness

### Live Bittensor Testnet (`wss://test.finney.opentensor.ai:443`) — VERIFIED
- **SDK connectivity (`bt.Subtensor`):** Connected cleanly to `wss://test.finney.opentensor.ai:443`.
  - Observed live block height: **`8654561`** (finalized: **`8654558`**).
- **Exact `btcli 11.3.11` CLI syntax** (note: `--network` / `-n` is a global flag before the subcommand, and `subnet create-cost` replaces legacy `subnet lock-cost`):
  ```bash
  .venv/bin/btcli --network test subnet create-cost
  # or explicit endpoint:
  .venv/bin/btcli --network wss://test.finney.opentensor.ai:443 subnet create-cost
  ```
- **Observed live Testnet subnet registration lock cost (2026-12-13):**
  ```text
  create_cost  τ1.000000000
          tao  1.0
  ```
- **Observed Testnet neuron registration burn cost** (via `.venv/bin/btcli --network test subnet list`): `τ0.000500000` on active subnets.

### Localnet (`ghcr.io/raofoundation/subtensor-localnet`) — READY ONCE DOCKER DESKTOP STARTS
- **Docker daemon status:** Currently **stopped** (`unix:///Users/wzhang-mac-mini/.docker/run/docker.sock: no such file or directory`). Start `/Applications/Docker.app` before running localnet.
- **Registry & Architecture check:** Direct OCI Registry v2 inspection of `ghcr.io/raofoundation/subtensor-localnet` confirmed:
  - Publicly pullable without authentication (tags include `latest`, `main`, `devnet`, `testnet`).
  - Ships a **native `linux/arm64` manifest** (`sha256:8f6fa0129a146855d72dd2ab6747071d3a440745c487b8c4a2db1d5ea180ad22`) alongside `linux/amd64` — zero Rosetta emulation overhead on Apple Silicon.
- **Run command (once Docker Desktop is started):**
  ```bash
  docker pull ghcr.io/raofoundation/subtensor-localnet:devnet
  docker run --rm --name subtensor-localnet -p 9944:9944 -p 9945:9945 \
    ghcr.io/raofoundation/subtensor-localnet:devnet
  ```

---

## 4. EDA / Hardware Verification Tool Feasibility (Candidate #1: RTLForge)

Local `<1s` Verilog RTL verification on this Apple Silicon Mac (`arm64`) is **fully feasible via native pre-built Homebrew bottles** (zero compilation from source):

| Formula | Latest Stable | Native `arm64_golden_gate` Bottle | Purpose |
| :--- | :--- | :--- | :--- |
| `yosys` | `0.71` | Yes | Verilog RTL synthesis, lint, gate-count/area metrics, formal equivalence (`equiv_*`) |
| `icarus-verilog` (`iverilog`, `vvp`) | `13.0` | Yes | Fast Verilog compilation & testbench simulation |
| `verilator` | `5.054` | Yes | High-speed SystemVerilog lint + cycle-accurate C++ simulation |

- **Fastest local install path (~10–20s total):**
  ```bash
  brew install yosys icarus-verilog
  # Optional for SystemVerilog / high-throughput simulation:
  brew install verilator
  ```
- **Expected local latency:** Typical single-module Verilog compile + testbench run (`iverilog` + `vvp`) completes in **20–150ms** and `yosys` synthesis/equivalence checks in **50–300ms** on Apple Silicon — comfortably under `<1s`.
- **Sandboxing note:** When evaluating untrusted miner RTL submissions on a real validator, run `iverilog`/`yosys` inside an unprivileged, network-disabled, CPU/memory-capped container (Docker / gVisor / nsjail) with strict per-task timeouts to prevent infinite loops or `$system` shell escapes.

---

## 5. Blockers & Next Steps (Testnet TAO Faucet + Wallet Setup)

1. **Docker Desktop is not running:** Launch `/Applications/Docker.app` to enable localnet testing (`ghcr.io/raofoundation/subtensor-localnet:devnet`) with pre-funded dev accounts (`Alice`) — fastest path for Day-1/Day-2 iteration without waiting on Testnet TAO.
2. **Testnet TAO (`tTAO`) acquisition (manual human step):**
   - `btcli 11.3.11` has **no built-in public testnet faucet command**, and automated public testnet faucets are typically disabled/rate-limited.
   - **Step A (local wallet creation — keep outside repo in default `~/.bittensor/wallets/`):**
     ```bash
     .venv/bin/btcli wallet create --wallet owner --wallet-hotkey default
     .venv/bin/btcli wallet create --wallet validator --wallet-hotkey default
     .venv/bin/btcli wallet create --wallet miner --wallet-hotkey default
     .venv/bin/btcli wallet show --wallet owner
     ```
   - **Step B (fund coldkey with ≥2 tTAO — 1.0 tTAO for subnet creation lock + buffer for miner/validator registrations and tx fees):**
     - Join the official Bittensor / Opentensor Discord (`https://discord.gg/bittensor`), go to the `#testnet` / developer faucet channel, and request `tTAO` to your `owner` coldkey SS58 address (mentioning 2026 Hackathon Track 1 subnet deployment).
     - Alternatively, check community faucets (e.g., Miners Union testnet faucet if active).
   - **Step C (verify balance & register subnet on Testnet):**
     ```bash
     .venv/bin/btcli --network test wallet balance --wallet owner
     .venv/bin/btcli --network test subnet create --wallet owner
     ```
3. **Phase 1 architecture decision:** Because `RaoFoundation/bittensor-subnet-template` is archived (v10) and `bittensor==11.3.11` removes `Axon`/`Dendrite`/`Synapse`, confirm building our chosen subnet concept directly on **Bittensor 11 (`FastAPI` + `httpx` + `bittensor.http_auth` + `bt.Subtensor`)** with a clean `pyproject.toml`.
