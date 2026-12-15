# RTLForge competition experiment

**Historical experiment at `2954ca9`.** The portfolio and competition searched the same four designs by construction. The 16 held-out tasks compare stopping early with checking every candidate. CPU per improvement is dominated by the one-second SAT cap. The experimental proof-gated best-only rule **would pay a higher-cost design on 8 of 16 tasks** than the cheapest simulation pass and is **not proposed for deployment**. The [local validator](VALIDATOR_HARDENING.md) uses separate sampled checks and a three-tier policy.

**Result on 16 held-out tasks.** Both selectors found the same lowest-cost certified designs. Both beat the stock reference on 11 tasks, tied on four and lost on one. The centralized selector spent **7.17 CPU seconds per improvement**, compared with **11.98** for competition, by stopping verification earlier. The tested single search returned seven improvements, one loss and eight unresolved tasks. Proof coverage strongly affects this comparison. These results do not establish an advantage for decentralization.

**Incentive finding.** A group entering four distinct, correct but inferior circuits increased its aggregate weight from 48.48% for one entry to 78.46% for four. Copies with the same fingerprint did not increase it. One incorrect circuit passed the sampled tests. The proof-gated policy below was an offline control.

Local experiment on 14 December 2026 Pacific. Base [e31e172](https://github.com/williamwxz/rtlforge-subnet/commit/e31e172e329133ce58dde7ad552790f0776af32a) passed [CI](https://github.com/williamwxz/rtlforge-subnet/actions/runs/49434780106). The [Track 1 rubric](https://www.hackquest.io/hackathons/2026-Bittensor-Global-Hackathon) assigns 30% to incentives and 25% to execution. This study runs the base verifier and scorer offline. It changes neither the deployed code nor any chain state. All strategies ran on one machine.

## Inputs and comparison

[Exact specifications](../experiments/competition/cases.json) include seeds, interfaces, widths and arithmetic parameters. The separate demo anchor uses epoch 0 and seed `block_8662294_netuid_723`. Its ID is `pid_datapath_e0_043b024300`. For three signed 16-bit inputs, compute `478*err + 144*err_integ + 154*(err-err_prev)`, shift right arithmetically by six and saturate to [−23354, 27487]. Gains are 10 bits. All circuits have zero cycles of latency.

The held-out set uses seed `rtlforge:heldout:v1` and epochs 100–103 for **each** family. The harness froze the 16 generated specifications before running the sweep. These tasks were outside the demo. They are public, deterministic and from the same generators, with no blind third-party holdout. No archived winning RTL was loaded. The experiment uses pre-existing optimizer code and knows the demo result. Secondary proof methods were developed after seeing SAT timeouts.

| Arm | Candidate generation and selection |
| --- | --- |
| Stock | Generated behavioral reference, stock Yosys synthesis and ABC. One mapping, no design search. The reference is from this repo, not a separately published human implementation. |
| Single optimizer | One process gets all four search slots. It sweeps the repo’s evolutionary generator with both prefix adders crossed with both family options, including the fourth combination beyond the default three for arithmetic tasks. CRC uses all four shipped depth/seed variants. |
| Centralized portfolio | Four slots in one process. Two prefix variants (`ev0`, `ev1`), the independent algorithm in the repo’s `OptimizedSolver` (`opt`), and a direct expression generator (`word`). Sort by mapped cost, check the cheapest first, and retry until one is certified or the slate is exhausted. |
| Competition | Same four candidates as the portfolio, one per synthetic UID. Evaluate all in fixed order, mark uncertified submissions ineligible and replay the base round scorer. Select the highest weight. No network, private inputs or independent operators. |
| AI control | [One-shot Verilog](../experiments/competition/oneshot.v) written by this Codex session from the public PID formula before inspecting the evolutionary generator in this task. It factors out two and uses a signed 25-bit intermediate. Prior demo context was known. No winner source was supplied as a prompt, no feedback iteration or separate model call. This is a same-session control with limited independence. Generation time and model compute were unavailable. Excluded from held-out totals. |

The [runner](../experiments/competition/bench.py) gives every candidate the same top-level interface, simulation tests, mapping and cost function. The historical EDA script at `2954ca9` normalized layout and used `rename -hide`, `synth -top`, `abc -g AND,OR,XOR,NAND,NOR,XNOR,MUX`, `opt_clean`, `stat` and `ltp`. The [current verifier](VALIDATOR_HARDENING.md) measures a single checked graph instead. No library, target frequency or physical constraints. Cost is **generic gates × (1 + 0.15 × longest logic depth)**. A logic level is a circuit timing proxy. Wall seconds measure host execution. Neither reports chip timing, physical area or power.

## Fable’s alternative PID design

“Evolutionary” is the solver’s historical name. On PID it tries up to three fixed templates under a time limit. Fable proposed a simpler signed-power-of-two expression during review. It folds the derivative and leaves adder selection to synthesis. We regenerated the five review files byte for byte and repeated the comparison with the same mapping settings and [fresh sampled checks](../experiments/competition/hardened.json). The [generator](../experiments/competition/hardened.py) uses the repository’s signed-digit helper. Run `python -m experiments.competition.hardened` from the integration checkout. The final column compares direct with the folded Sklansky template, ev0. Lower is better.

| PID epoch | Stock | Optimized | ev0 | Direct | Change |
|---|---:|---:|---:|---:|---:|
| 0 | 13534.25 | 8654.10 | 7719.00 | 6816.20 | −11.7% |
| 100 | 11555.50 | 7534.80 | 6650.00 | 6455.75 | −2.9% |
| 101 | 10961.00 | 5707.60 | 5138.90 | 4522.15 | −12.0% |
| 102 | 18049.25 | 13100.50 | 11472.90 | 10466.80 | −8.8% |
| 103 | 23116.20 | 12775.45 | 10079.85 | 10772.40 | +6.9% |

Direct won four of five comparisons despite greater depth in every case. This outside approach was developed after seeing results, with no independent miner, blind evaluation or matched development budget. It illustrates the value of trying another design. A centralized engineer could also run it. Only the [anchor comparison](SHIFT_ADD_RESULTS.md) has all-input combinational RTL proof and matched routes here. The other four are sampled results. This follow-up is separate from the original cost tables.

## Which designs survived?

The four extra wins and four ties for the portfolio depend on checker coverage of the `word` design on FIR and MAC. The comparison confounds proof coverage with solver quality. Each cell below is the best certified proxy cost. A dash means none was established in budget. Ties and regressions are kept even though a buyer could fall back to stock.

| Family and epoch | Stock | Single | Portfolio and competition |
| --- | ---: | ---: | ---: |
| FIR 100 | 25135.60 | — | 20143.20 |
| FIR 101 | 36742.20 | — | 22769.60 |
| FIR 102 | 20748.00 | — | 13430.00 |
| FIR 103 | 18916.25 | — | 13184.85 |
| MAC 100 | 6421.90 | — | 6421.90 |
| MAC 101 | 27748.80 | — | 27748.80 |
| MAC 102 | 22550.60 | — | 22550.60 |
| MAC 103 | 39565.65 | — | 39565.65 |
| CRC 100 | 198.80 | 143.50 | 141.75 |
| CRC 101 | 102.50 | 81.60 | 82.25 |
| CRC 102 | 19.50 | 23.20 | 23.20 |
| CRC 103 | 294.00 | 148.75 | 148.75 |
| PID 100 | 11555.50 | 6650.00 | 6650.00 |
| PID 101 | 10961.00 | 5138.90 | 5138.90 |
| PID 102 | 18049.25 | 11472.90 | 11472.90 |
| PID 103 | 23116.20 | 10079.85 | 10079.85 |

Among the eight tasks where both searches returned certified answers, each search won once and six tied. The portfolio’s four extra wins came from FIR pairing that the specialized proof checker could handle. On FIR 100 the single optimizer reached 11374.65 in simulation but timed out in formal verification. There is no basis for claiming the certified 20143.20 implementation was physically better. CRC 102 illustrates a genuine loss. Stock used only 15 gates and two levels, while every challenger used 16 gates and three levels.

### Circuit tradeoffs

The [report](../experiments/competition/report.py) lists all certified designs that no other certified candidate beats on both gate count and depth, allowing equality on one axis. Example tradeoffs follow.

| Task | Smaller circuit, gates / depth / cost | Shallower circuit, gates / depth / cost |
| --- | --- | --- |
| Demo PID | Folded derivative, Sklansky 996 / 45 / 7719 | Folded derivative, Kogge–Stone 1025 / 44 / 7790 |
| FIR 100 | Paired symmetric taps 1848 / 66 / 20143.20 | Stock 2632 / 57 / 25135.60 |
| CRC 100 | Stock 71 / 12 / 198.80 | Shared XOR terms 81 / 5 / 141.75 |
| CRC 101 | ev1 47 / 5 / 82.25 | ev2 51 / 4 / 81.60 |

The demo reference reproduced 1259 gates, depth 65 and cost 13534.25. Folding the derivative into coefficients (632, −154, 144), reducing signed shifts with carry-save adders and finishing with a prefix adder reproduced the 43.0% improvement. The AI control measured 1079 / 57 / 10304.45, passed sampled tests and timed out in SAT. It is excluded from the frontier. No claim of exhaustive correctness for that control.

## Cost of obtaining a certified answer

[Raw records](../experiments/competition/results.jsonl) store one run per distinct case and strategy, including RTL SHA-256, fingerprint, measured times and outcomes. Shared trials are replayed and charged separately to every arm. Timings are sums of sequential stages, with no assumed parallel speedup. Each search has four mapping attempts, up to three wall seconds apiece, and the same **20 CPU-second total deadline per task** in replay, including reference checking, search, verification and proof. All completed under this ceiling. There is no redistribution of unused slots or extra proposal after a timeout. Single and portfolio have equal ceilings, different actual spend. A repeated mapping that produces identical logic still costs a slot.

The table separates per-case wall seconds (median / nearest-rank p95, here the maximum of 16) from aggregate CPU seconds across all 16. Search includes candidate generation and one Yosys mapping per trial. Verification reruns mapping plus the base checks and extra vectors. Proof includes timeouts and secondary checks. CPU per win includes **5.48** additional CPU seconds per arm to check the common stock references. All attempts, even those on lost or unresolved tasks, count. A useful result requires certification and strictly lower cost than stock.

| Policy | Win / tie / loss / unresolved | Solve wall | Check + proof wall | Checks | Search CPU | Verify CPU | Proof CPU | CPU / win |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Stock calibration | 0 / 16 / 0 / 0 | 0.320 / 0.586 | 0.353 / 0.654 | 16 | 5.07 | 5.48 | 0.27 | — |
| Single, one output | 7 / 0 / 1 / 8 | 1.366 / 2.710 | 1.625 / 2.744 | 16 | 21.59 | 5.56 | 21.09 | 7.67 |
| Single, retry | 7 / 0 / 1 / 8 | 1.366 / 2.710 | 4.023 / 10.512 | 40 | 21.59 | 17.32 | 55.87 | 14.32 |
| Portfolio, one output | 7 / 0 / 1 / 8 | 1.223 / 2.636 | 1.931 / 2.744 | 16 | 20.37 | 5.51 | 22.98 | 7.76 |
| Portfolio, retry | 11 / 4 / 1 / 0 | 1.223 / 2.636 | 2.650 / 8.484 | 33 | 20.37 | 11.97 | 41.03 | 7.17 |
| Competition, verify all | 11 / 4 / 1 / 0 | 1.223 / 2.636 | 7.323 / 9.264 | 64 | 20.37 | 22.99 | 82.96 | 11.98 |

Timeouts consumed **131.83 of 132.68 SAT CPU seconds** over the unique attempts. Proof accounted for 52–63% of the retry and verify-all bills. Changing the cap changes the CPU comparison. Centralized verification of all four matched the competitive cost and selections. Savings came from early stopping. With an eight-CPU-second deadline, single and portfolio retry each delivered seven improvements and one loss. Portfolio retry also delivered four ties, while competition delivered one tie. The remaining checks missed the tighter deadline. This is a prefix replay of recorded timings, not a live scheduler benchmark.

The 120 unique trials including the anchor consumed 37.65 search, 42.57 verification, 132.68 SAT and 0.79 secondary CPU seconds, about 214 CPU seconds total. The incentive fixtures took another 1.00 CPU second. Measurements include Python and waited-for child user and system time. They exclude startup, shared test construction, record I/O, reporting, scorer replay overhead, development runs and tests. No paid resources or model APIs. No monetary, energy or network-cost estimate.

## Exactness and failure policy

The supplemental checker dispatches by strategy name and recognizes particular source forms, including the house PID template. That favors familiar implementations. In the same four-candidate slate, all four FIR and four MAC certified winners cost more than the cheapest passing simulation. Every MAC winner merely tied stock. A sampled pass alone cannot establish that the cheaper answer is correct. An unfamiliar design may also be correct and unsupported.

All 120 sweep attempts passed the repository vectors and additional comparisons with the behavioral reference. Signed extrema, zero, ±1, packed extreme lanes, full-width bias wrap, clamp neighbors and PID shift/saturation boundaries supplement the generated tests. MAC wraps at accumulator width before post-ops. No truncating ports, changes to signedness, added state or extra cycles are allowed.

The harness compares Yosys port shapes, rejects state and builds an unconstrained combinational SAT miter. Only explicit success counts. Per-process budgets are 3 seconds each for compile, simulation and synthesis, one solver second for SAT with a four-second wall watchdog. Yosys can exceed the nominal solver second. Of 120 attempts, **32 direct SAT successes, 88 SAT timeouts**. These counts include 17 reference self-checks. A timeout alone never earns credit.

[Supplemental checks](../experiments/competition/certify.py) independently established 27 additional results. **61 remained unresolved**. These are narrow checks for trusted generator forms and two-state inputs. They do not certify the tools, mapped silicon or arbitrary untrusted programs.

- **13 CRC** comparisons propagate exact GF(2) coefficient masks through XOR, NOT and multiplexers whose two branches differ by a constant.
- **4 word-level FIR** comparisons derive each input bit’s coefficient modulo the output width from Yosys add and constant-multiply cells. Narrow intermediates are excluded.
- **10 folded PID** comparisons check signed coefficients, complement bias, sufficient signed range and exact 3:2 compressor identities. Each term is consumed once modulo the accumulator width. Yosys proves the remaining prefix adder, arithmetic shift and saturation against the formula for all final addend pairs. This checks the candidate against the checker’s formula. It does not verify the reference RTL against that formula. The separate anchor proof checks both sides.

Proof availability favors recognizable structures. With direct SAT alone, portfolio retry yielded just one win, four ties, one loss and ten unresolved. Single retry yielded one win, one loss and fourteen unresolved. Adding proof methods after observing timeouts makes this exploratory. Repeat on unseen cases with frozen checkers before generalizing.

## Can more identities earn more?

[Offline scorer replay](../experiments/competition/incentives.py) uses the base scoring and EMA functions with synthetic IDs and real RTL on CRC 100. [Evidence](../experiments/competition/incentives.json) records receipt order, costs, fingerprints, checks and weights. UID 0 here is the honest 141.75-cost design. Other UIDs are pooled for the comparison. These are **vote weights**, with no token payout or validator consensus experiment.

| Other entries | Historical combined round weight | Proof-gated best-only rule |
| --- | ---: | ---: |
| One valid design costing 145.25 | 48.476% | 0% |
| Same design under four UIDs | 48.476% | 0% |
| Two different hashes at 145.25 | 65.30% | 0% |
| Four distinct designs costing 143.50–155.75 | 78.46% | 0% |
| Renamed copy arriving later | 0% | 0% |
| Renamed copy received first | 100% | 100% |
| Constant-zero answer | 0% | 0% |
| Incorrect on one unsampled input | 13.34% | 0% |

One operator splitting entries and four cooperating operators pooling weights have the same arithmetic. Ownership is assumed, not detected. Small changes can produce cheap variants. Profitability was not measured. The historical duplicate filter stops exact multiplication of identical hashes but cannot identify the original author. Receipt order is sensitive to sequential polling. After a valid first round followed by an invalid answer, that UID retained 19.10% normalized EMA despite zero new credit.

**Rejected deployment proposal.** This experimental policy gave the round to the cheapest recognized proof, breaking cost ties by hash. Best-only without proof still gave the sole rare-error answer 100%. Proof-gated best-only removed the measured gain from flooding with worse designs. It concentrates rewards, allows tie grinding, can discourage near winners and leaves first-arriving copies unresolved. Test simultaneous commitments and delayed reveal separately before trusting attribution. No deployed rule changed.

## Reproduce

For the historical commands below use a detached checkout of `2954ca9` at the repository root. Current code adds private vectors and retains the old arithmetic only for offline report replay. The measured host was macOS arm64 with Python 3.12.16, Homebrew Yosys 0.71+post (git 5628c13240f670b97aaaca3d47940c4afb8ff572), bundled ABC 1.01 and Icarus/VVP 13.0. [Direct dependency pins](../experiments/competition/constraints.txt) record this environment. The commands use a temporary environment and fresh output paths. Native EDA tools must already be on PATH. The runner uses temporary directories and trusted local inputs. Versions, load and timeout boundaries can change measurements.

```bash
work=$(mktemp -d)
uv venv --python 3.12.16 "$work/venv"
source "$work/venv/bin/activate"
uv pip install -c experiments/competition/constraints.txt -e '.[dev]'
python -m pytest -q experiments/competition
python -m experiments.competition.report experiments/competition/results.jsonl
python -m experiments.competition.bench "$work/trials.jsonl"
python -m experiments.competition.certify < "$work/trials.jsonl" > "$work/results.jsonl"
python -m experiments.competition.report "$work/results.jsonl"
python -m experiments.competition.incentives > "$work/incentives.json"
```

The tests regenerate all RTL hashes and exercise incorrect width, added state, forced timeout, coefficient errors, saturation errors, CRC errors and duplicate timing. The incentive snapshot test expects the recorded toolchain. The benchmark uses no wallets, network calls or chain transactions.
