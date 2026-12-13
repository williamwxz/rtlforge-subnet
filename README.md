# 2026 Bittensor Global Hackathon (Track 1: Build a Subnet)

- **Linear ticket:** WIL-152
- **Deadline:** 2027-01-12

## Phase 0 Bootstrap

See [docs/PHASE0_READINESS.md](./docs/PHASE0_READINESS.md) for the complete Day-1 environment audit, Bittensor 11 SDK/template findings, live Testnet verification (`btcli 11.3.11`), Localnet container readiness, EDA tool feasibility (RTLForge), and Testnet TAO faucet steps.

### Local Environment Setup

```bash
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python bittensor -r requirements.txt
.venv/bin/btcli --version
```

> **Note:** `RaoFoundation/bittensor-subnet-template` (scaffolded here for reference; upstream README at [docs/UPSTREAM_TEMPLATE_README.md](./docs/UPSTREAM_TEMPLATE_README.md)) has been archived and targets legacy Bittensor v10 (`Axon`/`Dendrite`/`Synapse`). Bittensor `11.3.11` removes that stack in favor of standard HTTP (`FastAPI` + `httpx`) secured by `bittensor.http_auth` (`btauth/1`).
