# RTLForge

[![RTLForge CI](https://github.com/williamwxz/rtlforge-subnet/actions/workflows/ci.yml/badge.svg)](https://github.com/williamwxz/rtlforge-subnet/actions/workflows/ci.yml)
[MIT license](LICENSE) · [Testnet 723 evidence](docs/TESTNET_PROOF.md) · [Written pitch](docs/GTM_PITCH.md) · [Try the interactive replay](https://williamwxz.github.io/rtlforge-subnet/) · [Judge evidence](docs/JUDGE_EVIDENCE.md) · [Private V4.1 viewing guide · 2:41.8](docs/DEMO_SCRIPT.md)

**Which circuit should a hardware team take into layout?** RTLForge lets miners propose Verilog designs for the same job. A validator checks the answers and ranks the resulting logic. An engineer can inspect the code and shortlist designs before paying for physical layout.

## Try the FIR replay in your browser

[Start the replay](https://williamwxz.github.io/rtlforge-subnet/) with all four miners. Inspect **Search**, then switch off **Copy** and replay. Optimizer and Copy each had 8.04% because their circuits shared a fingerprint. Optimizer now gets the same combined 16.08%. Search keeps 83.92%.

The browser uses [archived local designs and checks](demo/README.md). Changing the lineup selects recalculated weights without running new tests or sending a vote. Local 0 is Search and Local 2 is Baseline. The registered miners below use different IDs.

## FIR filter · 15 December 2026 UTC

On [Bittensor Testnet 723](docs/TESTNET_PROOF.md), the owner validator (UID 0) finalized **`8664249-0006`** for UID 2 alone. One operator ran both registered miners on localhost with [release 69e95b6](https://github.com/williamwxz/rtlforge-subnet/commit/69e95b621f6a432cf3ca72bd6cccb669613a6b61). Signed commitments, reveals, design checks and scoring stayed off chain. The chain recorded the vote. No miner payout was demonstrated.

| Registered miner | Generic gates | Depth | Proxy cost | Weight |
| --- | ---: | ---: | ---: | ---: |
| UID 1 · matched reference | 1,599 | 56 | 15,030.6 | 0% |
| UID 2 · search | 1,133 | 46 | 8,950.7 | 100% |

**40.45% lower proxy cost on one filter.** Two inputs shared a coefficient of −254. Adding them first lets the circuit share a multiplication. Both the source and the exact gates scored passed the same 4,197 sampled inputs per design. This does not prove all-input correctness or measure physical power, timing or area.

## What changed with more solvers and physical layout?

The [judge evidence guide](docs/JUDGE_EVIDENCE.md) separates two local checksum trials. EPFL mockturtle’s Paar method beat the best of five methods on 1 of 28 tasks. NetworkX matching beat the best of three on 5 of 24 different tasks. Each comparison added a solver slot. One operator ran the third-party code.

In a [separate Ethernet study](docs/ETHERNET_RESULTS.md), Search reduced post-route cell area against stock code by 9.2–9.6% on the generator and 3.6–3.8% on the checker. Against RTLForge’s tuned Optimizer it saved just 0.06–0.18% on the generator and used **0.28–0.46% more** on the checker. All 12 predictive layouts met 1.5 ns at one operating corner. These estimates do not establish silicon performance.

In a [separate experiment](docs/DIVERSITY_RESULTS.md), adding three programs under one operator improved the best proxy cost on 40 of 48 held-out tasks, averaging 17.7% including eight ties. A central selector with the same candidates matched every result. The experiment shows value in more methods without establishing a network cost advantage.

## Local comparison on one motor controller

Fable’s direct shift-add design earned **83.17% of the proposed weight** in a [signed localhost experiment](docs/VALIDATOR_HARDENING.md). One operator ran five miners on the same public PID task. The validator tested their answers against 4,316 inputs including 4,096 fresh private samples. It rejected the constant-zero answer and gave no credit for matching the reference.

| Passing design | Generic gates | Depth | Proxy cost | Local weight |
| --- | ---: | ---: | ---: | ---: |
| Direct shift-add | 788 | 51 | 6,816.20 | 83.17% |
| Template sweep | 996 | 45 | 7,719.00 | 14.49% |
| Optimized | 951 | 54 | 8,654.10 | 2.34% |
| Baseline | 1,259 | 65 | 13,534.25 | 0% |

The proxy is **gate count × (1 + 0.15 × logic depth)**. Icarus tests the source. Yosys and ABC map each passing design to one flat graph. The validator checks the graph’s interface and connectivity, then runs the same inputs through its gates. Both the source and the measured graph must match the expected outputs. No vote was sent.

On [one PID challenge with two placement and routing seeds](docs/SHIFT_ADD_RESULTS.md), Fable’s direct shift-add design met both 3.0 and 1.7 ns targets with the lowest cell area and estimated power among three designs. The template sweep had 27–37 ps more setup margin at 3.0 ns. Direct had 7–9 ps more at 1.7 ns, where the baseline missed setup. The all-input proof covers combinational RTL only. Routed netlists remain unproved. These are predictive, single-corner estimates. A centralized team could also try the same designs.

The [competition experiment](docs/COMPETITION_RESULTS.md) reproduced four wins and one loss for Direct against the folded template. [Separate hosted runners](docs/DISTRIBUTED_RESULTS.md) measured overhead with identical strategies. The [local validator comparison](docs/VALIDATOR_HARDENING.md) ranked Direct first.

## Run the prototype locally

For comparable scores validators must share the [pinned environment](docs/VALIDATOR_HARDENING.md). For a functional demo install Python 3.12, Yosys and Icarus Verilog. Use `brew install yosys icarus-verilog` on macOS or `sudo apt-get install yosys iverilog` on Ubuntu. From the repository root run the following commands. No wallet, chain transaction or GPU is needed.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
.venv/bin/ruff check .
.venv/bin/pytest -q
.venv/bin/python scripts/run_demo_epoch.py --epochs 8 --telemetry-out artifacts/judge.json
.venv/bin/rtlforge-dashboard --port 8080 --telemetry artifacts/judge.json
```

Open [the dashboard](http://127.0.0.1:8080), select **fir_filter** and press **Run Live Epoch** for a new local challenge. Click a passing row to compare the Verilog and inspect the audit feed. To reproduce the public replay’s FIR parameters, use the [fresh dashboard and fixed seed instructions](docs/DEMO_SCRIPT.md#replay-the-filter-locally) instead. Use only trusted local miners.

For the separate five-miner PID comparison, run `.venv/bin/python -m experiments.competition.hardened` on the pinned build. The [CI workflow](.github/workflows/ci.yml) runs Ruff and pytest on Ubuntu.

## What Bittensor adds

Different solver authors can compete without sharing how they search. A validator sends a common task over signed HTTP, checks submissions locally, then can publish relative weights against registered identities. The current local validator adds 4,096 fresh private samples and deterministic boundaries. Only designs that pass and beat the reference qualify. The three cheapest distinct costs receive ranked credit, shared across matching fingerprints. The local validator [freezes signed commitments](docs/SEALED_ROUNDS.md) before requesting any source. Three identities that know the same design in advance can still take 75% of its credit against one honest claimant. The December 15 vote used this policy with a single trusted validator. See the [mechanism and limitations](docs/MECHANISM_SPEC.md).

| Environment | What was demonstrated |
| --- | --- |
| [Bittensor testnet 723](docs/TESTNET_PROOF.md) | On 15 Dec 2026 UID 0 signed the FIR vote `8664249-0006`. Storage at the finalized block was `[(2, 65535)]`. |
| [Docker localnet 2](docs/LOCALNET_PROOF.md) | A separate five-neuron chain recorded weights and local alpha emissions. |
| Local dashboard | Four local miners. UID 0 runs search, 1 optimized, 2 baseline and 3 adversarial. The exponential moving averages (EMA) are off-chain. |

Read the public state with `.venv/bin/btcli --network test subnet show 723`. Registration does not imply continuously available miner endpoints. See the [dated readback](docs/TESTNET_PROOF.md) for storage queries.

## Historical PID vote · 14 December 2026

UID 0 signed [`8662296-0006`](docs/TESTNET_PROOF.md#historical-pid-vote) with stored weights `[(1, 16099), (2, 65535)]`. UID 1 served as baseline while rate limited. Direct was added later for local comparison.

| Testnet miner | Generic gates | Depth | Proxy cost | Normalized vote |
| --- | ---: | ---: | ---: | ---: |
| UID 1 · baseline | 1,259 | 65 | 13,534.25 | 19.72% |
| UID 2 · evolutionary search | 996 | 45 | 7,719.00 | 80.28% |

Search cut proxy cost by **43.0% on this one controller**. Simulation covers sampled inputs. The solver named Evolutionary tries up to three fixed PID templates. The recorded vote used the old public vectors and clipped scoring.

## Historical local benchmark · superseded V2

The following eight rounds used the previous verifier and scoring rules. They preceded the additional round in v2. G means generic gates and D means logic depth. These figures describe one run. Search has a time budget, and results can vary by host, tool version and run.

| Epoch | Hardware Family | Baseline (`G / D / proxy`) | Optimized (`G / D / proxy`) | Evolutionary (`G / D / proxy`) | Best cost change | Adversary (UID 3) |
| :---: | :--- | :---: | :---: | :---: | :---: | :--- |
| 0 | `fir_filter` (DSP FIR) | `1781 / 50 / 15138.5` | `1078 / 51 / 9324.7` | **`1088 / 47 / 8758.4`** | **-42.1% (1.73x)** | `WL CLONE -> 0.0` |
| 1 | `mac_tile` (Edge-AI MAC) | `1198 / 45 / 9284.5` | `948 / 44 / 7204.8` | **`975 / 40 / 6825.0`** | **-26.5% (1.36x)** | `$system BLOCK -> 0.0` |
| 2 | `crc_engine` (Parallel CRC) | `52 / 12 / 145.6` | `51 / 5 / 89.2` | **`50 / 5 / 87.5`** | **-39.9% (1.66x)** | `SIM FAIL -> 0.0` |
| 3 | `pid_datapath` (Robotics PID) | `1591 / 66 / 17341.9` | `1316 / 58 / 12765.2` | **`1372 / 47 / 11044.6`** | **-36.3% (1.57x)** | `WL CLONE -> 0.0` |
| 4 | `fir_filter` (DSP FIR) | `4384 / 68 / 49100.8` | `2179 / 67 / 24078.0` | **`2240 / 59 / 22064.0`** | **-55.1% (2.23x)** | `$system BLOCK -> 0.0` |
| 5 | `mac_tile` (Edge-AI MAC) | `3519 / 57 / 33606.4` | `3195 / 54 / 29074.5` | **`3195 / 51 / 27636.8`** | **-17.8% (1.22x)** | `SIM FAIL -> 0.0` |
| 6 | `crc_engine` (Parallel CRC) | `78 / 10 / 195.0` | `90 / 5 / 157.5` | **`83 / 5 / 145.2`** | **-25.5% (1.34x)** | `WL CLONE -> 0.0` |
| 7 | `pid_datapath` (Robotics PID) | `941 / 53 / 8422.0` | `895 / 48 / 7339.0` | **`942 / 39 / 6452.7`** | **-23.4% (1.31x)** | `$system BLOCK -> 0.0` |

After these eight local rounds the normalized moving averages were 44.7% search, 35.3% optimized, 20.0% baseline and 0.0% adversarial. All eight adversarial submissions scored zero. A matching fingerprint is a heuristic for duplicate logic, not proof of authorship.

## Hackathon scope and prior work

[2026 Bittensor Global Hackathon](https://www.hackquest.io/hackathons/2026-Bittensor-Global-Hackathon) · Track 1 — Build a Subnet.

The initial scaffold used RaoFoundation’s Bittensor subnet template at `539b77c`. This repository replaced its legacy networking stack. Work during the hackathon includes the four challenge families, solvers, Bittensor 11 signed HTTP services, verifier, scoring, dashboard, localnet experiment and testnet deployment. Bittensor, Icarus Verilog and Yosys are existing dependencies. See the [submission draft](docs/HACKQUEST_SUBMISSION_DRAFT.md).
