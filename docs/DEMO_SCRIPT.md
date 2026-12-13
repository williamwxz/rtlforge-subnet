# RTLForge — 3-Minute HackQuest Demo Video Storyboard

**Target Length:** 3:00 (180 seconds)  
**Setup Before Recording:**
- Terminal 1 ready in repo root (`phase0-bootstrap`) with `.venv` activated
- Browser open to `http://127.0.0.1:8080` after starting `.venv/bin/rtlforge-dashboard --port 8080`

---

## Scene 1 — Hook & The Problem (0:00 – 0:25)
- **Visual:** Show `README.md` architecture Mermaid diagram.
- **Narration:**  
  "Every Edge-AI chip, robotics controller, and FPGA accelerator runs on hand-tuned Verilog RTL. Shaving 30–50% off gate count and logic depth takes senior silicon engineers weeks — yet verifying whether a Verilog module is bit-exact and smaller takes under 300 milliseconds with open-source EDA tools. **RTLForge** turns hardware RTL PPA optimization into a native **Bittensor 11** subnet."

## Scene 2 — Bittensor 11 Native & Real Test Suite Proof (0:25 – 0:55)
- **Action (Terminal 1):**
  ```bash
  .venv/bin/pytest -v
  ```
- **Visual:** Highlight all tests passing (including `test_btauth_fastapi_miner_valid_and_rejected_requests`, `test_structural_hash_catches_renamed_plagiarism`, `test_security_prefilter_blocks_system_injection_and_backdoors`, and all 4 hardware families).
- **Narration:**  
  "Because Bittensor 11 removed the legacy Axon/Dendrite stack, RTLForge is built natively on `bittensor 11.3.11` using FastAPI miners, httpx validators, and real SR25519 `btauth/1` signed HTTP with receiver binding and replay protection. Every test runs real `iverilog` simulation and real `yosys` standard-cell synthesis — zero mocks."

## Scene 3 — Live 4-Miner Multi-Epoch Benchmark (0:55 – 1:35)
- **Action (Terminal 1):**
  ```bash
  .venv/bin/python scripts/run_demo_epoch.py --epochs 4
  ```
- **Visual:** Zoom into the Rich PPA table comparing `BaselineSolver`, `OptimizedSolver`, `EvolutionarySolver`, and `AdversarialSolver` across `fir_filter`, `mac_tile`, `crc_engine`, and `pid_datapath`.
- **Narration:**  
  "Here are 4 live `btauth/1` FastAPI miners competing across 4 procedurally generated, epoch-seeded hardware families. UID 0 runs an **Evolutionary Yosys Search** miner exploring parallel-prefix Sklansky/Kogge-Stone adders, CSD shift-add trees, and mutated GF(2) XOR factoring — cutting Yosys PPA by **25% to 55%** over baseline and earning the highest EMA weight. Meanwhile UID 3 — attempting identifier-renamed plagiarism, `$system` shell injection, and hardcoded zeros — is caught every single epoch and gets **0.0 weight**."

## Scene 4 — Interactive RTLForge Explorer Dashboard & Live Epoch Button (1:35 – 2:30)
- **Action (Browser at `http://127.0.0.1:8080`):**
  1. Show the **Bittensor On-Chain EMA Weight Convergence** SVG chart (`UID 0 > UID 1 > UID 2 > UID 3 = 0.0`).
  2. Click **"Run Live Epoch"** in the header and show a brand-new procedural challenge execute end-to-end live in ~1–2 seconds and append to the charts.
  3. Point to the **Anti-Gaming & Security Audit Feed** showing exact blocked Weisfeiler-Lehman netlist hash collisions and `$system` rejections.
  4. Click an `EvolutionarySolver` row to open the **Verilog RTL Diff & Yosys Cell Inspector**, showing real generated Sklansky prefix-adder Verilog side-by-side against behavioral baseline Verilog + exact `$_AND_` / `$_XOR_` / `$_NAND_` standard-cell counts.

## Scene 5 — Deployment Readiness & Vision (2:30 – 3:00)
- **Visual:** Briefly show `docs/TESTNET_DEPLOY.md` and `docs/GTM_PITCH.md`.
- **Narration:**  
  "RTLForge ships with a one-command Docker `subtensor-localnet` E2E harness and verified Bittensor `11.3.11` Testnet deployment scripts (`btcli --network test subnet create`, `hparams start`, `tx serve-axon`, and live `SetWeights`). Next up: SAT-based formal equivalence proofs in Yosys, OpenLane/Sky130 physical PnR scoring, and commercial RTL optimization bounties feeding dTAO demand. Thank you!"
