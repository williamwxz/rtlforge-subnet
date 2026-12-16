# RTLForge V4.1 viewing guide

**Private video · 2:41.8 · 1080p · synthetic narration and captions.** The [public interactive replay](https://williamwxz.github.io/rtlforge-subnet/) works without an account or installation. The [judge evidence guide](JUDGE_EVIDENCE.md) links the underlying benchmark records.

## Try the same comparison

Keep **FIR filter** selected and click **Start replay**. Open **Inspect** on Search to see the submitted Verilog. Close it, uncheck **Copy** and click **Replay what-if**. Optimizer inherits the other half of its group’s weight. For a different experiment, restore Copy and remove Search to see a 50/50 split.

The browser replays [four archived local submissions](../demo/README.md) at an illustrative pace. Changing the lineup uses production scores computed from the same recorded checks. It runs no new solver, verification or transaction.

| Local entry | Four miners | Without Copy | Registered Testnet role with the same number |
| --- | ---: | ---: | --- |
| Local 0 · Search | 83.92% | 83.92% | UID 0 · owner validator and signer |
| Local 1 · Optimizer | 8.04% | 16.08% | UID 1 · baseline, 0% |
| Local 2 · Baseline | 0% | 0% | UID 2 · search, 100% |
| Local 3 · Copy | 8.04% | Excluded | No participant |

## Timeline

Times mark narration starts. The four-miner replay and the two-miner [Testnet vote](TESTNET_PROOF.md) used the same FIR parameters in separate runs.

| Start | What to watch |
| --- | --- |
| 00:00.00 | Which implementation uses fewer resources for the same answers? |
| 00:04.50 | The public RTLForge browser replay. |
| 00:08.88 | Start the filter race with four local miners. |
| 00:13.20 | Each miner signs a commitment binding its code, identity, round, challenge and private nonce. |
| 00:18.02 | The validator [freezes commitments](SEALED_ROUNDS.md) before requesting code. |
| 00:23.25 | Inspect Search’s source Verilog and the check of the exact mapped circuit used for scoring. |
| 00:29.90 | Both passed 4,197 sampled inputs including 4,096 fresh private cases in the recorded run. |
| 00:37.28 | Inspect the code. Sampling can miss bugs. |
| 00:40.98 | Search used more gates than Optimizer (1,133 vs 1,051) but fewer logic levels (46 vs 54). |
| 00:45.40 | Against the reference (1,599 gates, depth 56), Search cut cost from 15,030.6 to 8,950.7, down **40.45%**. The proxy is gates × (1 + 0.15 × depth). |
| 00:53.02 | Optimizer and Copy share a mapped fingerprint. |
| 00:58.92 | Each gets 8.04%. Switch off Copy. |
| 01:03.40 | Optimizer now gets the entire 16.08%. |
| 01:07.90 | A miner cannot adapt its commitment to a later reveal. Prior coordination remains possible. |
| 01:13.25 | Separate FIR run on Bittensor Testnet 723, 15 December 2026 UTC. |
| 01:19.00 | One operator ran two registered miners on localhost. UID 1 matched the reference. Only UID 2 improved. |
| 01:24.78 | UID 0 signed the finalized vote `8664249-0006` for UID 2 alone. Design checks stayed off chain. |
| 01:29.98 | The recorded row `[(2, 65535)]` confirms the vote. No payout was demonstrated. |
| 01:33.80 | Can a sixth algorithm improve the best of five on a checksum task? |
| 01:37.85 | Three incumbents tied at 42 gates and depth five on [CRC-16 epoch 25](../experiments/external/paar/results.jsonl#L27). |
| 01:42.58 | EPFL mockturtle Paar used 40 gates at the same depth, reducing proxy cost from 73.5 to 70. |
| 01:48.60 | [Paar](../experiments/external/paar/RESULTS.md) won once, tied four times and lost 23 times in 28 trials. Mean best cost relative to reference fell from 0.64736 to 0.64615. |
| 01:53.90 | In a separate set of 24 trials, [NetworkX matching](../experiments/external/RESULTS.md) won five times, tied 12 times and lost seven times against the best of three. The ratio fell from 0.67702 to 0.67127. |
| 02:00.02 | One operator ran the third-party algorithms. Each extra solver slot cost compute. Independent participation remains untested. |
| 02:05.75 | A separate [Ethernet CRC-32 study](ETHERNET_RESULTS.md) compared complete generator and checker blocks on two layout seeds. |
| 02:12.00 | Search reduced generator cell area by 9.2–9.6% against stock code. |
| 02:17.28 | Checker cell area fell 3.6–3.8% against stock. |
| 02:20.18 | Against RTLForge’s own tuned Optimizer, Search saved 0.06–0.18% on the generator and used 0.28–0.46% more on the checker. |
| 02:26.62 | All 12 predictive Nangate45 layouts met 1.5 ns at one corner. No silicon measurement or timing guarantee. |
| 02:34.43 | Try the replay and bring a solver or an engineering case. The video ends at 02:41.8. |

## Replay the filter locally

Follow the [setup instructions](../README.md). Start a fresh dashboard with a new telemetry filename so the first round is epoch 0. For a new local run, supply the recorded public seed through the API. The family selector alone generates a new seed. Use two terminals for this example.

```bash
.venv/bin/rtlforge-dashboard --host 127.0.0.1 --port 8080 --telemetry artifacts/fir-replay.json
```

```bash
curl --fail --silent --show-error http://127.0.0.1:8080/api/run-epoch \
  -H 'Content-Type: application/json' \
  -d '{"family":"fir_filter","seed":"block_8664243_netuid_723"}' \
  -o /dev/null
```

Open or refresh [the dashboard](http://127.0.0.1:8080) and select the first search row. Private samples, execution time and results can vary with each run and tool build.
