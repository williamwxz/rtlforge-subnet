# RTLForge — Hardware RTL & Embedded Kernel Optimization Subnet

**2026 Bittensor Global Hackathon — Track 1: Build a Subnet**  
- **Linear Ticket:** WIL-152  
- **Deadline:** 2027-01-12  
- **Bittensor SDK:** `11.3.11` native (`FastAPI` + `httpx` + `bittensor.http_auth` `btauth/1` + `bittensor.Subtensor`)

RTLForge incentivizes miners to synthesize **minimal-area, shallow-depth, bit-exact Verilog RTL** for real-world hardware and embedded kernels (`fir_filter`, `mac_tile`, `crc_engine`, `pid_datapath`). Validators procedurally generate unmemorizable epoch challenges and run a sub-second deterministic 3-stage EDA verification pipeline (`security pre-filter` -> `iverilog/vvp` hidden golden testbench -> `yosys + abc` standard-cell PPA & Weisfeiler-Lehman structural netlist fingerprinting).

## Documentation

- [Mechanism Specification & Track 1 Rubric Alignment](docs/MECHANISM_SPEC.md)
- [Phase 0 Environment & Testnet Readiness Report](docs/PHASE0_READINESS.md)

## Quickstart (macOS arm64 / Linux)

```bash
# 1. Install native EDA verification binaries
brew install yosys icarus-verilog

# 2. Create Python 3.12 virtualenv & install RTLForge editable
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python -e ".[dev]"

# 3. Run full test suite (real iverilog + real yosys + real btauth/1 HTTP)
.venv/bin/pytest -v

# 4. Run 8-epoch live local demo (3 FastAPI miners: Optimized, Baseline, Adversarial)
.venv/bin/python scripts/run_demo_epoch.py --epochs 8
```

## CLI Entrypoints

```bash
# Start a Bittensor 11 FastAPI miner authenticated with btauth/1
.venv/bin/rtlforge-miner --port 8091 --solver optimized

# Run validator in local demo mode or against live Bittensor subtensor
.venv/bin/rtlforge-validator --mode local --epochs 4
.venv/bin/rtlforge-validator --mode subtensor --network test --netuid <NETUID> --wallet-name validator --dry-run
```
