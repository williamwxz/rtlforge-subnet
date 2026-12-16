# One incremental win from EPFL mockturtle

The upstream Paar optimizer beat the best of five incumbent methods once,
tied four times and lost 23 times over 28 held-out CRC tasks. On epoch 25
it mapped to 40 gates at depth 5, cost 70 versus 73.5 for the best incumbent
and 103.4 for the reference. Adding its slot reduced mean best cost relative
to reference from 0.64736 to 0.64615. The extra slot and the small difference
matter when interpreting this result. Marlin led the one-slot mean comparison.

All 196 sealed entries opened. All 168 non-control submissions passed sampled
source simulation and functional checking on the measured mapped graph
(4,192–4,208 vectors per round). All 28 constant-zero controls failed source
simulation with zero raw and normalized score. No other failures, abstentions
or timeouts occurred. All 28 references passed. Paar improved on 27 references,
regressed in epoch 7 (78.75 vs 76) and received positive weight in 18 rounds.

| Entry | Strict gains / 28 | Mean fallback ratio ↓ | Mean pre-EMA weight | Solve CPU ms total | Cold worker CPU s total |
| --- | ---: | ---: | ---: | ---: | ---: |
| EPFL Paar | 27 | 0.68321 | 11.90% | 24.930 | 2.451 |
| Blossom | 27 | 0.66549 | 28.25% | 100.652 | 3.619 |
| Marlin | 28 | 0.65955 | 39.60% | 139.408 | 2.554 |
| opt | 27 | 0.69203 | 6.88% | 33.080 | 7.768 |
| e0 | 25 | 0.70346 | 3.33% | 36.437 | 7.794 |
| greedy | 27 | 0.68030 | 10.04% | 39.945 | 3.507 |
| Invalid | 0 | 1.00000 | 0% | 0.084 | 2.363 |

All slots had identical ceilings. Paar's solve CPU includes native library load,
CRC conversion, upstream optimization and Verilog emission (0.890 ms mean,
2.032 ms maximum). Cold CPU includes interpreter startup. The 28 rounds used
54.769 CPU seconds and 29.858 elapsed seconds. Archive extraction and a single
local build added 1.283 CPU seconds and 1.263 elapsed seconds. The native
artifact was temporary. Its digest is in the [summary](summary.json).

## Audit trail

[Policy and source review](README.md) were frozen at
`b3e25120b102ef713cdab30a40be8e16ad6ee0db`. The [archive](results.jsonl)
contains seed, epochs 0–27 with no rejections, timings, digests, measured
metrics and scores. Verify these from the evidence checkout without rebuilding
or solving the held-out cases.

```sh
python -m experiments.external.paar.report experiments/external/paar/results.jsonl
python -m pytest -q experiments/external/paar/test_evidence.py
```

The run used arm64 macOS, Apple clang 21.0.0, Python 3.12.16, the parent
experiment's constraints, NetworkX 3.7, Starlette 1.10.0, Icarus 13.0 and
Yosys 0.71+post (5628c13240f670b97aaaca3d47940c4afb8ff572). Compilation
reported 37 deprecation warnings and five format warnings in unused Percy
paths. Starlette warns about future httpx TestClient compatibility.

Use the original freeze for independent reproduction. Cherry-picking changes
the seed input. Private samples, ephemeral identities and signatures were
discarded. Archive replay checks arithmetic and draw consistency, without
proving execution or formal equivalence. This is outside circuit optimization
code run locally by the same operator, with no volunteer miner or independent
node. These results say little about other workloads or physical PPA.
