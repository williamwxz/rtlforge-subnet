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

The [validator](../rtlforge/validator/validator.py) derives the testnet seed from the metagraph block number and subnet ID. The local runner accepts a seed prefix. The generator hashes the epoch, family and seed to vary the parameters. The public specification includes the seed and task parameters. The validator withholds its testbench from the request, but anyone with the generator can reconstruct deterministic inputs. Passing the vectors cannot establish equivalence on every input.

The validator signs each HTTP POST to `/solve` using Bittensor 11 `btauth/1`. The [miner](../rtlforge/miner/server.py) checks the signature, receiver, freshness, replay state and authorized validator identity. Nonces live in memory. The [protocol](../rtlforge/protocol.py) defines the public specification and response.

## Checks before scoring

1. The [static filter](../rtlforge/verifier/security.py) rejects disallowed constructs such as file access, system commands and synthesis directives.
2. Icarus Verilog and `vvp` run the candidate against generated vectors. Compilation failures, timeouts and mismatches fail verification.
3. [Yosys and ABC](../rtlforge/verifier/eda.py) synthesize generic gates. The flow normalizes source layout and hides internal names, rejects inferred latches and extracts gate count G and longest topological path D. The telemetry key `ppa_cost` holds **C = G × (1 + 0.15 × D)**. This proxy omits routing, load, physical area, nanosecond timing and power.
4. A [structural fingerprint](../rtlforge/verifier/fingerprint.py) uses four rounds of Weisfeiler–Lehman refinement and SHA-256. It compares connectivity and gate types while ignoring internal names. Within a round, the first passing response for each hash is eligible. Later matches score zero.

The validator orders responses by its receipt timestamp, then UID. Requests currently run sequentially, so query order can decide who receives credit for identical outputs. Independent solvers can converge on the same circuit, and structural changes can evade matching. The fingerprint cannot establish authorship or prevent all collusion. Static filters and timeouts also do not provide complete isolation for hostile inputs.

## From scores to a vote

The [scorer](../rtlforge/incentive/scoring.py) assigns zero to failures and later duplicates. For each other design it computes the following values.

```text
ratio = reference_cost / max(candidate_cost, 0.000001)
score = clip(ratio ^ 2.5, 0.05, 25)
round_weight = score / sum(scores)
moving_average = 0.65 × previous_average + 0.35 × round_weight
```

A baseline match scores 1. The exponent rewards larger improvements, and clipping limits outliers. When no positive score exists, all round weights are zero. Missing miners' previous averages decay. The tracker divides each average by the sum of averages when positive. A zero round score can therefore coexist with a positive historical average.

On testnet the recorded run started with a fresh tracker. For costs 13,534.25 and 7,719.00 the raw scores were 1 and 4.070829, giving normalized weights of 19.72% and 80.28%. Scaling relative to the maximum yielded stored integers 16,099 and 65,535. Owner UID 0 signed the vote. No testnet payout is established.

## Validation and next tests

The [tests](../tests/) exercise authentication, invalid logic, prohibited constructs, renamed copies, solvers and dashboard execution. The [recorded local round](DEMO_SCRIPT.md) took 2.4023 seconds for four miners. Its selected design spent 357.96 ms in simulation and synthesis. Verification time depends on design and host.

Before using scores for independent operators, test randomized query order, separately generated verification inputs, formal equivalence, stronger execution isolation and cross-validator reproducibility. Compare the proxy ranking with power, timing and area after place and route.
