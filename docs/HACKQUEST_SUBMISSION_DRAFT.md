# RTLForge — HackQuest Submission Draft (2026 Bittensor Global Hackathon)

> **Draft Status:** Prepared for owner review prior to manual submission. **NOT submitted** to HackQuest; **NO mainnet deployment**; **ZERO private keys or mnemonics** included anywhere.

---

## 1. Basic Submission Metadata

- **Project Name:** RTLForge — Hardware RTL & Embedded Kernel Optimization Subnet
- **Track:** Track 1: Build a Subnet (2026 Bittensor Global Hackathon)
- **One-Line Tagline:** Decentralized hardware Verilog RTL Power-Performance-Area (PPA) optimization on Bittensor 11 with sub-second deterministic Icarus Verilog + Yosys verification and Weisfeiler-Lehman anti-plagiarism.
- **Public GitHub Repository:** `https://github.com/williamwxz/rtlforge-subnet`
- **License:** MIT (`LICENSE`)
- **Live Bittensor Testnet NetUID:** **`723`** (`RTLForge`, `state: started`, `pool emission: on`, `wss://test.finney.opentensor.ai:443`)
- **Demo Video Artifact (local, playable 1080p H.264/AAC MP4):** `artifacts/rtlforge_demo_3min.mp4` (storyboard in `docs/DEMO_SCRIPT.md`, reproducible via `scripts/build_demo_video.py`)
- **Interactive Explorer Dashboard:** Launch locally in 1 command via `.venv/bin/rtlforge-dashboard --port 8080`

---

## 2. Problem & Solution

### Problem
Edge-AI NPUs, robotics motor controllers, FPGA networking pipelines, and RISC-V SoCs rely on tightly optimized Verilog RTL datapaths. Discovering minimal-gate, shallow-depth, bit-exact microarchitectures (CSD constant recoding, symmetric FIR pre-addition, parallel-prefix Sklansky/Kogge-Stone adders, Carry-Save Wallace trees, GF(2) Paar XOR factoring) takes senior hardware engineers weeks, while legacy commercial EDA suites cost $250k–$1M+/year per team.

### Solution
**RTLForge** converts hardware RTL PPA optimization into a **native Bittensor 11.3.11 subnet**. Each epoch, validators procedurally generate unmemorizable hardware specs across 4 real-world kernel families (`fir_filter`, `mac_tile`, `crc_engine`, `pid_datapath`) and evaluate miner RTL deterministically in **<350 ms** using real open-source EDA binaries:
1. **Stage 0 (Static Security Filter):** Allowlists only `$signed`/`$unsigned`; blocks `$system`, `$fopen`, `$readmem*`, `synopsys translate_off`, `#` timing delays, and `tb_hidden` redefinition before spawning any subprocess.
2. **Stage 1 (Icarus Verilog + `vvp`):** Compiles and simulates miner RTL against a private 80+ vector corner-case + fuzzed golden testbench (`tb_hidden.v`). Any mismatch -> `0.0`.
3. **Stage 2 (Yosys + ABC + LTP):** Canonicalizes Verilog layout (`rename -hide` + relative `dut.v`), synthesizes to standard logic cells (`AND,OR,XOR,NAND,NOR,XNOR,MUX`), rejects inferred latches, and measures exact `gate_count` ($G$), longest topological path `logic_depth` ($D$), and composite PPA cost $C_{\text{PPA}} = G \cdot (1 + 0.15 \cdot D)$.
4. **Stage 3 (4-Round Weisfeiler-Lehman Netlist Fingerprint):** Computes a whitespace-, comment-, path-, line-, and identifier-invariant SHA-256 structural graph hash over the synthesized gate netlist; within an epoch, earliest timestamp wins while renamed clones score `0.0`.

---

## 3. Bittensor 11 Native Engineering (`btauth/1`)

Because Bittensor 11 removed the archived v10 `Axon`/`Dendrite`/`Synapse` stack, RTLForge is built cleanly on **`bittensor 11.3.11`**:
- **Miners (`FastAPI`):** Expose `/health` and `/solve`, enforcing genuine `bittensor.http_auth.verify` (`btauth/1` SR25519 signatures over method, path, raw body SHA-256, receiver binding, timestamp freshness, and `InMemoryNonceStore` replay protection) plus validator hotkey allowlists.
- **Validators (`httpx` + `bittensor.Subtensor` / `bt.metagraph.fetch`):** Sign `/solve` requests via `bittensor.http_auth.sign`, execute deterministic EDA verification, compute bounded baseline-relative Pareto rewards $S_i = \operatorname{clip}((C_{\text{base}} / C_i)^{2.5}, 0.05, 25.0)$ with EMA smoothing ($\alpha = 0.35$), and submit `bt.SetWeights` (with `bt.CommitWeights` fallback when commit-reveal is active).

---

## 4. Strictly Separated Verification Evidence

### A. Verified Live Bittensor Testnet (`wss://test.finney.opentensor.ai:443`, `NetUID 723`)
- **Finalized On-Chain Lifecycle:**
  - `RegisterSubnet`: `NetUID 723` at block `8662190` (`extrinsic 8662190-0007`, `block_hash 0xf93cd9cb94fe7aa80b2edc0bdc72dbb704b58b412551359082062d33469189fc`, `1.000 tTAO`).
  - `SetSubnetIdentity`: `RTLForge` + `https://github.com/williamwxz/rtlforge-subnet` (`8662193-0007`).
  - `StartCall`: Emissions activated (`8662199-0006`, `state: started`, `pool emission: on`).
  - Registered neurons (3/256):
    - `UID 0` (`rtlforge_owner`, `5DFNdnNtPnwRd8yq7J4Jh6bDFEyxcypBKEmUqd4BJqEXvin9`, `7,326.76 Τ` stake)
    - `UID 1` (`rtlforge_validator`, `5Dkyvefr9uwxDxdBrpPHaaJ1379HkQJzveDc674UqCWCSTz1`, `BurnedRegister 8662246-0008`, `AddStake 0.35 tTAO 8662256-0010` -> `493.60 Τ` stake, `ServeAxon 8662292-0006`)
    - `UID 2` (`rtlforge_miner`, `5EeFFifM37RC1DgJYRupr2yZcmAMqYJs7DnihutNB6xvZS34`, `BurnedRegister 8662250-0009`, `ServeAxon 8662259-0007`)
- **Live Epoch Attribution & On-Chain vs. Local Boundary:**
  - **Weight submitter:** `UID 0` (`rtlforge_owner` hotkey `5DFNdnNt...`) signed and submitted finalized `SetWeights` at **`8662296-0006`** (`block_hash 0x64bd6e39d5de4c332bedcc8d509a240d7aeb701d1baf75ecdefead5c50c974cb`). Staked validator `UID 1` was still inside the 100-block `WeightsSetRateLimit` after registration at block `8662246` (`SubtensorModule.Weights[723, 1] = []`), so `UID 0` (registered at block `8662190`) executed validation and scored `UID 1` and `UID 2`.
  - **On-chain vs. local:** Metagraph discovery (`bt.metagraph.fetch(client, 723)`), registrations, staking, `ServeAxon`, and `SetWeights` ran across live Testnet. Because the workstation is behind NAT, local FastAPI `btauth/1` miners ran on `127.0.0.1:{51388, 51043}` (using `axon_host_override="127.0.0.1"` with real Testnet SR25519 hotkeys), and off-chain EDA verification (`iverilog` + `yosys`) ran locally as in production.
  - **Exact Score-to-Weight Translation (`pid_datapath_e0_043b024300`):**
    - `UID 1` (`BaselineSolver`): `1259g / 65d / PPA 13534.25` -> $S_1 = 1.000000$ -> $w_1 = 0.197206$ -> `u16 16099`
    - `UID 2` (`EvolutionarySolver`): `996g / 45d / PPA 7719.00` (**-43.0% / 1.75x**) -> $S_2 = (13534.25 / 7719.00)^{2.5} = 4.070829$ -> $w_2 = 0.802794$ -> `u16 65535`
    - **Direct chain storage readback:** `SubtensorModule.Weights[723, 0] = [(1, 16099), (2, 65535)]`.
  - **Judge Verification:** `btcli --network test subnet show 723` and `btcli --network test subnet metagraph 723` (full details in `docs/TESTNET_PROOF.md`).

### B. Verified Docker Subtensor Localnet (`netuid=2`)
- Full 5-neuron local chain E2E (`./scripts/localnet_e2e.sh`, `ghcr.io/raofoundation/subtensor-localnet:latest` `linux/arm64`) finalized `SetWeights` (`231-0002`), verified `SubtensorModule.Weights[2, 1] = [(2, 65535), (3, 61658), (4, 27202)]`, and confirmed live Yuma Consensus alpha emissions at block `237`: `UID 2 Evolutionary (1.740β) > UID 3 Optimized (1.637β) > UID 4 Baseline (0.722β)` (`docs/LOCALNET_PROOF.md`).

### C. Local Automated Suite, Ubuntu CI & 8-Epoch 4-Miner Benchmark
- **Tests & CI:** `24/24 pytest` passing and `0 ruff errors` locally on macOS `arm64` and on GitHub Actions `ubuntu-26.04` with real apt `yosys` + `iverilog`.
- **Local 8-Epoch Benchmark (`artifacts/demo_telemetry.json`, 4 miners across all 4 families):**
  - `EvolutionarySolver` achieved **-17.8% to -55.1% (1.22x–2.23x)** composite PPA reduction vs `BaselineSolver`, converging EMA weights to `UID 0 Evolutionary = 0.4471`, `UID 1 Optimized = 0.3533`, `UID 2 Baseline = 0.1996`, and `UID 3 Adversarial = 0.0000` (8/8 plagiarism, `$system`, and zero-output attacks blocked).

---

## 5. Commercial Viability, dTAO Sustainability & Mainnet Roadmap (Summary of `docs/GTM_PITCH.md`)

- **Target Market:** Fabless Edge-AI/robotics silicon startups, open-source RISC-V/TinyTapeout/CHIPS Alliance teams already using Yosys/OpenLane, and FPGA/networking teams optimizing low-latency datapaths.
- **Commercial Demand -> dTAO Alpha Sink:** Paid pay-per-kernel RTL optimization API ($2–$50/kernel bounty) and enterprise private-spec lanes route API revenue to subnet alpha demand, aligning emissions with real hardware engineering value.
- **Post-Hackathon Roadmap:** (1) Yosys SAT-based formal equivalence (`equiv_induct`) for exhaustive $2^N$ proof of correctness; (2) sequential/pipelined AXI-Stream & RISC-V kernels + OpenLane/Sky130 post-PnR scoring; (3) gVisor/Firecracker sandboxed validators and Mainnet launch.

---

## 6. Pre-Submission Checklist (For Owner Review)

- [x] Public MIT-licensed GitHub repo (`https://github.com/williamwxz/rtlforge-subnet`) with green Ubuntu CI
- [x] Live Bittensor Testnet `NetUID 723` registered, activated, identified, with finalized `SetWeights` (`docs/TESTNET_PROOF.md`)
- [x] Localnet on-chain Yuma emissions proof (`docs/LOCALNET_PROOF.md`)
- [x] Playable 3-minute 1080p demo video verified (`artifacts/rtlforge_demo_3min.mp4`)
- [x] Zero secrets, private keys, mnemonics, or wallet files in repo or docs
- [ ] Owner reviews draft & video, uploads video (YouTube/Loom/HackQuest), and performs manual HackQuest submission
