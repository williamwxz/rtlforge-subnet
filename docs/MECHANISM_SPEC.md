# RTLForge mechanism

A validator gives miners the same hardware task, checks their Verilog locally and assigns weights based on the cost of passing, distinct designs. The [recorded testnet example](TESTNET_PROOF.md) used two miners. The [dashboard benchmark](../README.md) uses four local miners and never submits a transaction.

## Challenge and transport

[Challenge generators](../rtlforge/challenges/) produce four kinds of combinational circuit.

| Family | Task |
| --- | --- |
| `fir_filter` | Apply a weighted sum to signal samples |
| `mac_tile` | Multiply and accumulate low-precision inputs |
| `crc_engine` | Compute a parallel checksum |
| `pid_datapath` | Compute a bounded motor-control command |

The [validator](../rtlforge/validator/validator.py) derives the testnet seed from the metagraph block number and subnet ID. The local runner accepts a seed prefix. The generator hashes the epoch, family and seed to vary the parameters. The public specification includes the seed and task parameters. The archived 80 cases were publicly reproducible. The local validator adds deterministic boundaries and 4,096 fresh validator-only cases shared within each round. Only the public specification goes to miners. Passing the vectors cannot establish equivalence on every input.

The validator signs receiver-bound `btauth/1` requests to `/commit` and `/reveal`. The [miner](../rtlforge/miner/server.py) accepts one authorized validator. Each miner signs its commitment and opening. The validator freezes all timely authenticated commitments before asking for any openings. Only exact matches to the round, task, identities, nonce and source advance. There is no plaintext solve fallback. [Sealed rounds](SEALED_ROUNDS.md) details deadlines, local tests and the remaining advantage for prearranged copies.

## Checks before scoring

1. The [static filter](../rtlforge/verifier/security.py) requires one module named for the challenge and rejects synthesis attributes, file access, system commands and directives. Both tools receive identical normalized source.
2. Icarus Verilog and `vvp` run the candidate against generated vectors. Compilation failures, timeouts and mismatches fail verification.
3. [Yosys and ABC](../rtlforge/verifier/eda.py) synthesize generic gates. Yosys checks hierarchy, flattens the design and checks the mapped output. The [graph validator](../rtlforge/verifier/netlist.py) independently requires the public port names, directions, widths, indexing and signedness. It rejects empty, cyclic, disconnected, multiply driven or unknown logic and unsupported cells. Both reference and candidate use the same checked graph for gate count G, longest logic path to an output D and fingerprint. The telemetry key `ppa_cost` holds **C = G × (1 + 0.15 × D)**. This proxy omits routing, load, physical area, nanosecond timing and power.
4. The graph evaluator packs one sample per bit and evaluates the eight supported primitive types in topological order. Both source RTL and measured gates must match the trusted expected output on every public, boundary and fresh sample. The validator uses one synthesis result per source that passes simulation, including the baseline. An incomplete check, timeout or mismatch prevents scoring. This tests generic gates on sampled inputs. It cannot establish all-input equivalence or post-route correctness.
5. A [structural fingerprint](../rtlforge/verifier/fingerprint.py) uses four rounds of Weisfeiler–Lehman refinement and SHA-256. It compares connectivity and gate types while ignoring internal names.

Validators must use the same [pinned tools](VALIDATOR_HARDENING.md). Mapping and fingerprints vary by build. Poll order no longer determines credit. Matching hashes share a single allocation. This cannot establish authorship, prevent all collusion or isolate hostile inputs.

## From scores to a vote

The [scorer](../rtlforge/incentive/scoring.py) requires a valid reference and strictly lower positive cost. Failed designs and baseline matches receive zero. Rank distinct improving costs from low to high. Award the first three tiers as follows.

```text
savings = (reference_cost − candidate_cost) / reference_cost
tier_score = savings ^ 2.5 × rank_multiplier     (1, 0.25, 0.0625)
claim_score = tier_score / hashes_in_tier / claims_on_hash
round_weight = claim_score / sum(claim_scores)
```

No positive scores means zero weights and no submission. Proposals contain only positive current weights. The local EMA display combines 65% previous value and 35% round weight for eligible miners, resets missing or unpaid miners and renormalizes. [Controls and limits](VALIDATOR_HARDENING.md) cover copying, identity inflation and rare errors.

## Recorded votes on NetUID 723

On [15 December 2026 UTC](TESTNET_PROOF.md), the sealed FIR round used the current rule. Both registered localhost miners passed 4,197 samples on source and mapped gates. UID 1 matched the baseline. UID 2 reduced the proxy cost by 40.45% and took all the weight. One operator ran the miners and validator. Only UID 0’s vote `8664249-0006` went on chain, storing `[(2, 65535)]`.

### Historical PID vote

The superseded V2 recording and 14 December PID vote predate these changes. The old score clipped (reference / cost) ^ 2.5 to [0.05, 25], credited the earliest matching hash and allowed a baseline score of 1. On testnet the recorded run started with a fresh tracker. For costs 13,534.25 and 7,719.00 the raw scores were 1 and 4.070829, giving normalized weights of 19.72% and 80.28%. Scaling relative to the maximum yielded stored integers 16,099 and 65,535. Owner UID 0 signed the vote. No testnet payout is established.

## Validation and next tests

The [tests](../tests/) exercise authentication, invalid logic, prohibited constructs, renamed copies, solvers and dashboard execution. The [V3 local replay](DEMO_SCRIPT.md) took 3.6882 seconds for four miners, with no transaction. Verification time depends on design and host.

Before recruiting independent operators, test multi-validator coordination and durable replay protection, general equivalence checks, stronger execution isolation and cross-validator agreement. The [routed comparison](SHIFT_ADD_RESULTS.md) covers one challenge.
