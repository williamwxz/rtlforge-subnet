# RTLForge on two upstream Ethernet blocks

**Restructuring CRC logic saved area against upstream. Search added little over a tuned implementation.** On both layout seeds, RTLForge Search used 9.2–9.6% less post-route cell area on the generator and 3.6–3.8% less on the checker than Stock. Against Tuned, Search saved only 0.06–0.18% on the generator and **used 0.28–0.46% more** on the checker. These comparisons use each baseline's area at the same seed. The die size stayed fixed.

## Frozen comparison

The [plan](../experiments/ethernet/PLAN.md) and [source digests](../experiments/ethernet/SHA256SUMS) were frozen in `fece9a6` before scoring, starting from RTLForge `fa10f5c09d198b7b94fe36bd45b0f2a1a9709f8b`. The three MIT-licensed files from [Alex Forencich's verilog-ethernet](https://github.com/alexforencich/verilog-ethernet/tree/77320a9471d19c7dd383914bc049e02d9f4f1ffb/rtl) retain their notices and original bytes.

* [axis_eth_fcs](../experiments/ethernet/upstream/axis_eth_fcs.v) runs with 32-bit AXI Stream data and four keep bits. The generator computes four possible CRC updates for 1–4 valid bytes. It can accept a beat every cycle.
* [axis_eth_fcs_check](../experiments/ethernet/upstream/axis_eth_fcs_check.v) uses its native 8-bit interface, checks the received FCS, removes four bytes and handles backpressure. Its CRC update consumes one byte.
* Stock links the unmodified [lfsr](../experiments/ethernet/upstream/lfsr.v) with upstream AUTO settings. Tuned uses RTLForge OptimizedSolver's deterministic depth-two Paar common-subexpression elimination and balanced XOR trees. Search uses EvolutionarySolver's four CRC templates at each prefix width with mutation base zero. It selects the lowest Yosys generic gate/depth proxy before layout. The depth-three candidate won all four selections. Both alternatives use identical bit-reversal wiring for the reflected Ethernet CRC-32 (polynomial 0x04C11DB7).

Only the CRC dependency changes. The same complete upstream consumers and wiring-only wrappers go through synthesis and routing, including their registers, stream control and error logic. The adapters specialize the connected state outputs in these consumers. Both leave LFSR data_out disconnected, so the adapters tie it to zero. They cannot replace an arbitrary general-purpose LFSR. No latency, state width, frame precision or handshake changes were introduced.

## All runs

Each row is a separate implementation at 1.5 ns. Cell area includes registers, taps, buffers and clock tree, excluding filler. Slack is worst post-route slack. Power is a vectorless estimate. [Machine-readable evidence](../experiments/ethernet/results.json) includes all search scores, digests, times and violations. [Readbacks](../experiments/ethernet/readback.rpt) give critical endpoints and independent STA and power excerpts.

| Block | Seed | Variant | Cells µm² | Setup ns | Hold ns | Est. mW | Wall s |
|---|---:|---|---:|---:|---:|---:|---:|
| Generator | 42 | Stock | 1831.14 | 0.4924 | 0.1072 | 1.9497 | 73 |
| Generator | 42 | Tuned | 1663.83 | 0.5209 | 0.1077 | 1.8165 | 61 |
| Generator | 42 | Search | 1662.77 | 0.5350 | 0.1084 | 1.8278 | 72 |
| Generator | 43 | Stock | 1832.74 | 0.4948 | 0.1074 | 1.9682 | 74 |
| Generator | 43 | Tuned | 1660.37 | 0.5102 | 0.1074 | 1.8193 | 60 |
| Generator | 43 | Search | 1657.45 | 0.5191 | 0.1079 | 1.8115 | 60 |
| Checker | 42 | Stock | 1091.66 | 0.6139 | 0.1038 | 1.1148 | 65 |
| Checker | 42 | Tuned | 1046.71 | 0.6143 | 0.1043 | 1.0687 | 53 |
| Checker | 42 | Search | 1049.64 | 0.6192 | 0.1037 | 1.0650 | 56 |
| Checker | 43 | Stock | 1090.33 | 0.5413 | 0.1032 | 1.1170 | 66 |
| Checker | 43 | Tuned | 1046.44 | 0.6139 | 0.1028 | 1.0645 | 54 |
| Checker | 43 | Search | 1051.23 | 0.6114 | 0.1034 | 1.0675 | 55 |

All twelve runs met timing, with zero unconstrained endpoints, detailed-router DRC errors, antenna violations, max slew or capacitance violations. Each generator kept 65 sequential cells and each checker 96. The generator's worst setup paths start at data inputs. The checker's worst paths start at stream valid, so its timing change cannot be attributed solely to the CRC. Search improved generator setup slack over Tuned by 9–14 ps. It gained 5 ps on checker seed 42 and lost 3 ps on seed 43.

Estimated power fell relative to Stock by 6.3–8.0% for the generator and 4.4–4.5% for the checker. Relative to Tuned, Search used 0.62% more generator power at seed 42 and 0.43% less at seed 43. Checker power moved the other way, 0.35% lower then 0.28% higher. These small reversals give no consistent advantage. Using the simpler Tuned implementation is a reasonable starting point here.

## Correctness and limits

The [proof harness](../experiments/ethernet/proof.py) elaborates each actual LFSR implementation at 8, 16, 24 and 32 data bits. It compares affine GF(2) coefficient vectors including the constant term for all 128 connected output bits. The three matrices matched exactly. An independent test reconstructs the matrix from zlib basis inputs. Breaking state reversal, breaking data reversal and inverting the first width's output changed 128, 127 and 32 rows respectively. Each mutation failed equivalence. The proof covers every binary incoming CRC state and data word at each width. With the same starting state and unchanged consumer RTL, equal next-state functions preserve behavior cycle by cycle. This argument trusts Yosys elaboration and the affine checker. It excludes X/Z behavior, ASIC power-up semantics, mapped or routed netlist equivalence and full protocol verification.

[Icarus replay](../experiments/ethernet/sim.py) compared every exposed output each cycle against Stock and checked FCS or error flags against Python zlib. Each module received 65 deterministic payloads (lengths 1 through 64 and 1500 bytes, seed 42) with input gaps. The generator matched over 1,033 cycles. The checker matched over 5,343 cycles including 1,009 stalls and 32 deliberately corrupted frames. User input was held low. This is sampled stream coverage. Both modules share the same polynomial and upstream project, so these results provide limited evidence of generalization.

## Tools, constraints and cost

* Local Apple Silicon Docker, Linux amd64 [ORFS image by digest](../scripts/physical/image.txt), Yosys 0.68+post a5af9d690 with Slang and OpenROAD 26Q4-3723-ge545fa7c8a. Preliminary default-frontend runs were stopped during slow upstream constant-function elaboration. Every reported run used Slang, including the matrix checks. Host proxy search used Yosys 0.71+post 5628c13240. Simulation used Icarus 13.0.
* Predictive Nangate45 typical library at 1.10 V, 25 °C, two threads. Seeds 42 and 43 set global placement, global routing and detailed routing together. The [floorplan](../scripts/physical/config.mk) uses an 80 × 80 µm die with requested core (5,5)–(75,75) µm and density 0.55. [Pins](../experiments/ethernet/pins.tcl) are fixed by sorted name. Within each block the final DEF pin sections and SDC hashes matched. [IO constraints](../scripts/physical/clock.sdc) specify input delays 0.20/0.40 ns, output delays −0.05/0.40 ns, 50 ps input transition, 4 fF loads and no added uncertainty.
* The [collector](../experiments/ethernet/collect.py) compares final ORFS metrics against a fresh read of 6_final.odb, final SDC and OpenRCX SPEF with propagated clocks. Unannotated drivers were confined to single-pin nets and unused clock-load outputs. No partially annotated drivers remained. The platform lacks an antenna diode. No independent foundry checks, commercial comparison, silicon measurements or multi-corner signoff were performed.
* Vectorless power includes leakage and clock power with 0.1 input transitions per cycle and 50% duty. Power was never measured on a device. No workload trace was used. Frame lengths and stalls vary, so no energy per packet is inferred.
* The four Tuned cores took 0.065 s total to generate. Search took 2.419 s including sixteen proxy syntheses. Each physical run took 53–74 s from container launch to final report, summing to 749 s with four groups running concurrently. This excludes the preliminary frontend trials, proof, simulation and fresh readback. No paid resources.

## Reproduce

From a clean checkout with the host tools above, Docker amd64 support and uv, run in Bash with Python assertions enabled. The two loops below run serially to limit local resource usage. Runs require fresh output directories.

```bash
set -e
uv venv --python 3.12.16
uv pip install -r pyproject.toml pytest pytest-asyncio
source .venv/bin/activate
docker pull --platform linux/amd64 "$(cat scripts/physical/image.txt)"
python -m experiments.ethernet.generate
python -m experiments.ethernet.sim
python -m experiments.ethernet.proof
for block in generator checker; do
  for seed in 42 43; do
    bash experiments/ethernet/route.sh "$block" "$seed"
  done
done
python -m experiments.ethernet.collect
python -m pytest -q experiments/ethernet/test_ethernet.py
```

Compare `build/ethernet/results.json` and `readback.rpt` there against the archived pair. Runtime, SPEF metadata and tool-dependent results may vary. The tests audit the archived evidence without requiring Docker. The generation, simulation and matrix checks were each replayed, reproducing the same hashes, scores and negative controls.
