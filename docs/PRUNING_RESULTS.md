# Does training-only pruning fix the slowest requests?

**Scope of the original result.** Fable’s review of [the first experiment](WARM_SEARCH.md) flagged two issues. Its cold and warm p95 values were maxima of 16 observations, all driven by one MAC case. Its experimental IPC ledger gave lane 0 all 11.37 credits and lane 1 zero for eight checks. The validator chooses which template runs first. This order-dependent credit says little about miner skill. It differs from the published scorer.

**Pruning helped the slowest cases on this split, without changing any IPC winner.** Warm p95 fell 72.2% and CPU per acceptance fell 34.6% against unpruned IPC. Median latency changed by less than 1%. The pruned central control matched quality and was within 1% on mean latency, p95 and CPU. The evidence favors scheduling fewer checks. It supplies no evidence of an advantage from distributing the work. Lane 0 still collected 14.315 of 14.353 credits in warm pruned IPC (99.7%).

## Results on 40 fresh warm tasks per arm

Seconds throughout. Every arm accepted 39/40 and reached the 20% target on the same 34/40. The CPU column with training charges all 24.44 CPU seconds of the existing training sweep to each trained alternative separately. No training is charged to broadcast.

| Arm | Median | Mean | p95 | Wall sum | CPU sum | CPU / accepted | With training / accepted | CPU / target |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Broadcast | 2.069 | 2.238 | 4.721 | 89.52 | 89.02 | 2.282 | 2.282 | 2.618 |
| IPC | 0.353 | 0.899 | 5.625 | 35.97 | 48.75 | 1.250 | 1.877 | 1.434 |
| Pruned IPC | 0.351 | 0.534 | 1.562 | 21.36 | 31.88 | 0.817 | 1.444 | 0.938 |
| Pruned central | 0.358 | 0.539 | 1.559 | 21.54 | 32.16 | 0.825 | 1.451 | 0.946 |

- **Against unpruned IPC**, the predeclared pruning test passed. The 39 accepted fingerprints were identical. No lost winners, higher costs, lost targets or new acceptances. Mean latency fell 40.6%, median 0.7%, p95 72.2%. With training charged the CPU saving fell to 23.1%. Only the p95 reduction reached 50%.
- **Against broadcast**, pruned IPC reduced median, mean and p95 by 83.0%, 76.1% and 66.9%. CPU per acceptance fell 64.2%, or 36.7% including training. This cleared both speed and cost goals against that baseline, **with a quality tradeoff**. On the 39 accepted tasks it returned 19 more expensive designs, 15 ties and five cheaper designs. Mean accepted cost divided by reference rose from 0.6142 to 0.6210. Unpruned IPC had exactly the same differences, so the quality loss predates pruning.
- **Against pruned central**, neither goal held. IPC median fell 2.0%, mean fell 0.9%, p95 increased 0.2% and CPU fell 0.9% (0.5% including training). These one-machine timing differences are too small to claim superiority. The default remains unchanged.

### Where the time went

| Warm arm | Candidate checks | Valid but no improvement | Miner-only estimates | Summed check time | Summed solver time |
|---|---:|---:|---:|---:|---:|
| Broadcast | 80 | 2 | 130 | 56.42 | 32.633 |
| IPC | 60 | 13 | 0 | 48.28 | 0.025 |
| Pruned IPC | 54 | 7 | 0 | 31.47 | 0.024 |
| Pruned central | 54 | 7 | 0 | 31.84 | 0.024 |

Each arm also checked 40 references. Only three MAC tasks changed their search. Unpruned IPC’s three longest requests took 5.625, 6.300 and 7.340 seconds. Pruned IPC took 1.395, 1.562 and 1.677 seconds on those same tasks. The six skipped e0/e1 offers all cost more than reference. Mean CPU over ten MAC tasks fell from 2.775 to 1.086 seconds. This is still a concentrated effect on three cases, with two training examples per family. A future template that wins outside that training distribution could be filtered out.

All arms missed a strict improvement on `crc_engine_e203_8ebb879f58`. Reference cost was 56.0 and the cheapest submitted result cost 57.6. Five more tasks improved without reaching the 20% target. All misses count toward time and CPU. Across the entire run, including primers, 176 references, 280 offers and 143 search estimates completed with zero tool failures, timeouts or request CPU overruns. The 16 sessions consumed 228.84 CPU seconds through shutdown, excluding previously recorded training. No retries.

| Four cold primers per arm | Median | Max | CPU sum | Inclusive CPU for all 44 requests and shutdown |
|---|---:|---:|---:|---:|
| Broadcast | 2.635 | 3.390 | 10.40 | 99.82 |
| IPC | 0.830 | 1.349 | 5.69 | 54.84 |
| Pruned IPC | 0.800 | 1.357 | 5.64 | 37.95 |
| Pruned central | 0.585 | 1.185 | 3.88 | 36.22 |

All four cold primers per arm improved, three hit target and pruning changed no cold winner. Inclusive CPU is separate from warm request CPU and should not be added to it.

## What changed

Fable suggested discarding templates with no improvement over reference in training. We froze the [plan](../experiments/warm/PLAN.md), [split](../experiments/warm/prune.py) and [optional policy](../experiments/warm/bench.py) in local commit `e779107` before generating the fresh cases. A template survives if at least one valid, distinct graph strictly beat the reference on the two original training cases for its family. If no template survives, the full ranked order is restored. The only change to dispatch is MAC going from e2, opt, e0, e1 to e2, opt. The full training history is still needed. There is no training cost discount for pruning.

For each of four new seeds we ran one separately accounted cold primer and ten warm tasks on each arm, rotating arm order. Each arm saw the same 40 distinct warm tasks, ten per family. The public split is deterministic, selected before measurement, from the same generators. There is no external blind evaluation. Nearest-rank warm p95 is observation 38 of 40 sorted times. This avoids using the single maximum, but just three slow observations can still move it. The four cold primers are too few for tail inference.

Broadcast runs the prior serial Optimized and Evolutionary workload on persistent miners. IPC runs the original trained policy over pipes. Pruned IPC and pruned central share the training-only filter, two parallel slots, 12 CPU-second soft allowance and wave schedule. Central generates offers directly. The first check overlaps reference verification. On a miss, up to two more candidates run together per wave. Each request regenerates private cases and verifies source and the actual measured graph via the unchanged validator pipeline. These are sampled improvements over the generic gates × (1 + 0.15 × depth) reference. No formal proof, physical PPA, WAN transport, authentication or independent operators were measured. One arm64 Mac, local processes only, no paid services or billed compute.

The target remains at least 20% lower proxy cost. A smaller strict improvement is accepted but misses that target. CPU per acceptance charges all work including misses. Verification times sum overlapping reference and candidate checks. Request CPU includes miner, validator and reaped EDA work. Inclusive session CPU also includes the controller, cold primer and shutdown. See the [original accounting](WARM_SEARCH.md#timing-and-accounting) for details.

## Reproduction

Use the [original environment](WARM_SEARCH.md#replay) and the unchanged [training history](../experiments/warm/training.json). The [archive](../experiments/warm/pruned.jsonl) contains public parameters, stage timings, choices, fingerprints and costs. No hidden samples are recorded. [Report code](../experiments/warm/prune_report.py) pairs decisions by task ID.

```bash
export PYTHONHASHSEED=0
.venv/bin/python -m experiments.warm.prune_report
.venv/bin/python -m experiments.warm.prune > /tmp/rtlforge-pruned.jsonl
.venv/bin/pytest -q tests experiments
.venv/bin/ruff check .
```

The report reads the archive. To summarize a rerun, substitute its JSONL in a scratch copy. Keep tools pinned and allow variation in load and the fresh private samples. No default behavior or deployed rewards changed.
