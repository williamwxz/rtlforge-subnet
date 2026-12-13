# RTLForge Mechanism Specification

**Subnet:** RTLForge — Hardware RTL & Embedded Kernel Optimization Subnet  
**Track:** 2026 Bittensor Global Hackathon — Track 1: Build a Subnet (Linear `WIL-152`)  
**SDK:** Bittensor `11.3.11` native (`FastAPI` + `httpx` + `bittensor.http_auth` `btauth/1` + `bittensor.Subtensor`)

---

## 1. Core Commodity & Asymmetric Verification Thesis

Silicon and embedded hardware engineers spend weeks hand-optimizing Verilog RTL datapaths (FIR filters, Edge-AI INT4/INT8 MAC tiles, parallel CRC engines, fixed-point motor-control PID loops) for **Power, Performance, and Area (PPA)**. Discovering minimal-gate, shallow-depth, bit-exact RTL is a hard combinatorial search and algebraic-rewriting problem (CSD recoding, Wallace/CSA compressor trees, GF(2) common subexpression factoring, critical-path algebraic folding).

Verification, however, is **fast, deterministic, and objective**:
- **Functional equivalence / simulation (`iverilog` + `vvp`):** ~15–35 ms against a validator's private randomized golden testbench (`tb_hidden.v`).
- **Standard-cell synthesis & static timing (`yosys` + `abc` + `ltp`):** ~75–280 ms to extract exact standard-cell `gate_count`, `logic_depth`, and a canonical structural netlist fingerprint.

This ~100x+ asymmetry between *hard synthesis search* (miners) and *sub-second deterministic EDA verification* (validators) is the textbook condition for a non-gameable Bittensor incentive mechanism.

---

## 2. Procedural Challenge Generation (Zero-Memorization Guarantee)

Every epoch $t$ derives a deterministic PRNG from the on-chain block hash / epoch nonce $H_t$:

$$\text{seed}_t = \text{SHA-256}(\texttt{"rtlforge:v1:"} \,\|\, t \,\|\, \text{family} \,\|\, H_t)$$

Four hardware kernel families are generated procedurally:
1. **`fir_filter`**: Linear-phase / parameterized signed FIR filter (`taps` $\in [4, 8]$, `data_width` $\in \{8, 10, 12, 16\}$, randomized integer coefficients + occasional zero taps).
2. **`mac_tile`**: Edge-AI INT4/INT8 vectorized dot-product / MAC tile (`lanes` $\in [4, 8]$, `input_width` $\in \{4, 8\}$, randomized accumulator width, ReLU & upper saturation clamp).
3. **`crc_engine`**: Parameterized combinational MSB-first CRC engine (`crc_width`, `data_width` $\in \{8, 16\}$, randomized generator polynomial, `init_xor`, and `final_xor`).
4. **`pid_datapath`**: Fixed-point Q-format robotics motor-control PID datapath (`data_width` $\in \{12, 16\}$, `frac_bits` $\in [4, 7]$, randomized gains $K_p, K_i, K_d$, and saturation bounds $[\text{out\_min}, \text{out\_max}]$).

For every challenge, the validator sends only `PublicChallengeSpec` (module header, parameters, prose spec) to miners and keeps `tb_hidden.v` (80+ corner-case and fuzzed golden test vectors) strictly private.

---

## 3. Three-Stage Deterministic Sandboxed Verifier

1. **Stage 0 — Static Security Pre-Filter (`rtlforge/verifier/security.py`):**  
   Runs *before* any EDA binary is invoked. Enforces a 256 KiB cap, allowlists only `$signed` and `$unsigned` (blocking `$system`, `$fopen`, `$readmem*`, `$finish`, etc.), rejects simulation-vs-synthesis divergence pragmas (`synopsys translate_off`, `blackbox`, `` `include ``), rejects non-synthesizable timing delays (`#`) and keywords (`initial`, `force`, `DPI`), and requires the exact target top module.
2. **Stage 1 — Functional Gate (`iverilog -g2012` + `vvp`):**  
   Compiles and simulates miner RTL against private `tb_hidden.v` inside an isolated temporary directory with a sanitized environment and strict timeouts. Any compile error, timeout, or single vector bit-mismatch produces `passed=False`, `score=0.0`.
3. **Stage 2 — Standard-Cell PPA Synthesis (`yosys` + `abc`):**  
   Synthesizes passing RTL using the fixed deterministic script:
   ```yosys
   read_verilog dut.v
   synth -top <module_name>
   abc -g AND,OR,XOR,NAND,NOR,XNOR,MUX
   opt_clean
   stat -json
   ltp
   write_json netlist.json
   ```
   Rejects inferred latches (`$_DLATCH*`). Extracts exact `gate_count` ($G$) and longest topological path `logic_depth` ($D$), computing composite PPA cost:
   $$C_{\text{PPA}}(G, D) = G \cdot \bigl(1 + 0.15 \cdot D\bigr)$$
4. **Stage 3 — Canonical Structural Netlist Fingerprint (`rtlforge/verifier/fingerprint.py`):**  
   Constructs the bipartite `(net <-> cell)` graph from Yosys `netlist.json`, anchored exclusively on public port bit positions and standard-cell types (ignoring all internal wire/reg/cell names and collapsing commutative gate inputs `A,B` on `AND/OR/XOR/NAND/NOR/XNOR`), and runs $K=4$ rounds of **Weisfeiler-Lehman (WL) graph color refinement** before SHA-256 hashing.

---

## 4. Mathematical Incentive Formula & Weight Normalization

Let $C_{\text{base}} > 0$ be the PPA cost of the validator's deterministic reference baseline RTL for epoch $t$, and let each miner $i \in \{1, \dots, N\}$ submit RTL at timestamp $\tau_i$.

1. **Functional Gate:**  
   If submission $i$ fails Stage 0, 1, or 2: $S_i^{(t)} = 0$.

2. **Earliest-Timestamp Duplicate / Plagiarism Penalty:**  
   Order all passing submissions ascending by $(\tau_i, \text{uid}_i)$. Maintain the set $\mathcal{H}_t$ of seen canonical structural hashes $h_i$:
   $$\text{dup}_i = \mathbb{I}\!\left[h_i \in \mathcal{H}_t\right]$$
   If $\text{dup}_i = 1$, mark submission $i$ as a duplicate and set $S_i^{(t)} = 0$; otherwise insert $h_i$ into $\mathcal{H}_t$.

3. **Bounded Baseline-Relative Pareto PPA Reward Curve:**  
   For every passing, non-duplicate submission $i$ with PPA cost $C_i > 0$:
   $$r_i = \frac{C_{\text{base}}}{\max(C_i, 10^{-6})}, \qquad S_i^{(t)} = \operatorname{clip}\!\left(r_i^{\gamma},\; S_{\min},\; S_{\max}\right)$$
   with default parameters $\gamma = 2.5$, $S_{\min} = 0.05$, $S_{\max} = 25.0$.
   - Matching baseline ($r_i = 1.0$) yields $S_i = 1.0$.
   - A $1.5\times$ PPA reduction yields $S_i \approx 2.76$; a $2.0\times$ PPA reduction yields $S_i \approx 5.66$.
   - Upper bound $S_{\max} = 25.0$ prevents a single anomalous epoch from dominating multi-epoch EMA weights.

4. **Epoch Normalization & Multi-Epoch EMA Smoothing:**
   $$w_i^{(t)} = \begin{cases} \dfrac{S_i^{(t)}}{\sum_{j=1}^N S_j^{(t)}} & \text{if } \sum_j S_j^{(t)} > 0 \\ 0 & \text{otherwise} \end{cases}$$
   $$W_i^{(t)} = (1 - \alpha)\,W_i^{(t-1)} + \alpha\,w_i^{(t)}, \qquad \hat{W}_i^{(t)} = \frac{W_i^{(t)}}{\sum_j W_j^{(t)}}$$
   with default smoothing factor $\alpha = 0.35$. The final normalized vector $(\text{uids}, \hat{W}^{(t)})$ is submitted on-chain via Bittensor 11's `bt.Subtensor.execute(bt.SetWeights(netuid=..., uids=..., weights=...), wallet=...)`.

---

## 5. Anti-Gaming Proofs & Threat Model

| Attack Vector | Mitigation in RTLForge | Proof / Verification |
| :--- | :--- | :--- |
| **Test-vector memorization / lookup tables** | Epoch-seeded procedural parameters (`coeffs`, `poly`, `Kp/Ki/Kd`, `lanes`) + private `tb_hidden.v` (80+ corner + fuzzed vectors). | Hardcoded-zero / constant circuits fail Stage 1 (`simulation`) -> `0.0`. |
| **RCE / Host Escape (`$system`, `$fopen`)** | Allowlist-first static pre-filter (only `$signed`/`$unsigned`) + isolated temp dir + sanitized env + subprocess timeouts (production: container/gVisor). | `$system` / `$fopen` / `$readmemh` blocked at Stage 0 (`security`) -> `0.0`. |
| **Sim-vs-Synth Split (`translate_off`)** | Pre-filter scans raw text (including comments) for `translate_off`, `synopsys`, `blackbox`, `` `include ``, and `#` delays. | Blocked at Stage 0 (`security`) -> `0.0`. |
| **Copy-cat / Identifier-Renamed Plagiarism** | Stage 3 Weisfeiler-Lehman canonical netlist hash over Yosys `netlist.json` ignores internal wire/reg names, comments, whitespace, and commutative operand order; earliest timestamp wins. | Cosmetically renamed copy produces identical `structural_hash`, flagged `is_duplicate=True` -> `0.0`. |
| **HTTP Spoofing / Replay / Tampering** | Bittensor 11 native `bittensor.http_auth` (`btauth/1`): SR25519 signature over `(scheme, method, path, SHA-256(body), nonce_ns, sender, receiver)` + `InMemoryNonceStore` + receiver binding + validator allowlist. | Unsigned, tampered, wrong-receiver, and replayed requests return `401`; unauthorized hotkeys return `403`. |
| **Sybil Miner Cloning** | Cloning an existing miner's RTL across $K$ UIDs produces identical canonical structural hashes -> at most 1 UID earns reward while $K-1$ clones score `0.0`, making Sybil cloning strictly negative EV after subnet registration burn. | Verified in duplicate suppression test & multi-epoch demo. |

---

## 6. Bittensor 11 Native Protocol (`btauth/1`)

Because Bittensor 11 removed legacy `Axon`/`Dendrite`/`Synapse`, RTLForge implements a clean HTTP/JSON protocol:
- **Miner (`FastAPI`, `rtlforge/miner/server.py`):**
  - `GET /health` -> service status, SS58 hotkey, solver identity, `auth_protocol: "btauth/1"`.
  - `POST /solve` -> verifies raw request bytes with `bittensor.http_auth.verify(...)` before JSON parsing; returns `SolveResponse`.
- **Validator (`httpx` + `bittensor.Subtensor`, `rtlforge/validator/validator.py`):**
  - Signs every `/solve` request with `bittensor.http_auth.sign(signer, method="POST", path="/solve", body=raw_bytes, receiver_ss58=miner_hotkey)`.
  - `--mode local`: spawns live localhost FastAPI miners with ephemeral SR25519 keypairs, runs multi-epoch verification, writes `artifacts/demo_telemetry.json`.
  - `--mode subtensor`: fetches live metagraph via `bt.metagraph.fetch(client, netuid)`, queries registered miner endpoints over `btauth/1`, and submits `bt.SetWeights` via `sub.execute(...)`.

---

## 7. Track 1 Hackathon Rubric Alignment

1. **Novelty & Bittensor Fit:** Hardware RTL PPA optimization is a high-value, objective, asymmetrically verifiable commodity directly aligned with decentralized competitive search.
2. **Incentive Mechanism Design:** Mathematically bounded baseline-relative Pareto PPA curve ($S = \text{clip}((C_{\text{base}}/C)^{\gamma})$) with earliest-timestamp structural-hash deduplication and EMA smoothing.
3. **Anti-Gaming & Security:** Verified end-to-end defenses against `$system` injection, synthesis-vs-sim pragmas, wrong logic, identifier-renamed plagiarism, HTTP tampering, replay, and Sybil cloning.
4. **Real Working Verification:** Executes real `iverilog`/`vvp` functional simulation and real `yosys` + `abc` standard-cell synthesis in `<350 ms` per submission — zero mocked verifiers.
5. **Bittensor 11 Native Engineering:** Built cleanly on `bittensor 11.3.11` (`btauth/1` signed HTTP, `FastAPI`, `httpx`, `bt.Client`/`bt.metagraph.fetch`, `bt.Subtensor.execute(bt.SetWeights)`), avoiding archived v10 `Axon`/`Dendrite` debt.
6. **Reproducibility & Observability:** One-command `pytest` verification suite and `scripts/run_demo_epoch.py` producing Rich tables and machine-readable JSON telemetry (`artifacts/demo_telemetry.json`).
