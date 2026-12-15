# What sealed rounds protect

A miner that waits to see a rival's answer cannot claim it in the same round. **Three identities that know a design in advance can still take 75% of its allocation against one honest co-discoverer.** A valid opening binds particular bytes to a prior commitment under the assumptions below. It cannot establish authorship or independent operation.

This change runs in the local miner, validator and dashboard. The [three-tier scorer](MECHANISM_SPEC.md) and equal split within a fingerprint are unchanged. The [preference experiment](DIVERSITY_RESULTS.md) stays offline. The controls below ran locally. After the 14 December PID vote, the [15 December FIR round](TESTNET_PROOF.md) used sealed submissions on localhost and finalized the resulting vote on Testnet 723. Only weights went on chain. No miner payout was demonstrated.

## How a round closes

1. The [validator](../rtlforge/validator/validator.py) generates a fresh 256-bit round token even for repeated public challenges. The round includes the full public spec and absolute commitment and reveal deadlines in Unix nanoseconds. The validator signs each HTTP POST via Bittensor `btauth/1`, binding the method, phase path, receiver, fresh request nonce and body.
2. The [miner](../rtlforge/miner/server.py) accepts one configured validator. It solves once, creates a private random 256-bit nonce and keeps the exact RTL and nonce locally. Only a signed digest returns from `/commit`. There is no `/solve` route. Health reports service and identity metadata only.
3. The validator freezes a tuple of authenticated responses before any reveal. It waits for all commitments or the common deadline when some are missing. With none it can finish empty. It requests `/reveal` once per accepted commitment, including the round and that miner's digest. Only the designated signer can request the matching opening. The miner consumes it before replying.
4. Both responses use SR25519 signatures over distinct [canonical frames](../rtlforge/sealed.py). Each binding is SHA-256 of a compact JSON array containing version, domain, validator and miner addresses, then hex SHA-256 hashes of the request and payload. Frame bytes use sorted compact UTF-8 JSON. The commitment binds the round to the opening under its own domain. No whitespace, comment or line-ending normalization occurs before commitment checking.
5. Only timely, authentic openings matching their own commitments enter fresh source and mapped-graph checks. Failed exchanges earn zero. No plaintext retry exists. The dashboard serves the previous closed snapshot until scoring and weight calculation finish. It then publishes results including RTL, never the private opening nonce. New dashboard keys start a new moving average.

## Acceptance evidence

[Recorded counts and times](../experiments/sealed/results.json) come from the [local runner](../experiments/sealed/check.py). It regenerated all 312 submitted RTL strings on 48 frozen tasks, checked their source digests and exercised the validator's actual collection code with signed messages over mock HTTP. It reused archived verified measurements **only in this replay**. It did not rerun EDA on those 48 tasks. The separate TCP round below performed fresh verification. Exact comparisons use unrounded production scores, including zero entries.

| Control | Observation |
|---|---|
| 1. Late copy | Three outsiders placed first with no commitment received no reveal requests. All original raw and normalized scores matched on 48/48. Committing unrelated bytes and then opening the leader's RTL also gave zero gain. |
| 2. Mismatch | All 264 attempted substitutions by other submitters failed. Across 1,728 ordered pairs including abstainers, zero rounds showed a pair gain above 1e−12. If a member sacrificed its own answer, the remaining scores matched withholding it exactly. The historical unsealed probes gained on 47 rounds each for copy-first and pair-copy. |
| 3. Binding | Replaying another key's signature or signing a copied digest under one's own key fails authentication or opening. Altered source, nonce, challenge, token, validator and phase also fail. |
| 4. Ordering | A stalled commit cannot join the frozen set. A late reveal and wrong opening leave the timely valid miner at 100%. |
| 5. Convergence | Two valid claims split one fingerprint exactly in half in either order. |
| 6. Self-cloning | Adding three valid clones preserved the leader group's raw and normalized totals exactly on all 48 tasks. |
| 7. Residual tie | Four signed claims on one design earned 25% each. Three coordinated identities received 75% with unchanged total raw credit. |
| 8. Inflation | No round increased total raw credit in the tested controls. |
| 9. No winner | One archived task paid nobody. Invalid or missing answers cannot retain prior proposal weights. An all-missing round returned empty UID and weight lists. |
| 10. Honest regression | Every miner's raw and normalized scores matched on 48/48 tasks with 47 paying rounds. |
| 11. Disclosure | While scoring was paused, dashboard HTTP output was unchanged and the telemetry file absent. Tests also check the digest-only response, old route removal, logs, repeated requests, overrun and server shutdown. |

## Measured overhead

One operator ran four persistent Optimized miners in localhost threads on Apple silicon with ephemeral keys. Ten collections on PID epoch 0, public seed `block_8662294_netuid_723`, used a shared HTTP client. Median elapsed times were **2.305 ms** for commit including solving, **2.051 ms** for reveal and **4.391 ms** for both phases together. Median collection CPU was 4.765 ms. The separate full epoch used 4,316 samples per design and took **2.331 s wall, 2.316 s CPU** including child tools. The 11 collections made 44 commit and 44 reveal requests. The raw arrays give wall and CPU seconds per collection and alternating commit/reveal phases for the ten collection trials.

Each participating miner adds a second exchange and the round has a barrier. Phase times do not measure a paired speed difference against the old protocol. Remote operators, congestion and WAN latency were not tested. The historical distributed artifact script uses separate single-miner sessions and cannot demonstrate a common multi-miner barrier.

## Operating limits

- One trusted validator controls the freeze. A malicious validator, collusion before the freeze, public solvers and prior published answers remain risks. Signed HTTP provides authentication only. Use protected transport outside trusted loopback. No distributed consensus on a freeze was tested.
- The validator accepts up to 256 targets, excludes conflicting UIDs and hotkeys, and uses 16 workers per phase with 32 outstanding exchanges per validator. The default phase budget is 15 seconds (25 in the demo, maximum 60). Absolute deadlines require synchronized clocks. Monotonic time also limits collection. Slow peers can consume the window. Late results cannot change the frozen set.
- Each miner keeps at most 128 round slots including consumed tombstones through expiry and 2,048 request nonces for 60 seconds. State is process-local and volatile. Use one worker. Restart or replication requires durable shared replay protection. Requests are capped at 32 KiB and source at 256 KiB. One solver runs at a time. An overrun cannot open or earn credit, but Python cannot forcibly stop a stuck worker thread. Use trusted bounded solvers and process isolation before public operation.
- The verifier samples inputs. This protocol supplies neither all-input proof nor post-route verification.

## Repeat locally

Use the [pinned tools](VALIDATOR_HARDENING.md). The recorded run used Python 3.12.16, Icarus 13.0 and Yosys `5628c13240`. Run from the repository root with loopback enabled. Times, keys and private samples vary.

```sh
PYTHONHASHSEED=0 .venv/bin/python -m experiments.sealed.check
PYTHONHASHSEED=0 .venv/bin/pytest -q tests experiments
.venv/bin/ruff check .
```

See the [protocol regressions](../tests/test_sealed.py) and [authentication tests](../tests/test_btauth_e2e.py). The two frozen contributor files retain their original bytes, with one file-specific lint exception each in [pyproject.toml](../pyproject.toml).

The integrated local run passed 120 tests and 42 subtests in 103.32 s. Starlette warned about deprecated TestClient use of httpx. Repository-wide Ruff passed.
