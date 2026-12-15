# What the validator now rejects

**Local evidence only.** This experiment sent no vote. The [14 December PID vote](TESTNET_PROOF.md#historical-pid-vote) and superseded V2 used public samples and older scoring. The [15 December FIR vote](TESTNET_PROOF.md) followed sealed local checks with fresh private samples. The current validator samples behavior. Its decision is neither an equivalence proof nor a payout.

## Testing the circuit that gets scored

At `5570993`, source simulation could pass when synthesis resolved an unknown value differently and discarded required logic. Fable’s fixture mapped to one gate on the PID anchor and all four epoch-100 tasks. Replaying those five cases now rejects every incorrect mapping before scoring. The reference, optimized solver and template sweep passed on all five. Each invalid candidate got zero and was absent from the proposed weights.

The [validator pipeline](../rtlforge/verifier/pipeline.py) runs Icarus on the source first. For each pass it reads one flattened Yosys JSON result once. A [bit-parallel evaluator](../rtlforge/verifier/netlist.py) traverses the same frozen gate sequence used for count and depth. The fingerprint comes from that same validated JSON. One integer per net holds one bit per sample. AND, OR, XOR, NAND, NOR, XNOR, NOT and MUX are the full supported set. Inversions are masked to the sample count. Each output bit must match the trusted challenge model on every public input and the same boundary and private memory image used in simulation. Unsupported gates, unknown bits, incomplete data, a missing functional verdict, a timeout or any discrepancy fail verification. A failed reference aborts the round. Solver-side mapping estimates without a challenge cannot serve as a passing validator result.

[Independent regression checks](../tests/test_mapped_behavior.py) also export mapped Verilog from the same Yosys process **in tests only**. Icarus and the graph evaluator agreed across four families on the reference and single-bit controls covering unassigned state, incomplete case selection and division by zero. On the pinned build, the unassigned and incomplete-case controls disagreed with the expected outputs and failed in all four families. The single-bit division control still matched expected outputs after mapping and passed. This is a behavior check. A different mapping that changes a sampled output fails regardless of the source construct. The check covers sampled two-state behavior of generic gates. It does not establish all-input equivalence, agreement on X/Z semantics, cell-library mapping or post-route correctness.

### Local cost of the extra check

Three signed PID rounds at `5570993` and three with the change used the same public anchor, solver mix and pinned tools, with new private samples each round. All six proposed the same weights for Direct (83.17%), template sweep (14.49%) and optimized (2.34%). The baseline and constant-zero answer got zero. Times below are seconds in run order, excluding server startup and shutdown.

| Measurement | Wall | CPU |
|---|---|---|
| Earlier rounds | 3.386, 3.427, 3.392 | 3.350, 3.391, 3.356 |
| With graph checks | 3.627, 3.430, 3.412 | 3.486, 3.383, 3.375 |
| Graph evaluation alone, summed per round | 0.00688, 0.00597, 0.00638 | 0.00663, 0.00600, 0.00637 |

Median round time rose by **38 ms wall and 27 ms CPU**. The five graph evaluations per round consumed **6.4 ms median wall and CPU** including packing. These cover the validator reference and four passing submissions. The constant-zero answer failed source simulation. The remaining difference includes normal host variation, so the full median difference cannot be attributed to evaluation alone. The [round harness](../experiments/competition/hardened.py) measures wall time and process plus waited-for child CPU. For the last row we timed each call to `netlist._check_samples` with the same [measure helper](../experiments/competition/bench.py). Telemetry includes this work in synthesis time.

## Earlier flat-graph recheck at `5570993`

At `2cd369b`, an extra module could make a long circuit look one gate deep. We reproduced that failure on the anchor and the four epoch-100 cases. The anchor baseline appeared to cost 1,447.85 instead of 13,534.25. The current verifier accepts a single top with no synthesis attributes. It checks the flattened Yosys output against the public interface and independently traverses the mapped gate graph. Count, depth and fingerprint now come from that same graph. [Regression tests](../tests/test_flat_measurement.py) reject the wrapper, hierarchy-preserving and opaque variants across all four families. The rejected entries receive zero credit and cannot create a weight proposal.

All **120 archived mappings** matched the previous gate count, depth, cost and fingerprint on the pinned host. The signed localhost repeat took **3.373 wall seconds and 3.346 CPU seconds**. Its payload, the five PID comparisons and the CRC weight replays matched the earlier record below. The 0.029 s difference between two rounds is a single observation, too little to isolate validation overhead. Only supported flat combinational designs are in scope. A structurally valid graph cannot establish functional equivalence.

The current evaluator also passed all 120 archived mappings with unchanged metrics. To replay the mapped checks separately from source simulation, run the following from the repository root on the pinned build.

```bash
python - <<'PY'
import json
from experiments.competition.bench import ROOT, cases, design
from rtlforge.challenges.private import validation_challenge
from rtlforge.verifier import run_yosys_synth

tasks = {c.public_spec.challenge_id: validation_challenge(c) for c in cases()}
rows = (ROOT / "results.jsonl").read_text().splitlines()
assert len(rows) == 120
for row in map(json.loads, rows):
    c = tasks[row["case"]]
    s = c.public_spec
    v = run_yosys_synth(design(c, row["strategy"]), s.module_name, challenge=c)
    assert v.ok and v.mapped_checked and [v.gate_count, v.logic_depth, v.ppa_cost, v.structural_hash] == [
        row[k] for k in ("gates", "depth", "cost", "fingerprint")
    ]
PY
```

## Earlier signed localhost round at `2cd369b`

On `pid_datapath_e0_043b024300`, one validator queried five local FastAPI miners sequentially over signed HTTP. They ran under one operator with development identities. The new [validator path](../rtlforge/validator/validator.py) checked the reference and all five candidates on the same 4,316 vectors. Fable’s [review design](../scripts/shift_add/direct.v) earned the highest proposed weight with no template or proof gate. See the [record](../experiments/competition/hardened.json) for the full-precision proposal and measured times.

| Local solver | Proxy cost | Round share | Simulation ms | Synthesis ms |
|---|---:|---:|---:|---:|
| Fable direct | 6816.20 | 83.17% | 48.48 | 148.09 |
| Template sweep | 7719.00 | 14.49% | 1061.53 | 250.83 |
| Optimized | 8654.10 | 2.34% | 267.49 | 203.75 |
| Behavioral baseline | 13534.25 | 0 | 23.51 | 221.88 |
| Constant zero | Failed simulation | 0 | 20.43 | skipped |

Round time was 3.344 wall seconds and 3.316 CPU seconds including search, baseline check, requests and scoring, excluding server startup and shutdown. This is one measurement. The [routing study](SHIFT_ADD_RESULTS.md) checked this specific direct RTL separately. The validator has no access to those results.

## What changed and what remains

- **Predictable cases.** Fable’s review fixture memorized the old public PID tests. It passed those checks with cost 952.85. It failed the new simulation before synthesis. The public regression test builds a benign lookup table covering the old vectors and the extra predictable boundaries. Fresh samples reject it. The optimized review fixture and private samples are excluded from the repository.
- **Fresh checks.** The [generator](../rtlforge/challenges/private.py) keeps the public regression vectors and adds deterministic boundaries plus 4,096 OS-random cases per round. It exercises FIR lane extrema, MAC wrap and activation, CRC single bits, and PID signed extremes and clamp neighborhoods. Half the fresh PID draws use reduced range. The validator creates one memory image per round. Each simulation reads it in a private temporary directory and rejects unknown data. Only public specs go in requests. No sample values, private seed or simulator transcript go in telemetry. Public seeds reproduce tasks, never the secret sample set.
- **Strict improvement.** Missing or failed reference evidence aborts the epoch. Failures and costs outside the finite interval (0, reference) receive zero. The three cheapest distinct improving costs have multipliers 1, 1/4 and 1/16 on fractional savings raised to 2.5. Split a tier across fingerprints and then equally among claims per fingerprint. Normalize across all paid claims. A close second still faces a sharp discount. Ranks below three get nothing. This is a policy choice, without empirical calibration to miner economics.
- **No eligible design.** The dashboard clears stale moving averages for missing or unpaid entries. Chain proposals use current-round weights only. Empty, inconsistent or invalid proposals are skipped, including the commit fallback. Skipping cannot erase an earlier chain vote. Chain minimum-weight and rounding constraints have not been exercised with this policy.

The [CRC 100 replay](../experiments/competition/hardened.py) holds [historical costs, hashes and sampled verdicts](../experiments/competition/incentives.json) fixed. Each entry below is the combined share of other identities against one honest design.

| Other identities | Previous | Current |
|---|---:|---:|
| One inferior design | 48.48% | 17.59% |
| Four claims to that design | 48.48% | 17.59% |
| Two hashes at that same cost | 65.30% | 17.59% |
| Four distinct inferior designs | 78.46% | 22.16% |
| One copy of honest design, received first / last | 100% / 0% | 50% / 50% |
| Constant zero | 0% | 0% |
| Rare error that passed old simulation, cost 299.60 vs reference 198.80 | 13.34% | 0% |

The rare error loses on cost. A cheap rare error could still win. A single wrong input among 2⁴⁸ will almost always evade random sampling. Independent validators may disagree. Next test a general counterexample challenge and isolated execution before accepting hostile workloads. Static filtering, timeouts and temporary directories do not sandbox EDA binaries.

Identity splitting remains profitable in weight terms in some cases. With an honest cheapest design, **strictly worse costs together receive at most 5/21 ≈ 23.81%** of current floating-point weight because (1/4 + 1/16) / (1 + 1/4 + 1/16) = 5/21. Equal-cost competitors and copies are outside that bound. Four copies of the sole winning hash can take 80% from its author. In this pull model, copying a private answer requires a leak. Independently running the same public solver is enough to collide. A fingerprint cannot assign ownership. A leading operator can also occupy the next two tiers with slightly worse variants and exclude other runners-up. Test binding commitments before reveal and consider identity costs before real payouts. The [proof-gated best-only experiment](COMPETITION_RESULTS.md) is excluded.

## Runtime and reproduction

Five alternating paired trials compiled and simulated behavioral, optimized and folded PID RTL sequentially, excluding synthesis, search and HTTP. Wall median / maximum rose from **0.079 / 0.081 s** for 80 public vectors to **1.345 / 1.351 s** including generation and the full checks. Median overhead was **1.266 s** for three designs, about 17× the original duration. Generation alone took 6.7 ms median. Aggregate CPU across five trials rose from 0.382 to 6.717 s including waited-for children. Full simulation varies substantially with circuit structure. The eight-round demo also checked all four families. All 24 honest submissions passed, all eight baseline entries earned zero, three copies shared credit and five invalid entries earned zero.

Run from the integration root with [dependency pins](../experiments/competition/constraints.txt) and the native tools below. The harness writes only aggregate results to stdout. It opens localhost servers. Timings vary and fresh samples intentionally differ.

```bash
python -m pytest -q tests experiments
ruff check .
python -m experiments.competition.hardened > /tmp/rtlforge-local-checks.json
python scripts/run_demo_epoch.py --epochs 8 --telemetry-out /tmp/rtlforge-demo-checks.json
```

Validators must share a pinned toolchain. The recorded environment is macOS arm64, Python 3.12.16, Yosys 0.71+post git 5628c13240f670b97aaaca3d47940c4afb8ff572, bundled ABC 1.01 and Icarus/VVP 13.0. These executable SHA-256 values identify this run. They do not freeze every library or provide a portable container. [Linux measurements](DISTRIBUTED_RESULTS.md) show different gate counts, depths and weights.

| Tool | SHA-256 |
|---|---|
| yosys | `7ea50dc9192c02f22c755fcaf0f8ab21737fb37f3f7f34a526edd3176497a1aa` |
| yosys-abc | `ccf835d548f6ffb8e6ff9b62ad4d31e6fdc1bb37b9143e31e1299b0fb95d7ccc` |
| iverilog | `f096dc24502eee84794f504c0d9f138e8a0af66bed6224648fdac18f92998714` |
| vvp | `8f78af004c84b691f62f8675f986eac8d4e36d69c1c04a2252938c5710b56b97` |
