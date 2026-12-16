# Local CRC challenge kit and NetworkX matching experiment

This is an operator-run experiment with real third-party algorithm reuse. No outside
engineer has contributed a miner or run a node in this experiment. No deployment,
wallet, accounts, chain traffic, prizes or public submissions are involved.

## Upstream boundary

NetworkX Developers' [maximum-weight matching implementation](https://github.com/networkx/networkx/blob/49ca2290b80c1389eb4d8d8e49dcba73f8fec016/networkx/algorithms/matching.py#L321)
uses blossom and primal-dual methods. We import the original Python implementation
unchanged under [BSD-3-Clause](NETWORKX-LICENSE.txt), retaining its notice separately
from this repository's MIT code. No endorsement is implied. The [3.7 release](https://pypi.org/project/networkx/3.7/)
tag peels to the commit linked above. Its matching.py SHA-256 is
`a6f4571c875d268690f89bec2f8a8e717531b1afb69bee8cea60f90ca8c48ca6`.
The solver worker checks the installed file and package version before generation.
The requirements file pins the wheel hash. To audit against upstream, hash the
same path from that commit and compare with the installed module.

Our local code derives affine CRC bit equations and constructs a graph of
repeated XOR pairs. An edge receives 16 times the number of saved XORs,
less a depth and imbalance penalty. Each upstream matching selects a batch
of disjoint gates to share. We repeat until no eligible edges remain, finish
with shallow pairs, and choose between two depth-gap constraints by predicted
cost. This optimizes each matching exactly, with no guarantee of global circuit
optimality. The greedy control replaces only the matching operation. Both use
the same NetworkX graph representation. All methods face the same downstream
synthesis. This is a general graph optimizer embedded in local RTL generation.

## Try your own solver

From the repository root on a POSIX machine with Python 3.12, Icarus Verilog
(including vvp) and Yosys with ABC on PATH, use a fresh virtual environment.

```sh
python -m pip install -c experiments/competition/constraints.txt '.[dev]'
python -m pip install --require-hashes --only-binary=:all: -r experiments/external/requirements.txt
python -m pytest -q experiments/external
python -m experiments.external.kit experiments/external/blossom.py --epoch 0
python -m experiments.external.kit /path/to/my_solver.py --epoch 1
```

Supply one reviewed Python file exporting deterministic `solve(spec)`. The adapter
passes a PublicChallengeSpec from rtlforge/protocol.py. See the public contract
in rtlforge/challenges/crc_engine.py. Return one Verilog-2001 string starting with
spec.port_declaration, ending with endmodule, purely combinational, or None
to abstain. The kit prints verification and pre-EMA scores against Marlin and
an invalid control and exits nonzero if your entry fails. For a minimal negative
example replace the body of solve with the following line.

```python
return spec.port_declaration + "\nassign crc_out = 0;\nendmodule\n"
```

Development cases use matching-dev epochs 0 through 3. To hand off an entry,
provide the source, its SHA-256, author and license, third-party pins and notices,
development parameters and any prior evaluation exposure to the local organizer.
Use only public inputs, standard library and reviewed pinned dependencies. No
import-time work on challenges, secrets, answer tables, other miners, I/O in
solve, external processes, threads, network access or validator introspection.
Do not tune on the published evaluation. Freeze new entries before an organizer
draws a fresh, disjoint set. The adapter executes trusted Python in a temporary
working directory with a reduced environment. It is **not a sandbox**. Review
files and dependencies before running. Hostile code requires separate isolation.

## Frozen evaluation rules

Use a clean commit immediately above fa10f5c09d198b7b94fe36bd45b0f2a1a9709f8b
changing this directory only. From that commit run once with a new output path.

```sh
python -m experiments.external.run /tmp/matching.jsonl
python -m experiments.external.report /tmp/matching.jsonl
```

Seed = lowercase SHA-256 hex of ASCII `rtlforge:external:matching:v1:<freeze>`
using the full lowercase Git ID. Draw the first 24 unique CRC parameter sets
from epoch zero upward. Use diversity.run.exclusions (warm, pruning, demo,
competition and declared development), plus diversity/results.jsonl and all four
kit cases. Log collisions. Unknown prior exposures cannot be excluded. No retries
or tuning. Archive public IDs, timings, hashes, metrics and failures only.
Validation samples fresh private vectors, so reproduction fixes public cases,
not exact timing, random checks or toolchain-dependent mapping.

Compare one proposal per method per round. Marlin, opt and e0 are the three
lowest mean CRC cost ratios among fully participating methods on the earlier
diversity archive. Include Blossom, greedy and the constant-zero invalid control
in the same production scoring pool. Rotate order each round. Run the unmodified
validator run_epoch and miner apps through an in-memory HTTP transport with
ephemeral signing keys, simultaneous commits, seven seconds per protocol phase,
a cold process per solve, five seconds worker wall including startup, 100 ms
solve CPU excluding imports, one thread per generator, 256 KiB RTL. No reallocation.
Use standard source simulation and mapped checking (10/10/20 second limits)
and production pre-EMA top-three scoring. Each round uses a fresh validator.
Invalid must open, fail simulation and get zero raw score and normalized weight.

Report all slots, offers, openings, passes, failures, strict improvements,
mean normalized weight, and mean cost ratio to reference with reference fallback
for invalid, missing or non-improving entries. Lower ratios win paired comparisons.
The best-of-three incumbent comparison has three times the slots of Blossom.
Worker CPU is process time through generation including imports but excluding final
serialization and exit. Missing worker readings contribute zero to that subtotal.
Verification milliseconds are elapsed simulation plus synthesis. Total round CPU
includes parent and reaped children, reference, keys and transport. Aggregate
wall includes overlapping workers. Prior development and training are excluded.
