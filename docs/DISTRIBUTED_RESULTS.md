# One PID round across GitHub-hosted VMs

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

Inputs and output are signed 16-bit values. Gains are 10 bits. Compute `478*err + 144*err_integ + 154*(err - err_prev)`, arithmetic shift right by six, clamp to [−23354, 27487]. The 80 deterministic vectors are reproducible from public inputs. Passing them does not establish equivalence. Cost is generic gates × (1 + 0.15 × depth), with no physical timing, power or area measurement. Scores use the repository's clipped baseline ratio raised to 2.5, normalized across these two candidates only.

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
