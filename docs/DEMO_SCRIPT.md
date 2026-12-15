# RTLForge V3 viewing guide

**2:47 · Private video · 1080p with narration and captions.** V3 combines a recording of the local dashboard with graphics explaining the [15 December Testnet vote](TESTNET_PROOF.md). The dashboard click starts a separate local experiment. It sends no transaction. V3 supersedes the historical V2 walkthrough.

## Keep the two sets of IDs separate

| UID | Registered Testnet round | Local dashboard replay |
| --- | --- | --- |
| 0 | Owner validator and signer | Search · 83.92% |
| 1 | Baseline · 0% | Optimized · 8.04% |
| 2 | Search · 100% | Baseline · 0% |
| 3 | No participant | Adversarial copy · 8.04% |

One operator ran both experiments. The replay used the same FIR parameters and fresh samples. Its four local miners competed for off-chain weights. The dashboard rounds the **40.45%** reduction to **40.5%**. The two registered miners competed separately for the recorded vote.

## Timeline

| Time | What to watch |
| --- | --- |
| 0:00 | Select FIR and click **Run Live Epoch** locally. |
| 0:05 | Recorded filter round. Generic cost drops from 15,030.6 to 8,950.7. |
| 0:11 | NetUID 723, 15 December 2026 UTC. UID 0 signed `8664249-0006` for UID 2 alone. The stored row was `[(2, 65535)]`. No payout shown. |
| 0:24 | One operator, two registered miners on localhost. Only the vote went on chain. |
| 0:28 | Seven weighted inputs form a 25-bit output. |
| 0:35 | Separate local replay. Local UID 0 leads. Local UID 1 uses fewer gates (1,051 vs 1,133) but eight more levels (54 vs 46). |
| 0:51 | Compare Verilog. The second and sixth inputs share a factor. Search can replace two products with `(x1 + x5) × −254`. |
| 1:04 | The audit finds matching fingerprints for local UIDs 1 and 3. They split one allocation. |
| 1:11 | The validator freezes signed commitments before requesting code. Missing, late or mismatched openings earn zero. |
| 1:25 | In [48 archived replay controls](SEALED_ROUNDS.md), late copies never gained. Three identities that knew a design in advance could still take 75% of its credit against one honest claimant. |
| 1:39 | Off-chain checks for the recorded Testnet round. Verilog and the measured gates passed 4,197 samples per design. All-input correctness remains unproved. |
| 1:57 | Registered UID 1 matched the reference. UID 2 cut generic gates from 1,599 to 1,133 and depth from 56 to 46. Physical power, timing and area remain unmeasured. |
| 2:16 | In a [separate solver experiment](DIVERSITY_RESULTS.md), three programs improved 40 of 48 tasks. The average reduction was 17.7% including eight ties. A central selector matched all 48 results with equal access. |
| 2:35 | Proposed next test for a signal-processing team. Place and route finalists under the same timing constraint and compare area. |

## Replay the filter locally

Follow the [setup instructions](../README.md). Start a fresh dashboard with a new telemetry filename so the first round is epoch 0. The recorded browser run supplied the public seed through the API. The family selector alone generates a new seed. Use two terminals for this example.

```bash
.venv/bin/rtlforge-dashboard --host 127.0.0.1 --port 8080 --telemetry artifacts/fir-replay.json
```

```bash
curl --fail --silent --show-error http://127.0.0.1:8080/api/run-epoch \
  -H 'Content-Type: application/json' \
  -d '{"family":"fir_filter","seed":"block_8664243_netuid_723"}' \
  -o /dev/null
```

Open or refresh [the dashboard](http://127.0.0.1:8080) and select the first search row. The V3 local run took 3.6882 seconds. Timings, private samples and search results can vary by run and tool build. The edited footage enlarges the interface and highlights the cursor. Its moving averages stay local.
