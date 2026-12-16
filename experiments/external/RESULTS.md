# NetworkX CRC results

On 24 previously withheld CRC tasks, Blossom had five outright lowest-cost
outputs (epochs 4, 5, 9, 12 and 17). It tied the best of the three incumbent
methods 12 times and lost seven times, using reference fallback. The average
best incumbent ratio was 0.67702. Adding one Blossom slot lowered that to
0.67127. Adding the greedy slot instead gave 0.67429. These portfolio
calculations use the minimum of the reference and the named methods per row,
divided by that row's reference, then average over all rows. Additional slots
consume additional resources.

The matched comparison below assigns one slot per method per task. Each had
24 signed commitments and 24 authenticated openings. All 120 non-control
submissions passed both source and mapped validation. All 24 zero-output
controls failed source simulation and received zero raw and normalized scores.
There were no abstentions, timeouts or worker failures. The 24 references
passed. Sample counts ranged from 4,192 to 4,208 per round.

| Method | Strict gains / 24 | Mean fallback ratio ↓ | Mean pre-EMA weight | Total solve CPU ms | Total cold worker CPU s |
| --- | ---: | ---: | ---: | ---: | ---: |
| Blossom | 23 | 0.67928 | 28.28% | 89.85 | 4.182 |
| Marlin | 23 | 0.68888 | 17.08% | 127.54 | 2.925 |
| opt | 21 | 0.70077 | 10.89% | 32.38 | 9.873 |
| e0 | 23 | 0.70278 | 16.62% | 32.77 | 9.989 |
| Greedy control | 23 | 0.68490 | 22.96% | 43.78 | 4.181 |
| Invalid control | 0 | 1.00000 | 0% | 0.08 | 2.756 |

Blossom beat/tied/lost to greedy on 8/10/6 cases. The two generated different
source hashes on 21 tasks and different mapped fingerprints on 19. The
improvement in average fallback ratio was modest at 0.00562 and matching
consumed about twice the greedy solve CPU. The maximum Blossom solve CPU
was 10.48 ms. The entire experiment consumed 62.25 CPU seconds and 37.32
wall seconds across 144 slots. The [summary](summary.json) includes raw
score sums, individual timings and all paired counts. Each method's mean
weight includes zero-weight rounds. These are measured local outcomes with
generic gate count × (1 + 0.15 × logic depth), not physical design results,
formal proofs, a broad superiority claim or evidence of outside participation.

## Evidence and replay

The [protocol](README.md) and entry were frozen in
`a507c2527fa57048a45885ce4d17714ca8456509` before the draw. The first line of
[results.jsonl](results.jsonl) records the seed and epochs 0–23, with no
collisions. Subsequent rows retain the verification and timing data. The run
used Python 3.12.16, the versions in experiments/competition/constraints.txt,
Starlette 1.10.0, NetworkX 3.7, Yosys 0.71+post (5628c13240f670b97aaaca3d47940c4afb8ff572)
and Icarus Verilog 13.0. Starlette emits an httpx TestClient deprecation warning.
A future dependency upgrade should recheck the in-memory transport.

From the evidence commit, check the archive without running any held-out solver.

```sh
python -m experiments.external.report experiments/external/results.jsonl
python -m pytest -q experiments/external/test_archive.py
```

For an independent reproduction of the public cases, use a separate clean
checkout of the original freeze commit and the run command in README.md.
A cherry-pick changes the Git ID used for the draw. No replay can recreate
the discarded private random samples, signatures or original timings. The
archive supports score recomputation and does not independently attest to
execution. Future contributors need a fresh draw excluding these cases.
