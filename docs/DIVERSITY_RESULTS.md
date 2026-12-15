# Do additional RTL methods improve the checked portfolio?

**Three programs developed on separate branches under one operator lowered the best incumbent proxy cost on 40 of 48 held-out tasks.** Development isolation is asserted and cannot be verified from Git. The remaining eight tied. The mean of the 48 per-task reductions was 17.7%, charging zero gain for ties. Checking the extra offers cost 58.02 additional CPU seconds. The combined pool improved quality on tasks the incumbent could already solve, with no increase in coverage. All arms beat reference on 47 of 48 tasks.

**This supports opening the search to more methods.** A central selector with access to the same offers reproduced every combined result in reverse order. The experiment shows no intrinsic network advantage. The proposed reward rule removed order sensitivity but concentrated 47.3% of distributed credit on one method and allowed a copying coalition to divert up to half of a round’s credit. Keep it experimental.

## Paired outcomes

| Family | Tasks | Combined beats incumbent | Ties | Strict winners supplied by | Gains on preference value |
|---|---:|---:|---:|---|---:|
| FIR | 12 | 12 | 0 | Cedar 5, Marlin 7 | 12 |
| MAC | 12 | 12 | 0 | Quartz 12 | 12 |
| CRC | 12 | 4 | 8 | Marlin 4 | 5 |
| PID | 12 | 12 | 0 | Quartz 12 | 12 |

The three new programs alone beat both the full incumbent and the three-slot central comparator on 40 tasks, lost five and tied three against each. All five losses were CRC cases. CRC 1 (`crc_engine_e1_12c729d3e5`) returned six offers tied with reference at 30.45. Two incumbent offers (e3 and e1) shared a fingerprint, the sole repeated candidate graph within a task. All three ledgers correctly issued no credit that round.

### Quality and compute

**Equal slots did not mean equal work.** New only was cheaper to verify in this harness. It required 96 checks against 144 for Central3, averaging 0.49 vs 0.79 CPU seconds per checked candidate. Including common setup and reference but excluding generation gives 61.65 vs 129.00 CPU seconds. Cold imports distort the totals below. They exclude 24.44 CPU seconds of Central3 training and all method development. Do not infer a persistent-worker savings ratio.

All times are seconds. The mean ratio is the average of individual best costs divided by reference, lower is better. CPU per improvement includes every failed attempt and the no-winner case. The [machine-readable summary](../experiments/diversity/summary.json) includes the replay, stress counts and raw credits.

| Pool | Slots / checked | Mean ratio | Mean preference value | Cold harness CPU | CPU / improvement | Elapsed | Mean / median / p95 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Full incumbent | 216 / 216 | 0.6491 | 0.2173 | 251.26 | 5.346 | 257.92 | 5.373 / 4.995 / 9.800 |
| Central3 | 144 / 144 | 0.6501 | 0.2166 | 168.36 | 3.582 | 174.10 | 3.627 / 3.299 / 6.330 |
| New only | 144 / 96 | 0.5382 | 0.2764 | 72.58 | 1.544 | 73.10 | 1.523 / 1.377 / 3.754 |
| Combined and equal-access replay | 360 / 312 | 0.5320 | 0.2831 | 309.28 | 6.580 | 316.58 | 6.595 / 5.921 / 13.035 |

The new-only arm was cheapest in this harness. It skipped verification on 48 unsupported cases, one third of its slots. It spent 10.93 CPU seconds on cold generation including imports and 47.09 on candidate checks, versus 39.36 and 114.44 for Central3. The actual solver calls used only 0.046 and 0.041 CPU seconds respectively. Incumbents import the project’s warm template stack, while newcomers use lightweight standalone modules. Do not extrapolate the cold-start gap to persistent workers. Setup and reference added 14.56 CPU seconds to each arm. Every one of the 312 submitted designs and 48 references passed 4,188–4,316 samples per task. No timeouts, CPU rejections, malformed responses or tool failures occurred. Maximum generation CPU was 0.366 ms for Cedar, 0.319 ms for Quartz and 10.460 ms for Marlin.

### What disappears if one method is withheld?

The three outcome columns compare an offer with reference. The last two columns count rounds where withholding this method from the full union worsens the best published proxy or lowers the preference value. Contributions can overlap across preferences. The full union uses 48 slots per method except the CRC-only e3 and PID-only direct, which have 12 each.

| Method | Better | Tied | Worse | Abstain | Unique proxy win | Unique preference contribution |
|---|---:|---:|---:|---:|---:|---:|
| Cedar | 29 | 0 | 7 | 12 | 5 | 16 |
| Quartz | 36 | 0 | 0 | 12 | 24 | 33 |
| Marlin | 23 | 1 | 0 | 24 | 11 | 14 |
| Optimized | 47 | 1 | 0 | 0 | 2 | 2 |
| e0 | 40 | 1 | 7 | 0 | 2 | 3 |
| e1 | 35 | 1 | 12 | 0 | 1 | 1 |
| e2 | 46 | 1 | 1 | 0 | 0 | 2 |
| e3 | 11 | 1 | 0 | 0 | 0 | 0 |
| Direct | 12 | 0 | 0 | 0 | 0 | 0 |

### Reward stress tests

Largest shares use total distributed credit across the 47 paying rounds. Stress columns give the number of tasks affected and the maximum normalized gain or shift, expressed in percentage points. All 48 tasks were probed.

| Rule | Largest share | Effective count | Reverse order | Three outside copies first | Pair withholds one | Pair copies leader |
|---|---:|---:|---:|---:|---:|---:|
| Sequential | e2 30.6% | 4.46 | 47 / 100 | 47 / 100 | 18 / 2.99 | 43 / 85.48 |
| Production | Quartz 46.0% | 3.49 | 0 / 0 | 47 / 74.79 | 0 / 0 | 47 / 49.86 |
| Preferences | Quartz 47.3% | 3.32 | 0 / 0 | 46 / 75 | 0 / 0 | 46 / 50 |

No rule shifted on renaming identities or adding an invalid entry. The leader appending three of its own clones never increased its group share. No tested attack increased total production or preference raw credit. Sequential raw credit increased by up to 0.03 under reversal or copying and 0.01 under withholding. Under preferences, three outside copies can still take three quarters of a sole winner’s reward by splitting its claim. The order-independent rule does **not** fix copying or establish ownership. It was more concentrated than production. The subsequent [sealed submission experiment](SEALED_ROUNDS.md) tests late copying under production scoring. Prearranged copies remain a risk.

## Three cases worth inspecting

- **MAC 0** (`mac_tile_e0_c3d9ecee62`) multiplies seven signed 8-bit lane pairs and adds a 22-bit bias, with a 1,023 upper clamp. Quartz used 2,789 gates at depth 53, lowering the incumbent’s best 33,870.20 cost to 24,961.55 (26.3%). Cedar used 25 fewer gates than Quartz but reached depth 111 and lost even to the reference on the published metric. The preference rule awarded Quartz all credit. Sequential scoring gave 41.4% to an earlier, inferior incumbent.
- **FIR 0** (`fir_filter_e0_2e56327420`) is a seven-tap 12-bit symmetric filter. Marlin’s 1,163 gates and depth 55 beat the best incumbent’s 1,544 gates and depth 47 by 13.4% on generic cost. The shallower incumbent still matters. The preference rule split normalized credit 51.6% Marlin and 48.4% incumbent e2. Production gave Marlin 81.9%, while the sequential ledger gave it 10.8%.
- **CRC 0** (`crc_engine_e0_fe6a412bc4`) had three equal winners at 41 gates and depth four. Marlin received a third of preference credit alongside e0 and e1, but removing Marlin left the best result unchanged. A high share alone is not evidence of an incremental contribution.

## What was frozen

The [protocol](../experiments/diversity/PLAN.md) is local commit `eab85fc`, based on `0c7484c`. The fixture-tested [runner](../experiments/diversity/run.py), [reward comparison](../experiments/diversity/ledger.py) and [report](../experiments/diversity/report.py) were frozen at `ed59c56` before inspecting the three contributor commits. The local merge `9967ce3` retains the original solver sources and commit parents. The [development exclusions](../experiments/diversity/development.json) were frozen at `95c8aca` before the draw. No method was assigned by lane. Contributors chose how to implement a public spec and when to abstain.

| Contributor | Original commit | Method and coverage |
|---|---|---|
| [Cedar](../experiments/diversity/cedar.py) | `ad285d42d8f14c11971b712fe18990368eef55fa` | Factors signed linear expressions and compresses a bit matrix for FIR, MAC and PID |
| [Quartz](../experiments/diversity/quartz.py) | `3759e3741c7c0bf6a8f06d2415ae14ca5a96e204` | Combines weighted columns with Dadda reduction for FIR, MAC and PID |
| [Marlin](../experiments/diversity/marlin.py) | `ae8148cdcbf45bf574277ac0c41a23943d0c1763` | Shares parity terms under a depth budget for CRC and uses symmetric FIR with folded bias |

These are distinct submitted programs in one local experiment. Isolation during development is based on the supplied provenance. There was no test of separate operators, network transport, signatures, discovery, token economics or economic independence. The sources use standard-library computation and do not import project solvers. Code review and a temporary working directory are not an adversarial sandbox. The programs must be trusted.

## Screening for overlap

The seed derived from the original SHAs was `88409063139bada5b3a1eb49170b57397a87e50edb065ff8942016d7b4a96108`. The historical exclusion list had 105 distinct family/parameter combinations. We added Cedar epochs 1–5 across four families, its epoch-3 MAC clamp-disabled variant and the FIR-as-CRC metadata control, Quartz epochs 1–5 for the three arithmetic families and CRC epoch 1, and Marlin epochs 0–7 for FIR and CRC. Of those 54 entries, Cedar MAC 5 already appeared in competition, Quartz MAC 2 in pruning, and the clamp variant in the demo. That left 156 distinct exclusions including the metadata control. These exclusions are intentionally broader than the committed contributor tests. Other undisclosed development exposure cannot be ruled out.

The first 51 proposals yielded 48 eligible tasks. MAC epochs 5, 11 and 12 collided with demo, warm and declared development parameters respectively. All were discarded automatically before scoring. The [raw manifest and records](../experiments/diversity/results.jsonl) include the specific IDs. Each family contributed 12 distinct tasks. The reserve was never drawn. This small public-generator split does not measure out-of-distribution performance.

## Reading the comparison

The incumbent checks the entire original unpruned [warm portfolio](WARM_SEARCH.md), including direct signed-digit PID. Its e0–e3 labels identify different family-specific variants. Central3 checks the first three methods per family from the frozen two-case-per-family training ranks. Its historical screening used 24.44 CPU seconds, outside request costs. The three new programs have the same maximum three slots as Central3. An abstention consumes a slot, so the budgets match by allowance, not actual work. Development labor and prior contributor compute are unknown. The union has more slots than either group and cannot worsen a minimum. A reverse-order equal-access central replay uses precisely the union’s offers. Equality there is a control by construction, not evidence of distributed execution speed.

The runner rotates the actual execution order, then evaluates each arm from identical measured offers. Each public spec goes to a cold subprocess with no private case data. Solve CPU above 100 ms is rejected after return, with a five-second outer wall limit including startup. These ceilings apply equally. Every emitted offer goes through the original static filter, source simulation and exact measured-graph evaluation with the same task-local private and boundary samples as reference. No proof or answer is carried across tasks. No all-input or post-route claim follows. A passing design is eligible for the primary metric only if its generic gate count × (1 + 0.15 × logic depth) cost strictly improves on reference. A ratio of one includes fallback to reference when none improve.

Elapsed time and user + system CPU include task construction, reference checks, all cold worker launches, generation and verification. Each arm is a sum of actual shared serial measurements. They must not be added together. Offline replay, interpreter startup of the controller, input draw, file logging and retrospective analysis are outside arm timings. No paid resources or chain activity were used.

## How to interpret credits

Each round compares the original [sequential ledger](../experiments/warm/search.py), the [production three-tier scorer](../rtlforge/incentive/scoring.py) before EMA, and a new off-chain preference rule. The first two optimize the published proxy. Production permits discounts for runners-up. Sequential credits accrue to successive improvements in predeclared order, irrespective of actual execution time. The preference rule deliberately asks a different question. An offer can beat reference on a weighted gate/depth preference while losing on the published proxy. A preference win should never be reported as a published-metric win.

For example, given 100 gates at depth 100 as reference, an offer with 80 gates at depth 110 has area-focused ratio 0.8 × 0.80 + 0.2 × 1.10 = 0.86. It earns up to 0.13/3 on that preference after the 0.01 floor. Only the lowest ratio earns anything for each preference. All weights are strictly positive, so a dominated offer cannot win. Exact rational ties split by distinct metric pair, fingerprint and then claimant. Cloning does not create extra total value. It can divert another claimant’s share. The three preferences are illustrative assumptions, not measured customer demand. Per-round normalization discards the scale of raw improvements.

Marginal contributions remove each method in turn without reallocating its slot. A unique best means the published objective worsens without that solver. A unique preference contribution means the average preference value falls. Several tied alternatives can each be dispensable. A method can receive credit while having no unique contribution. Reported solver identities are code labels, including the cross-family incumbent template indices. Effective count is 1 / sum of squared aggregate shares after rescaling the summed per-round normalized credits to one. Empty rounds contribute zero. There is no assumption that labels correspond to people.

For the stress tests the leader is the first lowest published-cost valid offer in the original order. Self-copy appends three extra claims to the leader’s side. First-copy puts those claims before the original, counting the copies as outsiders. All pairs are tested for one member withholding. Pairs excluding the leader also replace one offer with that leader’s design. The [report](../experiments/diversity/report.py) gives the maximum gain across variants for each task and counts tasks with gain over 1e−12. These are counterfactual scores on previously checked graphs, not fresh submissions or payouts. Reversing changes poll order and UIDs. Relabelling reverses names without moving the offers. An invalid control has a failed simulation result. The controls cannot establish Sybil resistance or authorship.

## Replay

From the repository root use Python 3.12.16, Yosys 0.71+post `5628c13240`, Icarus 13.0 and project dev dependencies. The measured machine ran arm64 macOS 27.2.1. Other tools can change rankings and timings. To analyze existing records, no contributor Git objects are required. For new measurements retain the three original Git objects locally. The runner checks source bytes against them with lazy fetching disabled. Use a new output path. Never send unreviewed code to the worker.

```bash
.venv/bin/python -m experiments.diversity.report experiments/diversity/results.jsonl
export PYTHONHASHSEED=0
.venv/bin/python -m experiments.diversity.run \
  ad285d42d8f14c11971b712fe18990368eef55fa \
  3759e3741c7c0bf6a8f06d2415ae14ca5a96e204 \
  ae8148cdcbf45bf574277ac0c41a23943d0c1763 \
  --declared experiments/diversity/development.json --out /tmp/diversity-replay.jsonl
.venv/bin/python -m experiments.diversity.report /tmp/diversity-replay.jsonl
.venv/bin/pytest -q tests experiments
.venv/bin/ruff check .
```

## Verification and integration

At `77bbaf6` the combined run passed 113 tests and 42 subtests in 86.15 s, with one Starlette deprecation warning. The archive test reproduced the summary and checked the original generator SHA-256 digests. The evaluator and its tests passed Ruff. **Repository-wide Ruff 0.17.7 reported two outstanding findings** in the original contributor files, SIM102 at `experiments/diversity/marlin.py:72` and I001 at `tests/test_diversity_quartz.py:3`. The submitted source and tests remain byte-identical. A later commit (`27ef0f9`) exempted only those two file/rule combinations to retain byte provenance. Any later formatting change to the generator requires retaining the exact measured version for replay.

For local integration retain the merge history, including all three original parents, with a fast-forward from `0c7484c` to the reviewed evaluation tip. A source-only snapshot without the original Git objects can replay the archived report, but the measurement runner checks those objects before execution. That experiment left defaults unchanged. The later [sealed round controls](SEALED_ROUNDS.md) test the production three-tier scorer separately. The historical copy probes assume access to a design before scoring. The preference rule remains experimental.
