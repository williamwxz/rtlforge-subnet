# RTLForge — Hardware RTL & Embedded Kernel Optimization Subnet

[![RTLForge CI](https://github.com/williamwxz/rtlforge-subnet/actions/workflows/ci.yml/badge.svg)](https://github.com/williamwxz/rtlforge-subnet/actions/workflows/ci.yml)
[![Bittensor Testnet](https://img.shields.io/badge/Bittensor%20Testnet-NetUID%20723%20(Live)-10b981.svg)](docs/TESTNET_PROOF.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-emerald.svg)](LICENSE)

**Repository:** [https://github.com/williamwxz/rtlforge-subnet](https://github.com/williamwxz/rtlforge-subnet)  
**Live Bittensor Testnet Subnet:** **`NetUID 723` (`RTLForge`)** — `state: started`, verified on-chain `SetWeights` (`8662296-0006`, `SubtensorModule.Weights[723, 0] = [(1, 16099), (2, 65535)]`) · [Full Testnet Proof](docs/TESTNET_PROOF.md)  
**2026 Bittensor Global Hackathon · Track 1: Build a Subnet**  
`Bittensor 11.3.11 Native` · `btauth/1 Signed HTTP` · `Real Icarus Verilog + Yosys PPA Verification` · `Linear: WIL-152`

> **The Problem:** Designing minimal-area, shallow-depth, bit-exact Verilog RTL for DSP, Edge-AI NPUs, networking CRCs, and robotics motor controllers takes senior silicon engineers weeks of manual microarchitecture search — while centralized EDA suites cost $500k+/seat/year.  
> **The RTLForge Solution:** Turn hardware RTL Power-Performance-Area (PPA) optimization into a **permissionless, objectively verified Bittensor 11 subnet**. Miners compete with evolutionary synthesis, parallel-prefix adders, Wallace trees, and LLM-guided RTL search; validators verify functional equivalence and standard-cell PPA deterministically in **<350 ms** using real `iverilog`/`vvp` and `yosys`/`abc`.

---

## Architecture

```mermaid
flowchart LR
    Chain["Bittensor 11 Subtensor\n(Metagraph · Block Hash · SetWeights)"] --> Val["RTLForge Validator\n(httpx + btauth/1 Signer)"]
    Val -->|"1. Epoch-seeded ChallengeSpec\n(SR25519 btauth/1 POST /solve)"| M0["UID 0: EvolutionarySolver\n(Local Yosys DSE + Prefix Adders)"]
    Val -->|"POST /solve (btauth/1)"| M1["UID 1: OptimizedSolver\n(CSD + CSA + Paar XOR CSE)"]
    Val -->|"POST /solve (btauth/1)"| M2["UID 2: BaselineSolver\n(Behavioral Verilog)"]
    Val -->|"POST /solve (btauth/1)"| M3["UID 3: AdversarialSolver\n(Clones · $system · Zeroes)"]

    M0 & M1 & M2 & M3 -->|"2. Synthesizable Verilog RTL"| Sec["Stage 0: Static Security Filter\n(Allowlist: $signed/$unsigned only)"]
    Sec --> Sim["Stage 1: Icarus Verilog + vvp\n(Private 80+ Vector Golden TB)"]
    Sim --> Synth["Stage 2: Yosys + ABC + LTP\n(Exact Gate Count & Logic Depth)"]
    Synth --> WL["Stage 3: 4-Round WL Netlist Hash\n(Identifier-Invariant Clone Check)"]
    WL --> Score["Pareto PPA Curve + EMA Weights\n(Duplicates & Attacks -> 0.0)"]
    Score -->|"3. bt.SetWeights(uids, weights)"| Chain
    Score --> Dash["Live Explorer Dashboard\n(rtlforge-dashboard :8080)"]
```

---

## Live Bittensor Testnet Proof (`NetUID 723`) vs. Local Benchmark

RTLForge is verified at **three independent levels** (strictly separated):
1. **Live Bittensor Testnet (`wss://test.finney.opentensor.ai:443`, `NetUID 723`):** Registered at block `8662190` (`8662190-0007`), identity set (`RTLForge`), emissions started (`8662199-0006`), 3 neurons registered (`UID 0` owner, `UID 1` validator/peer, `UID 2` evolutionary miner), live `pid_datapath` epoch scored **-43.0% PPA (`13534.25 -> 7719.00`)**, and `SetWeights` finalized (`8662296-0006`, `SubtensorModule.Weights[723, 0] = [(1, 16099), (2, 65535)]`). Verify live: `btcli --network test subnet show 723`. See [docs/TESTNET_PROOF.md](docs/TESTNET_PROOF.md).
2. **Docker Subtensor Localnet (`netuid=2`):** Full 5-neuron local chain E2E with real Yuma Consensus alpha emissions (`UID 2 Evolutionary 1.740β > UID 3 Optimized 1.637β > UID 4 Baseline 0.722β`). See [docs/LOCALNET_PROOF.md](docs/LOCALNET_PROOF.md).
3. **Local 8-Epoch 4-Miner Benchmark (`artifacts/demo_telemetry.json`):** Measured live on Apple Silicon (`arm64`) with **Yosys `0.71+post`** + **Icarus Verilog `13.0`** across 8 epochs (2 full cycles of all 4 hardware families) over real `btauth/1` FastAPI miners (`PPA = gate_count × (1 + 0.15 × logic_depth)`):

| Epoch | Hardware Family | Baseline (`G / D / PPA`) | Optimized (`G / D / PPA`) | Evolutionary (`G / D / PPA`) | Best PPA Gain | Adversary (UID 3) |
| :---: | :--- | :---: | :---: | :---: | :---: | :--- |
| 0 | `fir_filter` (DSP FIR) | `1781 / 50 / 15138.5` | `1078 / 51 / 9324.7` | **`1088 / 47 / 8758.4`** | **-42.1% (1.73x)** | `WL CLONE -> 0.0` |
| 1 | `mac_tile` (Edge-AI MAC) | `1198 / 45 / 9284.5` | `948 / 44 / 7204.8` | **`975 / 40 / 6825.0`** | **-26.5% (1.36x)** | `$system BLOCK -> 0.0` |
| 2 | `crc_engine` (Parallel CRC) | `52 / 12 / 145.6` | `51 / 5 / 89.2` | **`50 / 5 / 87.5`** | **-39.9% (1.66x)** | `SIM FAIL -> 0.0` |
| 3 | `pid_datapath` (Robotics PID) | `1591 / 66 / 17341.9` | `1316 / 58 / 12765.2` | **`1372 / 47 / 11044.6`** | **-36.3% (1.57x)** | `WL CLONE -> 0.0` |
| 4 | `fir_filter` (DSP FIR) | `4384 / 68 / 49100.8` | `2179 / 67 / 24078.0` | **`2240 / 59 / 22064.0`** | **-55.1% (2.23x)** | `$system BLOCK -> 0.0` |
| 5 | `mac_tile` (Edge-AI MAC) | `3519 / 57 / 33606.4` | `3195 / 54 / 29074.5` | **`3195 / 51 / 27636.8`** | **-17.8% (1.22x)** | `SIM FAIL -> 0.0` |
| 6 | `crc_engine` (Parallel CRC) | `78 / 10 / 195.0` | `90 / 5 / 157.5` | **`83 / 5 / 145.2`** | **-25.5% (1.34x)** | `WL CLONE -> 0.0` |
| 7 | `pid_datapath` (Robotics PID) | `941 / 53 / 8422.0` | `895 / 48 / 7339.0` | **`942 / 39 / 6452.7`** | **-23.4% (1.31x)** | `$system BLOCK -> 0.0` |

**Final Converged Bittensor EMA Weights (`SetWeights` payload):**
- **UID 0 (`evolutionary_yosys_search`):** **`0.4471`** (44.7%)
- **UID 1 (`optimized_rtl_synth`):** **`0.3533`** (35.3%)
- **UID 2 (`baseline_behavioral`):** **`0.1996`** (20.0%)
- **UID 3 (`adversarial_cycle`):** **`0.0000`** (0.0% — 8/8 attacks blocked)

---

## Anti-Gaming Proofs & Bittensor 11 Native (`btauth/1`)

- **Zero Archived v10 Debt:** Built natively on **`bittensor 11.3.11`** (`FastAPI` + `httpx` + `bittensor.http_auth` `btauth/1` + `bt.Client`/`bt.metagraph.fetch` + `bt.Subtensor.execute(bt.SetWeights)`), completely replacing the deprecated `Axon`/`Dendrite`/`Synapse` stack.
- **Cryptographic Request Integrity:** Every `/solve` request is SR25519-signed with `btauth/1` receiver binding and replay protection (`InMemoryNonceStore`). Unsigned, body-tampered (`BadSignature`), wrong-receiver (`WrongReceiver`), and replayed (`ReplayedRequest`) requests return `401`; unauthorized validator hotkeys return `403`.
- **Weisfeiler-Lehman Plagiarism Defense:** Renaming every internal wire/reg, injecting comments, or swapping commutative gate inputs yields the **exact same canonical Yosys netlist hash**; only the earliest valid submission keeps full reward while copycats score `0.0`.
- **Sandboxed EDA Security:** Allowlist-only static pre-filter blocks `$system`, `$fopen`, `$readmem*`, `synopsys translate_off`, `#` timing delays, and `tb_hidden` redefinition before any EDA process spawns.

---

## 3-Command Judge Quickstart

**Prerequisites:** `brew install yosys icarus-verilog` (or `apt-get install yosys iverilog`), Python `3.10–3.14` (`uv` recommended).

```bash
# Setup editable environment (once)
uv venv .venv --python 3.12 && uv pip install --python .venv/bin/python -e ".[dev]"

# 1. Run full automated verification suite (real iverilog + real yosys + real btauth/1 + dashboard API)
.venv/bin/pytest -v

# 2. Run 8-epoch 4-miner live benchmark & regenerate artifacts/demo_telemetry.json
.venv/bin/python scripts/run_demo_epoch.py --epochs 8

# 3. Launch Live Interactive RTLForge Explorer Dashboard (http://127.0.0.1:8080)
.venv/bin/rtlforge-dashboard --port 8080
```

---

## Documentation & Deployment Guides

| Document | Purpose |
| :--- | :--- |
| [docs/TESTNET_PROOF.md](docs/TESTNET_PROOF.md) | **Live Bittensor Testnet `NetUID 723` proof** (finalized extrinsics, `SetWeights`, metagraph & judge commands) |
| [docs/LOCALNET_PROOF.md](docs/LOCALNET_PROOF.md) | Verified Docker Subtensor Localnet on-chain proof (`RegisterSubnet`, `StartCall`, `SetWeights`, Yuma alpha emissions) |
| [docs/MECHANISM_SPEC.md](docs/MECHANISM_SPEC.md) | Mathematical PPA incentive formula, WL fingerprinting, anti-gaming proofs, Bittensor 11 protocol |
| [docs/GTM_PITCH.md](docs/GTM_PITCH.md) | Market sizing, dTAO tokenomics, commercial API model, and Mainnet GTM roadmap |
| [docs/TESTNET_DEPLOY.md](docs/TESTNET_DEPLOY.md) | Exact Bittensor `11.3.11` Localnet Docker & live Testnet `NetUID` deployment commands |
| [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) | 3-minute HackQuest walkthrough video storyboard |
| [docs/PHASE0_READINESS.md](docs/PHASE0_READINESS.md) | Day-1 Apple Silicon toolchain, PyPI Bittensor 11 findings, and live Testnet lock-cost audit |
