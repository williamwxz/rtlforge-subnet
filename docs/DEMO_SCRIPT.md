# RTLForge v2 viewing guide

**Private, unchanged historical recording.** V2 shows the previous dashboard, public test inputs, clipped weights and zero for later copies. The [local validator](VALIDATOR_HARDENING.md) now samples privately, requires a strict improvement and shares matching credit. [Subsequent layout experiments](SHIFT_ADD_RESULTS.md) compare three designs. No new deployment or video release is implied.

The 2:29 recording uses local Kokoro synthetic narration and burned-in captions. Scripted browser actions operated the real dashboard with larger text and a cursor highlight. The dated testnet graphics summarize read-only results. The earlier video builder generates v1 only.

| Time | What to watch |
| --- | --- |
| 0:00 | Local Verilog comparison. The reference uses 1,328 gates and local UID 0 uses 1,194. |
| 0:08 | [Testnet 723](TESTNET_PROOF.md), three registered neurons and stored weights. |
| 0:22 | One operator, two localhost miners. UID 1 doubled as the baseline while rate limited. UID 2 ran search. Owner UID 0 signed. |
| 0:41 | Separate local benchmark. Select PID and press **Run Live Epoch**. The ninth round takes 2.4023 seconds. |
| 0:49 | Off-chain moving averages and ledger. Local UID 0 runs evolutionary search. |
| 0:59 | The selected design takes 49.63 ms to simulate and 308.33 ms to synthesize. Compare the two implementations. |
| 1:16 | The audit feed shows a matching structural fingerprint. The duplicate earns zero. |
| 1:28 | Return to the testnet example. Gates fall from 1,259 to 996 and depth from 65 to 45. |
| 1:42 | The generic-gate proxy falls 43% for this example. Physical power, timing and area remain unmeasured. |
| 1:54 | Scoring, a 4.07× weight ratio and one recorded vote. No testnet miner payout was shown. |
| 2:11 | Proposed robotics use and the next experiment with physical layout. |
| 2:22 | Try the [local benchmark](../README.md) with a competing solver. |

Running the benchmark creates new telemetry. The recording, its exact extra round and its narration are separate from the repository.
