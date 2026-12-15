# Can a warm solver cut the cost of a useful answer?

**On this Mac, scheduling fewer checks beat the old broadcast. Moving the same search into separate processes showed no reliable advantage over parallel central execution.** For 16 warm requests, median latency dropped 86.0% versus broadcast and CPU per accepted answer fell 37.8%. Warm p95 **increased** 43.9%. On the same warm cases the central control was within 1% on median, total time and CPU. The practical choice for a single operator is central execution. An open network would have to bring better or more diverse solutions to justify its overhead.

**Two limits from Fable’s review of `5773e02` matter for interpreting this result.** Each warm or cold p95 below is the maximum of just 16 observations, set by the same MAC 11 task. The experimental ledger is order-dependent. IPC lane 0 received all 11.37 credits across 32 requests. Lane 1 made eight checks and received zero. The validator assigned the templates and their order, so this measures routing priority, not independent miner skill. Broadcast paid the first lane 9.98 versus 1.28 even though the sweep produced a cheaper answer on six of eight tasks. The [follow-up](PRUNING_RESULTS.md) tests Fable’s pruning suggestion separately.

### Did it reach 50% lower latency and 30% less CPU?

All three primary arms returned a sampled improvement on 32/32 requests and reached the stricter target on 28/32. Times below are seconds. CPU per target includes the cost of every miss. Every row has 16 observations, 14 hits.

| Mode | Median | p95 | Sum wall | Sum CPU | CPU / accepted | CPU / target |
|---|---:|---:|---:|---:|---:|---:|
| Cold broadcast | 3.090 | 4.594 | 44.53 | 47.97 | 2.998 | 3.426 |
| Cold IPC | 0.838 | 6.211 | 24.52 | 33.68 | 2.105 | 2.406 |
| Cold central | 0.595 | 5.942 | 20.80 | 26.24 | 1.640 | 1.874 |
| Warm broadcast | 2.654 | 4.055 | 36.57 | 36.33 | 2.271 | 2.595 |
| Warm IPC | 0.372 | 5.834 | 17.18 | 22.60 | 1.413 | 1.615 |
| Warm central | 0.371 | 5.856 | 17.24 | 22.75 | 1.422 | 1.625 |

- **Versus broadcast**, warm IPC passed both thresholds on median and even mean latency (53.0% lower), but failed on the tail. Four MAC 11 requests consumed 29.09 of 56.28 IPC CPU seconds across both temperatures. Cold median fell 72.9%, mean fell only 44.9% and CPU fell 29.8%, just short. Pooled mean fell 48.6%, median fell 72.8%, p95 rose 35.6% and CPU fell 33.2%. These numbers include all attempted work within the measured requests.
- **Training changes that answer.** Charging the entire 24.44 CPU seconds of training to 32 IPC requests gives 80.72 versus broadcast’s 84.30 CPU seconds, only 4.2% saved. At the observed pooled rates the 30% CPU threshold including training takes roughly 287 requests, assuming the same task mix without retraining. This is an extrapolation.
- **Versus matched central**, neither threshold held. Cold IPC added 40.8% to median and 28.4% to CPU. Across the 32 requests IPC used 14.9% more CPU and 9.6% more wall time, for identical checked winning costs. Warm differences are small enough for run noise. The measured cumulative warm IPC dispatch time less solver time was about 3.6 ms across 22 offers, including serialization and scheduling. No network speedup can be inferred.

| Across 32 requests | Broadcast | IPC | Central |
|---|---:|---:|---:|
| Miner-only mapping attempts | 104 | 0 | 0 |
| Candidate checks plus references | 64 + 32 | 44 + 32 | 44 + 32 |
| Summed verification wall seconds | 46.22 | 44.78 | 44.87 |
| Summed generation/search wall seconds | 26.870 | 0.017 | 0.016 |
| Miner CPU including startup | 34.28 | 7.44 | inline |
| CPU through response | 84.30 | 56.28 | 48.99 |
| Inclusive session CPU through teardown | 85.91 | 57.90 | 49.54 |
| Mean winner / reference | 0.631 | 0.635 | 0.635 |

All 128 measured requests including ablations used 287.92 CPU seconds through teardown. The largest request used 7.62 CPU seconds. Across 250 submitted candidates, 128 references and 104 internal mapping estimates, there were no tool failures or timeouts. Misses are genuine quality shortfalls. Sequential elapsed time includes startup and request processing, not provisioning.

### Longer warm sessions

A follow-up kept each arm alive for a cold PID 11 primer and two complete passes through the same eight cases. The second pass can reuse the signed digits for PID while the validator draws fresh samples. These sessions ran sequentially in broadcast, IPC, central order. They are a repeatability check on the same tasks. All winning costs matched the paired runs. Each arm hit 14/16 warm targets.

| Arm | Primer wall / CPU | Warm median / p95 | Warm wall / CPU total | CPU including primer and teardown |
|---|---:|---:|---:|---:|
| Broadcast | 3.704 / 3.908 | 2.595 / 4.018 | 36.195 / 36.030 | 40.036 |
| IPC | 0.740 / 1.207 | 0.376 / 5.751 | 17.195 / 22.690 | 24.017 |
| Central | 0.521 / 0.757 | 0.382 / 5.753 | 17.177 / 22.683 | 23.476 |

This adds 87.53 inclusive CPU seconds for 51 requests. All checks completed. IPC again cut warm CPU versus broadcast (37.0%) but offered no meaningful reduction versus central. The cache itself was not isolated as a source of savings. Next, test a cheaper rule for escalating a miss on large MAC cases against a fresh blind set. The current tail is too slow to promise a general 50% latency reduction.

## Where the quality changed

Lower is better. The IPC and matched central results agree. Each row summarizes one public task, with fresh sampled checks on every trial.

| Family, epoch | Reference | Broadcast | IPC and central | Blind | Full |
|---|---:|---:|---:|---:|---:|
| FIR 10 | 17611.40 | 7765.50 | 7765.50 | 8580.80 | 7765.50 |
| FIR 11 | 13288.00 | 8178.80 | 8918.00 | 9209.75 | 8178.80 |
| MAC 10 | 9535.30 | 7117.50 | 7117.50 | 7189.25 | 7117.50 |
| MAC 11 | 34192.50 | 28072.00 | 28072.00 | 28072.00 | 28072.00 |
| CRC 10 | 53.20 | 40.00 | 40.00 | 40.00 | 40.00 |
| CRC 11 | 265.00 | 140.00 | 140.00 | 140.00 | 140.00 |
| PID 10 | 14055.60 | 5412.50 | 5779.90 | 6464.15 | 5412.50 |
| PID 11 | 11246.20 | 8527.20 | 7953.40 | 8527.20 | 7953.40 |

The trained policy beat broadcast on one case, tied five and lost two. Direct shift-add saved 6.7% over broadcast on PID 11. Stopping after direct on PID 10 left a 6.8% more costly design. MAC 11 (six 8-bit lanes) missed the target under every policy. Its best improvement was only 17.9%. Trained search checked all four offers on that task, including two worse than reference.

### Matched ablations

On the first eight blocks (16 requests each), central used 24.48 CPU seconds for 22 candidate checks. Removing specialization increased that to 31.17 seconds for 26 checks and worsened mean normalized cost from 0.635 to 0.657. Blind order actually took slightly less total wall time (18.74 versus 19.00 seconds). It scheduled the expensive fallback checks differently. There is no consistent latency win from ranking alone. Without early stopping, full search used 62.84 CPU seconds for 72 checks and improved mean ratio to 0.625. All three hit the target 14 times. Training itself would take about 59 requests to amortize against blind order at this observed CPU difference, assuming a stable task mix.

## What ran

This is an off-chain experiment on the [published validator](https://github.com/williamwxz/rtlforge-subnet/commit/3693f452701c50594c7f5771fb1bb519c5179a19). One operator on one arm64 Mac ran all roles. There was no external miner, testnet action, paid runner or metered service charge ($0 billed). Electricity, hardware, development and operations still cost money. The test isolates local process overhead. It does not measure WAN latency, Bittensor authentication, economic independence or a deployed improvement.

A useful answer here means a distinct mapped graph passing the same checks as the reference with strictly lower generic cost. The stricter **quality target** was set before timing at cost ≤80% of reference for every family. Cost is gates × (1 + 0.15 × logic depth). Time to find a solution and its logic depth answer different questions. This comparison measures neither physical PPA nor on-chip speed.

- **Broadcast** reproduces the serial reference → Optimized → Evolutionary schedule over two local miners. It generates the same RTL options and records every Evolutionary mapping estimate, including failures, under the original four-second soft search deadline. Those estimates only choose an offer. The validator independently checks both offers. Broadcast finishes both as before, even if the first hits the target. This is a local reconstruction of the search and check workload with the same IPC as the improved miners. It omits HTTP, signatures, EMA and submission.
- **IPC** sends only the public spec and template name over persistent JSON-line pipes. Miner processes return generated RTL and timing information. The validator overlaps checking the reference and first choice, then checks the next pair together only on a miss. Even and odd ranks belong to separate miners. No template is requested twice. Generated graphs can still tie. Within each wave, results are considered in preassigned order. All started work counts. The validator keeps the cheapest valid improvement even on a target miss.
- **Central** is the matched parallel control. It calls the same generators directly in the validator, with identical ranking, signed-digit caching policy, wave boundaries, early stopping, two concurrent verification slots, CPU allowance and quality checks. Both let native EDA processes run concurrently. Central skips miner startup, serialization and pipe transport. This controls for strategy without assuming a single-threaded competitor. It is the strongest matched implementation tested, with no assertion of global scheduler optimality.
- **Blind** uses central with fixed Optimized-first order, then the original sweep order and finally direct PID if applicable. **Full** uses central with the learned order but disables target stopping. These separate the effects of ranking and stopping.

### Training, reuse and correctness

Seed `warm-v1` with epochs 0 and 1 per family trained the routing table. Epochs 10 and 11 per family were held out. All inputs are public, same-generator cases. This is a small split, with no third-party blinding. The [history](../experiments/warm/training.json) records full checks of 36 templates and eight references, taking 24.67 wall seconds and 24.44 CPU seconds excluding interpreter startup. Family ranking minimizes training misses first, mean cost ratio second and verification time third. Invalid designs count as ratio 2. The history is frozen throughout evaluation. Neither held-out results nor earlier project winners feed routing.

| Family | Order from training |
|---|---|
| FIR | e2, e0, opt, e1 |
| MAC | e2, opt, e0, e1 |
| CRC | opt, e3, e0, e1, e2 |
| PID | direct, e2, e0, e1, opt |

`e0…e3` index the published Evolutionary options. `opt` is Optimized. The [PID generator](../experiments/warm/search.py) adapts Fable’s direct signed-digit expansion of (kp+kd)×err + ki×integral − kd×previous to the public widths, gains, shift and saturation limits. A bounded cache stores only integer-to-signed-digit decompositions. No RTL, secret samples, prior verdicts or proofs are memoized. The primary paired trials deliberately switch families between cold and warm calls, so they show process reuse without relying on coefficient cache hits.

Each validator request creates a fresh challenge with 4,096 private random samples plus boundaries and public regression cases, shared within the round. All reference and candidate decisions use the unchanged [pipeline](../rtlforge/verifier/pipeline.py), including source simulation and evaluating the very same validated graph used for cost and fingerprint. A failed reference yields no acceptance or credits. Independent runs draw new private vectors, so only the public cases, rules and tools are reproducible. These are **sampled checks**. The separate [anchor RTL proof and routing study](SHIFT_ADD_RESULTS.md) does not certify these cases or their mapped netlists.

### Timing and accounting

Each primary arm runs 16 fresh sessions. Each session starts a new validator and, for IPC and broadcast, two persistent Python miners. One cold request includes interpreter and worker startup, followed by one warm request in the same processes. Each held-out case appears twice cold and twice warm per primary arm. Ablations use the first eight blocks, one observation per case per temperature. Arm order rotates. Cold starts assume installed tools and normal OS caches. Native Icarus and Yosys processes start afresh per check.

The controller measures wall time through receipt of the result. Request CPU is user + system from getrusage, including validator, both miners (even idle startup) and reaped EDA children. Worker snapshots precede response serialization. A small amount of accounting and serialization carries to the next request or cleanup. The last row of each session separately records controller and descendant CPU through exit as `session_cpu`. Do not add that inclusive number to request CPU. A common soft allowance of 12 CPU seconds per request is checked between dispatches or waves. Already-started checks can finish, with normal verifier timeouts. No quotas, pinned cores, retries or simulated time savings. Summed check durations overlap. Medians and nearest-rank p95 include misses. With only 16 observations, p95 is the maximum. Repeats measure variability on eight tasks, not 32 independent tasks.

## Experimental reward

A local ledger processes fully checked results in fixed dispatch order. The incumbent starts at reference cost R. A new graph at cost C earns max(0, (incumbent − C)/R − 0.01). Advance the incumbent only when a credit is earned. Reject invalid or repeated fingerprints and seed the duplicate set with the reference. The one-percentage-point deadband is an illustrative policy, not a measured cross-tool error bound. No renormalization, EMA, token transfer or live scoring change. Reported credits attach to template labels for analysis.

For example, in the full PID 10 run, direct scored 5,779.90 against 14,055.60 and earned 0.57878. The later 5,412.50 result added 0.01614. With a 100-unit reference the [controls](../experiments/warm/test_warm.py) give 0.19 each for 80 then 60. Copies, ties, a 99-unit offer and a failed check add zero. Offering 60 directly earns 0.39. Splitting a fixed improvement across more identities cannot raise the total because the gains telescope and each rewarded step pays the floor. **Attribution remains order-sensitive.** A first copier of 60 takes the entire 0.39, and an early inferior offer can capture part of a later contributor’s value. A fingerprint is not authorship or independent ownership. Commit/reveal or attribution research is still needed. This rule should remain experimental.

## Replay

From the project root, use the project dev environment with Python 3.12.16, Icarus 13.0 and Yosys 0.71+post revision `5628c13240` (measured on arm64 macOS 27.2.1). Other toolchains may change the mapping and timing. Use only trusted fixtures. These commands preserve the evidence.

```bash
export PYTHONHASHSEED=0
.venv/bin/python -m experiments.warm.report
.venv/bin/python -m experiments.warm.bench train > /tmp/warm-training.json
.venv/bin/python -m experiments.warm.bench > /tmp/warm-results.jsonl
.venv/bin/python -m experiments.warm.bench stream > /tmp/warm-stream.jsonl
.venv/bin/pytest -q tests experiments
.venv/bin/ruff check .
```

Both benchmark commands load the frozen training history. Regenerate training separately to compare ranks. To summarize new timings, put the generated files under the corresponding archive names in a scratch copy. Review the [runner](../experiments/warm/bench.py), [summary formulas](../experiments/warm/report.py), [paired records](../experiments/warm/results.jsonl) and [longer sessions](../experiments/warm/stream.jsonl).

An [interrupted pilot](../experiments/warm/pilot.jsonl) produced 17 complete records before discovery that an idle worker’s startup CPU was omitted. The recorded 23.18 wall and 30.14 CPU seconds exclude the interrupted request and undercount idle startup. These pilot records are separate from the corrected comparison. No target, task, rank or search policy changed after the pilot. Some cases were consequently observed before the corrected timing run.

The [published Linux CI](https://github.com/williamwxz/rtlforge-subnet/actions/runs/49448465935) used default discovery (`testpaths = ["tests"]`), collecting 80 tests. It passed 79 and skipped the archived shift-add replay requiring a pinned Yosys build. The historical local count of 85 used `tests experiments`, adding five competition checks. This experiment adds five more under `experiments/warm`. The public run predates this work.
