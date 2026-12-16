# RTLForge evidence guide

Start with the [offline replay](../demo/README.md). Remove Search on the FIR task to see two matching designs share credit. The [Testnet 723 vote](TESTNET_PROOF.md) used two registered miners under one operator. Only the vote was recorded on chain. The experiments below ran locally.

## Did another algorithm help?

* [NetworkX matching](../experiments/external/RESULTS.md) beat the best of three incumbents on 5 of 24 withheld checksum tasks, tied 12 and lost 7. Adding that slot lowered average best cost relative to reference from 0.67702 to 0.67127.
* [EPFL mockturtle Paar](../experiments/external/paar/RESULTS.md) faced five incumbents on a separate set of 28 tasks. It won once, tied four times and lost 23. Marlin had the best single-method average.

**The one decisive case** was [epoch 25, crc_engine_e25_072b310c6f](../experiments/external/paar/results.jsonl#L27), a CRC-16 update on eight data bits. Source and mapped checks used 4,200 sampled inputs. Greedy, Blossom and Marlin each needed 42 gates at depth 5. Paar used 40 at the same depth. At gates × (1 + 0.15 × depth), this cuts proxy cost from 73.5 to 70, a 4.76% saving over the best incumbent. The reference cost was 103.4.

The portfolio keeps the cheapest passing design or the reference on each task. Only that one minimum changed. Its contribution to the mean was (73.5 − 70) / 103.4 / 28 ≈ 0.00121, lowering the ratio from 0.64736 to 0.64615. Extra slots cost compute. These runs used outside code under one operator and establish neither independent participation nor network savings.

## Did the change survive layout?

A [separate Ethernet CRC-32 study](ETHERNET_RESULTS.md) routed complete generator and checker blocks at 1.5 ns on two seeds. All 12 runs met timing. Compared with stock upstream code, Search reduced post-route cell area by 9.2–9.6% on the generator and 3.6–3.8% on the checker. Against an already tuned implementation, Search saved just 0.06–0.18% on the generator and used **0.28–0.46% more** on the checker. Estimated power had no consistent winner.

These are predictive Nangate45 layouts with fixed die size. They do not measure the epoch 25 design or manufactured silicon. The [all-input check](../experiments/ethernet/proof.py) covers connected CRC update logic before mapping. Stream tests were sampled. Neither study demonstrates customer demand.
