# One PID pair through detailed routing

**Historical two-design run at `925c53a`.** The baseline is Yosys-synthesized behavioral RTL. There is no commercial synthesis comparison or post-route equivalence check. “Evolutionary” denotes a three-template sweep on this PID. See the later [direct shift-add comparison](SHIFT_ADD_RESULTS.md) for a smaller design on two physical seeds. Neither experiment is part of validator scoring.

At 3.0 ns both implementations met setup and hold. Evolutionary used **1,585.89 µm²** of cells versus **2,292.39 µm²** for Baseline on the same die. Its worst setup path also had more margin. At 1.7 ns the baseline grew to 2,672.24 µm² during timing optimization and **still missed setup** on 16 endpoints (−1.5693 ns total negative slack). Evolutionary met the tighter target with little area change.

These are single-seed OpenROAD Flow Scripts (ORFS) results on **predictive Nangate45 / FreePDK45** at one typical corner. They establish neither silicon performance nor a general conversion from RTLForge's proxy to physical savings.

| Target ns | Final report | Cell µm² | Setup slack ns | Hold slack ns | Critical period ns | Est. mW | Est. pJ/result | Wall s |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 3.0 | [Baseline](physical/baseline-3.0.rpt) | 2292.39 | +0.8513 | +0.1327 | 2.1487 | 1.013 | 3.038 | 60 |
| 3.0 | [Evolutionary](physical/evolutionary-3.0.rpt) | 1585.89 | +1.6556 | +0.1305 | 1.3444 | 0.717 | 2.152 | 59 |
| 1.7 | [Baseline](physical/baseline-1.7.rpt) | 2672.24 | **−0.1262** | +0.1314 | 1.8262 | 2.063 | — | 76 |
| 1.7 | [Evolutionary](physical/evolutionary-1.7.rpt) | 1588.55 | +0.3598 | +0.1298 | 1.3402 | 1.260 | 2.142 | 56 |

All four had **zero final detailed-router DRC errors and zero unconstrained endpoints**. No GDS signoff, independent foundry DRC, LVS, multi-corner analysis or fabrication was performed. The router warned that the platform lacks an antenna diode. Its final antenna checks reported zero violating nets.

## Inputs and coverage

Replayed [the 14 December PID example](TESTNET_PROOF.md#historical-pid-vote) offline from base `e31e172e329133ce58dde7ad552790f0776af32a`. The public seed `block_8662294_netuid_723` at epoch 0 gives `pid_datapath_e0_043b024300`. The local eight-epoch demo starts with FIR and uses different seeds.

Three signed 16-bit inputs feed a signed 16-bit output. The Q4.6 gains (10 bits) are Kp 478, Ki 144, Kd 154. Compute `(478*err + 144*err_integ + 154*(err-err_prev)) >>> 6`, then clamp to [−23354, 27487]. The identical [wrapper](../scripts/physical/top.v) captures inputs on edge n and produces the result on edge n+1, one result per cycle after fill. Each layout has 64 sequential cells.

BaselineSolver reproduced the reference RTL. EvolutionarySolver evaluated all three candidates (35 s cap to avoid truncation) and selected `pid_folded_sklansky` before routing. Generic gates/depth reproduced 1259/65 and 996/45. [Machine-readable results](physical/results.json) include search costs, exact RTL hashes, final pins, constraints and SPEF hashes.

Both original RTLs passed the 80 challenge vectors and [50,000 additional signed triples](../scripts/physical/check.v) against a 32-bit arithmetic reference, alternating full and reduced range. The [direct SAT miter](physical/sat.rpt) timed out at 90 seconds. A separate decomposed check below completed the RTL proof.

### Exact combinational equivalence

**All 16 output bits agree for all 2⁴⁸ binary input triples** on the two hashed RTL files. The [proof run](physical/proof.json) checked both SHA-256 digests against the archived results and compared the bytes with all four route inputs. This is a fixed-design proof using a [small arithmetic checker and Yosys SAT](../scripts/physical/prove.py). Its scope ends at the combinational RTL. The wrapper, technology mapping, routed netlist and X/Z behavior are outside that proof.

1. Elaborate each original module with Yosys `proc -noopt`. Inspect full-width words in its JSON, including the signed 16-bit ports and exact bit replication for sign extension. For Baseline, follow the 32-bit derivative, products and additions to `raw_sum`. For Evolutionary, work backwards from the last 27-bit sum and carry. Check each of eight compressors for XOR parity and the same three inputs in the majority carry shifted left once. For three bits, their count equals parity plus twice majority. Thus each replacement preserves the sum modulo 2²⁷ including carry truncation.
2. Normalize sign-extended words, constant products, shifts and inversions (`~x = -x-1`) with the actual intermediate widths. Both sums reduce to `632*err - 154*err_prev + 144*err_integ` with zero bias modulo their respective widths. Magnitude is at most 930 × 32768 = 30,474,240, below 2²⁶. Both residues therefore represent the same signed integer.
3. Read back the same JSON and expose the checked words as unconstrained inputs. For each design, SAT compares the remaining output logic against signed extension, arithmetic shift by six and the specified clamps. For Evolutionary this includes the prefix adder and checks **every** pair of 27-bit words against their 27-bit modular sum. The original input ports also stay free. Both mismatch queries were unsatisfiable.

After generating RTL, `python scripts/physical/prove.py` runs without Docker. It took 0.129 s locally for both proofs and 0.536 s including eight negative controls. The controls bypass the hash gate. Arithmetic or structural checks rejected changed gain, sign replication, bias and carry shift. SAT found suffix counterexamples for logical right shift, corrupted prefix addition, changed clamp and flipped output LSB. A suffix counterexample can involve unreachable cut inputs. The competition checker verified the folded candidate against its generated formula. The separate argument here covers both original RTL files.

## Measurement details

- [Pinned Linux amd64 image](../scripts/physical/image.txt), OpenROAD 26Q4-3723-ge545fa7c8a, Yosys 0.68+post a5af9d690. NangateOpenCellLibrary_typical.lib at 1.10 V, 25 °C. Two threads, global placement/global routing/detailed routing seeds 42, detailed placement default 1. Each target started from RTL.
- Die 80 × 80 µm, requested core (5,5)–(75,75) µm snapped to 4783.48 µm², placement density 0.55. Fixed [pins](../scripts/physical/pins.tcl) checked against final DEF. Cell area uses finish__design__instance__area__stdcell including registers, clock tree and taps, excluding filler. Die area stays fixed.
- [Constraints](../scripts/physical/clock.sdc) use a single rising clock, input delays 0.20/0.40 ns, output delays −0.05/0.40 ns (min/max), 50 ps input transition, 4 fF output load. Final SDCs matched within each pair. No added clock uncertainty. Critical period is target minus worst setup slack, including skew and setup. The reports also show actual max data arrival including launch-clock insertion.
- Each report combines excerpts of 5_2_route.json and 6_report.json with a fresh [OpenROAD readback](../scripts/physical/audit.tcl) of 6_final.odb, SDC and OpenRCX SPEF using propagated clocks. The collector checks slack and power agreement, check_setup success and zero partially annotated drivers. All unannotated outputs were single-pin nets or unused clock-load outputs per final DEF.
- Vectorless OpenSTA total power includes leakage, clock and wrapper. Inputs use 0.1 transitions/cycle and 0.5 duty. No workload trace or measured switching. Estimated energy assumes continuous correct operation at the target (mW × ns = pJ), conditional on correct physical implementation and timing closure. The failing baseline's power is hypothetical.
- Local Docker on Apple Silicon, concurrent runs. Wall seconds include container startup through final report, excluding image pull, solver, simulations, SAT and separate audit. No paid compute or CI.

## Reproduce from a clean worktree

Use Docker with amd64 support, uv, Icarus 13.0 and host Yosys 0.71+post 5628c13240 for the proxy search and SAT. Physical synthesis uses the pinned container tools. Run from the repository root with normal Python assertions enabled.

```bash
set -e
uv venv --python 3.12.16
uv pip install -r pyproject.toml pytest pytest-asyncio
source .venv/bin/activate
mkdir -p build/physical
python -m scripts.physical.generate build/physical
bash scripts/physical/verify.sh
python scripts/physical/prove.py
docker pull --platform linux/amd64 "$(cat scripts/physical/image.txt)"
for ns in 3.0 1.7; do
  bash scripts/physical/route.sh baseline "$ns"
  bash scripts/physical/route.sh evolutionary "$ns"
  bash scripts/physical/audit.sh "$ns"
done
python scripts/physical/collect.py
python -m pytest -q tests/test_physical_results.py tests/test_challenges_and_solvers.py
```

Compare build/physical/evidence with [archived reports](physical/). Runtime and SPEF metadata can vary. Each route requires a fresh output directory to prevent stale results. To repeat the original unsplit SAT attempt, run `(cd build/physical && yosys -s ../../scripts/physical/proof.ys)`. A timeout exits nonzero and is inconclusive.
