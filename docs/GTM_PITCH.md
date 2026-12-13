# RTLForge — Go-to-Market, Tokenomics & Track 1 Pitch

**Subnet:** RTLForge — Decentralized Hardware RTL & Embedded Kernel Optimization  
**Hackathon:** 2026 Bittensor Global Hackathon (Track 1: Build a Subnet · `WIL-152`)

---

## 1. Market Relevance & Commercial Potential (Rubric: 15%)

### The $16B+ EDA & Custom Silicon Bottleneck
The explosion of Edge-AI NPUs, autonomous robotics actuators, RISC-V SoCs, and FPGA trading/networking accelerators has created an acute **RTL optimization bottleneck**:
- **Legacy EDA oligopoly cost:** Commercial synthesis suites (Synopsys Design Compiler, Cadence Genus) cost **$250k–$1M+ per team per year** and optimize *within* a fixed microarchitecture rather than searching across algebraic/structural RTL rewrites.
- **High-leverage microarchitectural wins:** As demonstrated live by RTLForge's Yosys benchmarks, microarchitectural RTL transformation (CSD constant recoding, symmetric FIR pre-addition, parallel-prefix Sklansky/Kogge-Stone adders, Wallace CSA trees, and GF(2) Paar XOR factoring) delivers **18%–55% composite PPA reductions** *before* standard-cell physical synthesis even starts.
- **Target customer segments (Day 1 to Year 2):**
  1. **Fabless Edge-AI & Robotics Startups:** Need tight INT4/INT8 MAC tiles, sensor-fusion FIR pipelines, and deterministic fixed-point PID datapaths for power-constrained MCUs/FPGAs.
  2. **Open-Source Silicon & RISC-V Ecosystem (TinyTapeout, Efabless, CHIPS Alliance, OpenTitan):** Already standardized on Yosys + OpenLane/Sky130 open-source EDA flows — zero licensing friction to adopt RTLForge outputs immediately.
  3. **FPGA / HFT / Telecom Hardware Teams:** Need ultra-low-latency combinational CRC, FEC, and packet-processing kernels where shaving 5–7 logic levels directly unlocks higher clock frequencies.

### Commercial Revenue Model (External Demand -> Subnet Value)
- **RTLForge Optimization API (Pay-per-Kernel Bounties):** Hardware teams submit a Verilog spec + private verification testbench (or formal equivalence spec) via a validator gateway and pay **$2–$50 per kernel optimization job** (vs. days of a $200k/yr RTL engineer's time).
- **Enterprise Private-Spec Lanes:** Dedicated validator clusters run customer jobs inside confidential/isolated containers with zero RTL leakage and deliver verified, signed Verilog + Yosys/OpenLane PPA reports.
- **Verified IP Marketplace:** Best-in-class parameterized open kernels (RISC-V crypto, Edge-AI MACs, DSP filters) compiled into a licensed, formally verified RTL catalog.

---

## 2. Suitability for Bittensor (Rubric: 10%)

Why must RTLForge be a **Bittensor subnet** instead of a centralized SaaS tool?

1. **Extreme Verification-vs-Generation Asymmetry:** Finding an optimal RTL microarchitecture requires exploring an exponential discrete design space (combining LLM reasoning, evolutionary search, SAT/e-graph equality saturation, and multi-hour local EDA loops). Verifying a candidate takes **~100–350 ms** via deterministic `iverilog` + `yosys`. Bittensor excels precisely where verification is cheap, objective, and deterministic while search is open-ended.
2. **Heterogeneous Intelligence Competition:** No single algorithm wins every hardware kernel. On `fir_filter` and `pid_datapath`, algebraic folding + CSD + parallel-prefix adders dominate; on `crc_engine`, GF(2) evolutionary XOR CSE wins; on larger stateful pipelines, RL/LLM-guided e-graph rewriting dominates. Bittensor's open miner market lets independent teams continuously plug in new solvers (LLMs, e-graphs, RL, SAT-based synthesis) and immediately earn emissions proportional to provable silicon PPA gains.
3. **Zero Subjective Judging:** Unlike text or image generation where reward models can be gamed, a Verilog module either passes 100% of bit-exact simulation vectors and yields a lower Yosys standard-cell gate count / longest topological path, or it does not.

---

## 3. Scalability & Economic Sustainability / dTAO Tokenomics (Rubric: 10%)

### Dynamic TAO (dTAO) Alignment
Under Bittensor's dTAO mechanism, subnet emissions depend on sustained alpha-token demand and validator consensus quality:
- **Real External Buy Pressure:** Validator gateways routing paid enterprise RTL optimization bounties allocate a share of API revenue to market-buy & burn/stake the RTLForge subnet alpha token, tying token demand directly to real hardware engineering spend rather than pure speculation.
- **Anti-Sybil & Anti-Copycat Unit Economics:**
  - Bittensor registration burn creates a positive entry cost per UID.
  - RTLForge's **Weisfeiler-Lehman canonical netlist hash** guarantees that cloning another miner's RTL across $K$ Sybil UIDs yields `0.0` reward on all $K-1$ copies, making Sybil farming strictly negative EV.
  - The bounded Pareto curve $S = \operatorname{clip}((C_{\text{base}}/C)^{2.5}, 0.05, 25.0)$ channels the majority of alpha emissions to genuine frontier PPA innovators (e.g., `EvolutionarySolver` earning `44.7%` vs `BaselineSolver` `20.0%` and `Adversarial` `0.0%`).
- **Horizontal Verification Scalability:**
  - Each verification job is stateless, single-core, and completes in `<350 ms` on commodity CPU hardware (no expensive validator GPUs required!).
  - A single 16-core validator host can verify **>40 miner submissions/second** (>14,000 submissions per 360-block tempo) inside ephemeral gVisor/Docker containers.

---

## 4. Go-to-Market & Mainnet Transition Plan (Rubric: 10%)

| Phase | Timeline | Milestones & Deliverables |
| :--- | :--- | :--- |
| **Phase 1: Hackathon MVP (Done)** | Dec 2026 | Bittensor 11 (`btauth/1`) native miner/validator, 4 procedural hardware families, real `iverilog` + `yosys` + WL anti-plagiarism verifier, `EvolutionarySolver` (-18% to -55% PPA), live Explorer Dashboard, Localnet & Testnet harness. |
| **Phase 2: Live Testnet & Formal Equivalence** | Jan 2027 | Register live Testnet `NetUID`, onboard community miners (LLM + e-graph + Yosys DSE), upgrade Stage 1 from simulation-only to **Yosys SAT-based Formal Equivalence Checking (`equiv_make; equiv_induct`)** for 100% mathematical proof of correctness across all $2^N$ inputs! |
| **Phase 3: Open-Silicon Foundry Pilots** | Q1–Q2 2027 | Add sequential/pipelined RTL challenges (AXI-Stream, RISC-V ALU/crypto, quantized attention tiles) and optional **OpenLane / Sky130 PDK** post-placement timing/power scoring; run pilot bounties with TinyTapeout & RISC-V developer teams. |
| **Phase 4: Mainnet Launch & Commercial API** | Q3 2027 | Mainnet subnet registration, gVisor/Firecracker sandboxed validator operators, self-serve RTLForge Optimization API with dTAO revenue-to-alpha sink, and enterprise private-spec lanes. |
