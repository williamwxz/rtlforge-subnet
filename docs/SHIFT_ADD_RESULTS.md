# Direct shift-add on the recorded PID challenge

**Direct won the generic proxy and met setup and hold at both clocks on both physical seeds.** Across the four matched comparisons with Evolutionary, it used 12.7–12.8% less cell area and 10.3–11.5% less estimated power. The same power reductions apply to estimated energy per result at each fixed clock. Percentages use Evolutionary as the denominator and unrounded archived metrics.

The [direct design](../scripts/shift_add/direct.v) is Fable's independent review example, preserved byte for byte from its generator. It folds the derivative, expresses the gains as signed powers of two and lets synthesis choose the adder structure. This run uses the original direct expression, without the separate hand-tuned variant. Neither the miner nor the scoring rules changed.

## Proxy and post-route comparison

| RTL | Generic gates | Depth | Proxy cost ↓ |
|---|---:|---:|---:|
| Direct | 788 | 51 | 6816.20 |
| Evolutionary (best of three templates) | 996 | 45 | 7719.00 |
| Baseline (behavioral multiplication) | 1259 | 65 | 13534.25 |

The proxy order matched the area and estimated power order in every group. Timing depended on the target. Evolutionary had 27–37 ps more setup slack at 3.0 ns. Direct had 7–9 ps more at 1.7 ns. These small gaps give little basis for calling either design faster in general. Baseline missed setup on 16 endpoints at 1.7 ns on each seed. All 12 layouts passed hold and reported zero detailed-router DRC errors and zero unconstrained endpoints.

| Seed | Target ns | RTL | Cells µm² | Setup ns | Hold ns | Critical ns | Est. mW | Est. pJ/result | Wall s |
|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 42 | 3.0 | Direct | 1384.26 | +1.6284 | +0.1291 | 1.3716 | 0.6434 | 1.930 | 50 |
| 42 | 3.0 | Evolutionary | 1585.89 | +1.6556 | +0.1305 | 1.3444 | 0.7174 | 2.152 | 59 |
| 42 | 3.0 | Baseline | 2292.39 | +0.8513 | +0.1327 | 2.1487 | 1.0126 | 3.038 | 60 |
| 42 | 1.7 | Direct | 1385.06 | +0.3690 | +0.1282 | 1.3310 | 1.1152 | 1.896 | 49 |
| 42 | 1.7 | Evolutionary | 1588.55 | +0.3598 | +0.1298 | 1.3402 | 1.2601 | 2.142 | 56 |
| 42 | 1.7 | Baseline | 2672.24 | -0.1262 | +0.1314 | 1.8262 | 2.0633 | — | 76 |
| 43 | 3.0 | Direct | 1384.26 | +1.6258 | +0.1283 | 1.3742 | 0.6428 | 1.928 | 45 |
| 43 | 3.0 | Evolutionary | 1585.36 | +1.6630 | +0.1314 | 1.3370 | 0.7167 | 2.150 | 49 |
| 43 | 3.0 | Baseline | 2293.45 | +0.8500 | +0.1315 | 2.1500 | 1.0170 | 3.051 | 50 |
| 43 | 1.7 | Direct | 1385.06 | +0.3699 | +0.1290 | 1.3301 | 1.1136 | 1.893 | 46 |
| 43 | 1.7 | Evolutionary | 1587.75 | +0.3629 | +0.1292 | 1.3371 | 1.2470 | 2.120 | 49 |
| 43 | 1.7 | Baseline | 2683.94 | -0.1229 | +0.1319 | 1.8229 | 2.0783 | — | 63 |

[Incremental results](shift_add/results.json) and [report excerpts](shift_add/readback.rpt) cover eight new runs. The four Baseline and Evolutionary rows for seed 42 come from the [original archive](physical/results.json). The collector checks the exact RTL hashes, seed flags in the flow logs, common pin placement and matching final constraints for each period. It also checks that unannotated drivers are single-pin nets or unused clock-load outputs and that no drivers are partially annotated.

## What was proved

The input is always `pid_datapath_e0_043b024300`, epoch 0, public challenge seed `block_8662294_netuid_723`. The two physical seeds vary placement and routing on this one instance. They provide no replication across PID coefficients or other challenges.

The [original proof](PHYSICAL_RESULTS.md#exact-combinational-equivalence) was replayed on the archived pair. The [Direct checker](../scripts/shift_add/check.py) follows the same decomposition. In Yosys JSON, the unsized zero leads to 32-bit additions and subtractions of shifted, sign-extended operands. The checker follows the low 26 bits to the signed `raw` wire, validates each extension and constant shift, and sums the coefficients modulo 2²⁶. Higher bits cannot carry down. The result is `632*err - 154*err_prev + 144*err_integ`, bounded in magnitude by 30,474,240 < 2²⁵. Thus truncation preserves the signed sum. With all 26 raw bits free, a Yosys SAT miter proves arithmetic shift by six and clamping to [−23354, 27487] against the same reference. All 16 output bits agree for all 2⁴⁸ binary input triples, assuming the checker and Yosys semantics. This proof covers the combinational RTL only. It excludes the wrapper, mapped and routed netlists, and X/Z behavior.

Direct passed the repository verifier's 80 vectors plus a separate 50,000-case signed simulation. The proof took 0.023 s locally and 0.127 s including seven controls. The checker rejected a changed shift amount, swapped operand source, unsigned extension and narrower sum. SAT found mismatches for a logical right shift, altered upper clamp and flipped output bit.

## Matched physical assumptions

Same [ORFS image digest](../scripts/physical/image.txt), registered wrapper (one cycle, one result per cycle), die (80 × 80 µm), fixed pins and [SDC](../scripts/physical/clock.sdc) as the [original experiment](PHYSICAL_RESULTS.md#measurement-details). Global placement, global routing and detailed routing use 42 or 43 together. Detailed placement retains its default. Each target starts from RTL with two threads, Yosys 0.68+post a5af9d690 and OpenROAD 26Q4-3723-ge545fa7c8a. The predictive Nangate45 typical library uses 1.10 V and 25 °C. Final timing uses OpenRCX SPEF and propagated clocks. Critical period equals target minus worst setup slack. Area excludes filler but includes the registers, taps and clock tree. The die stays fixed.

Vectorless total power assumes 0.1 input transitions per cycle and 50% duty. Estimated pJ per result equals mW × target ns at continuous throughput, conditional on working hardware and timing closure. A dash marks a timing failure. Power there is hypothetical. These are single-corner estimates with no workload traces, commercial synthesis comparison, signoff or silicon measurements.

## Reproduce

Use the [original host prerequisites](PHYSICAL_RESULTS.md#reproduce-from-a-clean-worktree) including host Yosys 0.71+post 5628c13240, Icarus 13.0, Python 3.12.16 and Docker amd64. From the repository root in a fresh checkout with the virtual environment activated, run the following with Bash and Python assertions enabled.

```bash
set -e
mkdir -p build/physical build/shift_add
python -m scripts.physical.generate build/physical
python scripts/physical/prove.py
python -m scripts.shift_add.check
sed s/pid_datapath_e0/gold/ build/physical/baseline.v > build/shift_add/gold.v
sed s/pid_datapath_e0/gate/ scripts/shift_add/direct.v > build/shift_add/gate.v
iverilog -g2012 -o build/shift_add/check.vvp build/shift_add/{gold,gate}.v scripts/physical/check.v
vvp build/shift_add/check.vvp
docker pull --platform linux/amd64 "$(cat scripts/physical/image.txt)"
bash scripts/shift_add/run.sh
python -m scripts.shift_add.collect
python -m pytest -q tests/test_shift_add_results.py tests/test_physical_results.py
```

The eight new routes took 45–63 seconds each (401 summed wall seconds with overlap). The runner copies the original flow into fresh seed directories and runs both periods concurrently. Full local audit reports remain under `build/shift_add/{42,43}/reports`. Compare `build/shift_add/evidence` with the archive, allowing for runtime and SPEF metadata variation. Wall times include container start through final reporting and exclude image pull, solver, checks and independent readback. Local Apple Silicon Docker only, no paid compute.
