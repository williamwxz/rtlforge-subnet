# Signed competition across GitHub-hosted VMs

**Historical overhead measurement.** Single-case run at `b3b3e2a` (archive `8605efd`), batch at `be1b8a8` (archive `effb580`). Use those revisions for the original public vectors and weights. Both paths ran the same deterministic strategies, including a small fixed template sweep named Evolutionary. This measures orchestration overhead only. The batch combines the testnet anchor and seven demo-seed cases, with no held-out tasks. [Current local validation](VALIDATOR_HARDENING.md) differs.

[Eight-task batch and centralized control](#eight-tasks-per-runner)

## One PID round

[Workflow and logs](https://github.com/williamwxz/rtlforge-subnet/actions/runs/49435782913) · [Recorded packets and reports](distributed/) · [Runner](../scripts/distributed.py)

**Evolutionary search lowered proxy cost by 27.1% against the optimized miner.** It used 45 more gates but reduced depth by 18. Both passed 80 vectors. Each produced byte-identical RTL, fingerprints and weights across distributed and single-host runs.

| Linux result | Gates | Depth | Cost | Weight | Request ms (distributed / control) | Judge simulation / synthesis ms (distributed) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Reference | 1,299 | 63 | 13,574.55 | excluded | — | 10.85 / 761.57 |
| Optimized | 1,016 | 53 | 9,093.20 | 31.23% | 2.06 / 2.75 | 21.28 / 598.71 |
| Evolutionary | 1,061 | 35 | 6,631.25 | 68.77% | 2,655.32 / 2,769.00 | 57.24 / 839.30 |

Search selected folded Sklansky over folded Kogge-Stone (7,866.25) and unfolded Sklansky (9,978.25). Neither verified design was a structural duplicate. Both miners returned HTTP 401 on identical request replay and the judge rejected both replayed envelopes in each run. This is one sample per strategy, with no statistical inference.

## Machine provenance and cost

[Job records and selected log lines](distributed/jobs.json) preserve GitHub runner names, hosted worker IDs, step times, versions, addresses and file digests. All jobs used the standard four-vCPU image `20261129.29.1`. Guest hostnames can repeat across VMs. The two miner jobs overlapped, although installation took different amounts of time and the actual solve calls did not overlap.

| Job | GitHub job ID | Runner | Seconds |
| --- | ---: | ---: | ---: |
| Issuer | 152172243989 | 1000004860 | 32 |
| Optimized | 152172541635 | 1000004862 | 49 |
| Evolutionary | 152172541444 | 1000004861 | 77 |
| Judge and control | 152173218722 | 1000004863 | 54 |

The optimized miner ran on Azure eastus and the evolutionary miner on AWS us-west-2. The judge ran on a separate Azure eastus worker. The workflow took 171 s from creation through completion (2026-12-15 01:10:02–01:12:53 UTC), including the control. It used 212 runner-seconds, including 134 in Tools steps. With the failed setup attempt this was 360 runner-seconds total, $0 expected on standard public runners. No paid compute or chain fees.

From workflow creation to the distributed report log at 01:12:43.555 was about 161.6 s. Subtracting the two non-overlapping request times and 2.360 s judge time leaves about 156.5 s for scheduling, setup, process startup, issuance, transfers and other overhead. This is not a measurement of network latency. The single-host control took 5.151 s internally including 2.356 s judging, or 5.791 s with Python startup on an already provisioned VM. This experiment shows no end-to-end speedup.

## Tool sensitivity

I also replayed the downloaded responses locally on macOS with Yosys 0.71+post (`5628c13240`) and Icarus 13.0. The same RTL passed but mapped differently. Optimized measured 951 gates at depth 54 (8,654.10), evolutionary 996 at depth 45 (7,719.00), reference 1,259 at depth 65 (13,534.25). These are separate from the matched Linux comparison. The absolute costs depend on the synthesis environment.

## What crossed machines

A fourth job issued one signed challenge. Two standard Ubuntu 24.04 jobs downloaded only that packet. Each invoked the repository's FastAPI miner through HTTPX's in-process ASGI transport with a fresh allowed SR25519 caller, receiver-bound btauth/1 headers and a fresh miner identity. The miner job signed the response envelope. A separate judge downloaded the three artifacts and independently simulated, synthesized, fingerprinted and scored both RTL strings and checked the reference. Then it ran the same miners serially on its own VM with fresh keys and the same circuit for a single-host control.

This was offline artifact exchange under one operator. No cross-host HTTP, public listener, Testnet discovery, registered identity, wallet, chain write or economic independence was involved. The caller keys were local to each miner VM. Public SS58 addresses came separately via job outputs. This trusts the workflow, jobs and GitHub. Signatures bind the payload to those addresses but cannot attest solver behavior or elapsed time.

The signed task includes run ID, attempt, commit, issuer, public specification and budget. Each response covers the signed task's SHA-256, role and entire SolveResponse. The judge checks the expected identity, solver, challenge and round, admits each identity and role once per batch and rejects altered signatures. Replay state is in memory. Reprocessing a whole batch in a new process is possible. Structural duplicate priority follows judge ingestion order (optimized first), independent of miner clocks.

## Inputs and budget

The seed string `block_8662294_netuid_723` regenerates [the recorded Testnet challenge](TESTNET_PROOF.md), `pid_datapath_e0_043b024300`, epoch 0, family `pid_datapath`, module `pid_datapath_e0`. The demo CLI starts with FIR. Forcing PID with `0xrtlforge2026_demo_0` gives a different ID ending in `56fd3eaf1c`.

Both strategies had one submission and a 10,000 ms acceptance limit on the local signed request including generation, checked after completion. Each job had a six-minute timeout. Optimized folds the derivative, uses signed-digit shift/add terms and carry-save reduction. Evolutionary uses the default four-second soft search deadline between candidate syntheses and tries folded Sklansky, folded Kogge-Stone and unfolded Sklansky. Equal request limits allow different compute usage.

Inputs and output are signed 16-bit values. Gains are 10 bits. Compute `478*err + 144*err_integ + 154*(err - err_prev)`, arithmetic shift right by six, clamp to [−23354, 27487]. The 80 deterministic vectors are reproducible from public inputs. Passing them does not establish equivalence. Cost is generic gates × (1 + 0.15 × depth), with no physical timing, power or area measurement. Recorded scores used the historical clipped baseline ratio raised to 2.5, normalized across these two candidates only.

## Repeat with trusted operators

Use experiment commit `b3b3e2a42d6e5fa1f14e42e42cbcf0b056317663` (base `e31e172`). Follow the [workflow](../.github/workflows/distributed.yml) for Python 3.12.12, package pins and native tools. For a single-host run on Ubuntu 24.04 with Python 3.12 installed, from the repo root run

```bash
sudo apt-get update && sudo apt-get install -y yosys=0.33-5build2 yosys-abc=0.33-5build2 iverilog=12.0-2build2
python3.12 -m venv .venv
.venv/bin/pip install -e . bittensor==11.3.11 bittensor-core==0.1.18 httpx==0.29.0 fastapi==0.168.1 pydantic==2.14.4
export PYTHONHASHSEED=0
.venv/bin/python scripts/distributed.py control artifacts/pid-control
```

For separate machines use fresh directories and the same install on each.

1. The issuer exports a unique `ROUND` (for example `export ROUND=$(uuidgen)`) and runs `.venv/bin/python scripts/distributed.py issue round`. Send only `round/task.json` to both operators and the judge. Confirm the round and printed issuer address over a trusted channel.
2. Each operator exports `ROUND` and `ISSUER` with those values, then runs `.venv/bin/python scripts/distributed.py optimized round` or substitutes `evolutionary`. Return only the corresponding role JSON to the judge and confirm the printed address separately.
3. The judge exports the same `ROUND`, `ISSUER` and the two operator addresses as `OPTIMIZED` and `EVOLUTIONARY`. Place the three JSON files together under `round/` and run `.venv/bin/python scripts/distributed.py judge round`. Inspect `round/report.json`. Use only trusted inputs on disposable machines because the verifier runs native EDA tools.

For a hosted repeat in a public fork with Actions enabled, push the experiment commit as a new branch named `williamwxz/rtlforge-distributed` from the base, including the workflow and script changes. Rerun all jobs together so the attempt ID agrees. Action revisions are pinned. Runner images, apt and transitive Python versions can drift.

## Failure record and checks

The [first workflow](https://github.com/williamwxz/rtlforge-subnet/actions/runs/49435457251) stopped in both miner setup steps after installation. The log read `dpkg-query: no packages found matching berkeley-abc`. Ubuntu supplied `yosys-abc`. No responses were produced and the judge was skipped. This used 36 + 58 + 54 = 148 runner-seconds in 100 seconds of workflow wall time. The next commit corrected the package query and pinned the installed EDA versions. GitHub also warned about running the pinned Node 20 actions on Node 24.

The initial local test import failed under the pytest console entry point because `scripts` is outside the installed package. The test now loads the script by path. To check signature tampering, cross-round substitution, wrong role, wrong signer, request and response replay and archived result agreement on the evidence commit, install pytest and run

```bash
.venv/bin/python -m pytest -q tests/test_distributed.py
```

The archived test checks recorded signatures and compares RTL, structural hashes and weights. It trusts the recorded public addresses and reports. Use the workflow logs to check provenance separately. Re-running the judge recomputes verification and scores.

## Eight tasks per runner

[Batch run and logs](https://github.com/williamwxz/rtlforge-subnet/actions/runs/49436614040) · [Signed packets, reports and job records](distributed/batch/) · [Single-case workflow revision](https://github.com/williamwxz/rtlforge-subnet/blob/b3b3e2a42d6e5fa1f14e42e42cbcf0b056317663/.github/workflows/distributed.yml)

Provisioning dominated the comparison. Critical-path setup took 125 seconds. Excluding setup and transfers, distributed miner calls plus judging sum to roughly **4.66 s/task** ((16.991 + 20.254) / 8), versus **3.97 s/task** (31.758 / 8) in the warm central process including task preparation. Judge time alone differed by **37%** across VMs (20.254 vs 14.789 seconds). One observation cannot separate host variation from coordination effects. These runner-seconds include overlapping VM allocation and differ from the Mac CPU accounting in [the search experiment](COMPETITION_RESULTS.md).

**Batching reduced distributed runner time per validated task to 31.875 seconds, about 85% below the earlier single-case run. The central batch still required only 12.375 runner-seconds per task and finished sooner.** Use the central path for speed and cost on these inputs. Separate VMs demonstrate that independently executed solvers can submit work for common verification.

| Path | First decision | Last decision | Tasks/min through last decision | Total runner-seconds | Runner-seconds/task |
| --- | ---: | ---: | ---: | ---: | ---: |
| Distributed, setup included | 182.4 s | 199.7 s | 2.40 | 255 | 31.875 |
| Single host, setup included | 72.8 s | 99.6 s | 4.82 | 99 | 12.375 |

The two paths ran concurrently. Aggregate runner time was 354 s over 203 s of workflow wall time. The distributed total sums 33 s for issuance, 62 s for optimized, 85 s for evolutionary and 75 s for the judge. Distributed miner requests took 0.011 s and 16.980 s in total per strategy. Judging took 20.254 s including reference checks. About 162.5 s elapsed outside the longer miner's requests and judging, including setup, queueing, transfers and process overhead. The central path used about 67.9 s outside its warm process through the last decision. The respective job completions were 202 s and 102 s after workflow creation.

First and last are seconds from workflow creation (01:15:34 UTC) to each job's first and last flushed `validated` log, including provisioning. These measure the judge's local decisions. JSON reports are uploaded together after all eight, so no consumer receives a partial artifact. The warm control clock starts inside Python before challenge generation and signing. It reached its first decision in 4.924 s and its last in 31.758 s, including 16.900 s in miner calls and 14.789 s in judging. The control provisioning steps consumed 57 s. The balance of its 99 runner-seconds includes checkout, startup, uploads and cleanup.

The single-case run consumed 212 runner-seconds including a 5.791 s control process on the judge (roughly 206 runner-seconds without that process). Its first and only distributed result took about 161.6 s. Setup on its critical path took 126 s for setup-python plus Tools, counting issuer, slower miner and judge. The single-case run and batch have different task mixes, VM allocations and installation times. Their comparison is descriptive. The control paired with this batch is the direct comparison.

The standard public Linux jobs incurred no expected compute charges. Runner-seconds measure occupied VM time, including overlapping jobs, without billing rounding. Timing is one observation per path. This experiment does not establish recurring latency or throughput under a steady workload.

[Job records](distributed/batch/jobs.json) show 23 s of Python and tool setup for issuance, 49 s for optimized, 54 s for evolutionary and 48 s for judging. The slower miner sets the barrier. That is 125 s of critical-path setup, or 15.625 s allocated per case, and 174 s of aggregate provisioning. Provisioning itself barely changed. Each miner's full response file must be available before the judge can start. This is the main tradeoff for using one transfer per batch.

### Correctness and proxy cost

Each task requires a passing reference and two independently checked submissions. The 16 distributed RTL files matched the corresponding central files byte for byte. In both paths all 16 passed 80 vectors each, with identical structural fingerprints, costs and normalized weights. No structural duplicates were observed. Both paths rejected 16 identical HTTP request replays and 16 resubmitted envelopes apiece. All 26 evolutionary candidate syntheses per path returned costs. Search won six cases. The direct optimizer won both CRC cases, including epoch 3 where score clipping gave both the same weight. Under the old cap of 25, savings above about 3.62× tied. Linux Yosys 0.33 results cannot be mixed with macOS 0.71+post costs or fingerprints. Validators must pin the same toolchain.

| Epoch | Family | Reference | Optimized | Evolutionary |
| ---: | --- | ---: | ---: | ---: |
| 0 | PID | 13,574.55 | 9,093.20 | 6,631.25 |
| 1 | FIR | 23,020.60 | 13,326.95 | 10,213.95 |
| 2 | MAC | 10,846.70 | 8,195.00 | 7,656.95 |
| 3 | CRC | 586.30 | 84.00 | 85.75 |
| 4 | PID | 17,995.50 | 9,354.80 | 6,472.10 |
| 5 | FIR | 18,336.00 | 10,125.80 | 8,428.40 |
| 6 | MAC | 12,734.60 | 10,184.40 | 9,114.00 |
| 7 | CRC | 77.55 | 41.60 | 44.80 |

### What changed

One issuer, two miners and one judge each provision once. The issuer signs eight tasks. Each miner processes the ordered list and uploads one signed response per task in a single file. The judge waits for both files and checks each case in order. A fifth VM starts independently and runs the same two strategies serially for each case, immediately verifying both before starting the next. This measures the single-host control with its own cold setup and with the process already loaded. Both paths use the same four-vCPU runner class per job, package pins, request budget and correctness checks. The distributed path consumes more VMs.

Epoch 0 retains the Testnet PID input above. Epochs 1 through 7 use `0xrtlforge2026_demo_{epoch}` with decimal epoch, in order FIR, MAC, CRC, PID, FIR, MAC, CRC. All parameters are in [task.json](distributed/batch/task.json). Each signed spec must match the independently regenerated case at its position. Every response must bind to that exact signed task, expected role and identity. Each job creates fresh in-memory identities, one miner key per role across the batch. The control uses a distinct issuer and a separate round suffix. No RTL or synthesis result is cached. Nonce state is local to each miner app. The harness checks both HTTP replay and replay of each signed envelope. It rejects missing slots and cross-case substitutions.

### Repeat the batch

Use commit `be1b8a8ec30ad0efce28a32bebb38fcb718f79aa` and the same environment as above. Append `--batch` to every command in the separate-operator instructions. Use a fresh round ID each time. To reproduce the central computation alone run

```bash
.venv/bin/python scripts/distributed.py control artifacts/eight --batch
```

The current branch workflow selects the batch. For a hosted repeat in a public fork push the batch experiment commit to the same dedicated branch name, including its workflow change. The original single-task CLI remains the default without the flag. On the evidence commit, `.venv/bin/python -m pytest -q tests/test_distributed.py` checks the archived files against logged hashes and verifies the signatures and bindings. The tests trust the archived logs. The live job links let reviewers cross-check the records.
