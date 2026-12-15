# RTLForge on Bittensor Testnet · NetUID 723

**15 December 2026 UTC · FIR filter.** Owner validator UID 0 signed `SetWeights` transaction **`8664249-0006`**. The finalized row for UID 0 contained only `[(2, 65535)]`. The [14 December PID vote](#historical-pid-vote) used an earlier scoring rule and is preserved below.

## Off-chain design checks

One operator ran a single validator and two registered miners on localhost using [release 69e95b6](https://github.com/williamwxz/rtlforge-subnet/commit/69e95b621f6a432cf3ca72bd6cccb669613a6b61) and Bittensor 11.3.11. The metagraph supplied seed `block_8664243_netuid_723`. Epoch 0 selected `fir_filter_e0_2290511011` automatically. All three identities had validator permits and UID 1's earlier cooldown had elapsed. UID 0 retained the signing role.

From 06:11:30.433 to 06:11:33.190 UTC the validator ran `sealed-sampled-top3-v1`. It [froze both signed commitments](SEALED_ROUNDS.md) before requesting either opening. Both miners revealed matching code. The validator tested each Verilog source and its exact mapped circuit on the same **4,197 inputs**, including 4,096 fresh private cases. Both designs passed. Sampling can miss bugs.

| Registered miner | Generic gates | Logic depth | Proxy cost | Raw score | Weight |
| --- | ---: | ---: | ---: | ---: | ---: |
| UID 1 · baseline | 1,599 | 56 | 15,030.6 | 0 | 0% |
| UID 2 · evolutionary search | 1,133 | 46 | 8,950.7 | 0.104064 | 100% |

Cost = gates × (1 + 0.15 × depth). The reduction was **1 − 8,950.7 / 15,030.6 = 40.45%** on this filter. UID 1 matched the reference. Only UID 2 strictly improved on it, so its [first-tier score](MECHANISM_SPEC.md) was the fractional reduction raised to 2.5. Normalizing the only positive score gave weight 1.0.

The [private V3 walkthrough](DEMO_SCRIPT.md) also shows a separate four-miner dashboard replay with different IDs. Neither experiment establishes physical power, timing, area, independent operators or a network cost advantage.

## On-chain vote

The validator sent one direct weight update. Chain weight timelocking was disabled. The miner commitments, openings, private tests, gate counts and scoring stayed off chain. The public record verifies the vote and does not establish a miner payout.

| Evidence | Value |
| --- | --- |
| Extrinsic | `8664249-0006` · block 8,664,249, index 6 |
| Block time | 15 December 2026, 06:12:36.001 UTC |
| Canonical block hash | `0x05e3c47474c0766d0b66741b34651a674d2d7ccc04d92aa8a177278c81e29c3c` |
| Finality | Canonical hash confirmed at finalized head 8,664,250 |
| Events | `SubtensorModule.WeightsSet(723, 0)`, zero fee and tip, `System.ExtrinsicSuccess` |
| `Weights[723, 0]` at 8,664,248 | `[(1, 16099), (2, 65535)]` |
| `Weights[723, 0]` at 8,664,249 | `[(2, 65535)]` · destination UID 2, full weight in unsigned 16-bit units |
| Other signer rows at 8,664,249 | `Weights[723, 1]` and `Weights[723, 2]` both empty |

## Verify the finalized block

After [installation](../README.md), run this read-only check from the repository root. It needs no wallet. It compares the prior block with the canonical vote block and checks the events at index 6. A head-only query can return different values after later votes. If the endpoint has pruned historical state, use an archive endpoint for **Bittensor Testnet** and keep the same expected hash.

```bash
.venv/bin/python - <<'PY'
import json
import bittensor as bt
from websockets.sync.client import connect

url = "wss://test.finney.opentensor.ai:443"
height = 8664249
expected = "0x05e3c47474c0766d0b66741b34651a674d2d7ccc04d92aa8a177278c81e29c3c"
with connect(url) as ws:
    ws.send(json.dumps(dict(jsonrpc="2.0", id=1, method="chain_getBlockHash",
                            params=[height])))
    assert json.loads(ws.recv(timeout=20))["result"] == expected

with bt.Subtensor(url, fallback_endpoints=[], archive_endpoints=[]) as sub:
    assert sub.finalized_block >= height
    weights = ("SubtensorModule", "Weights")
    before = sub.query(weights, [723, 0], block=height - 1)
    after = [sub.query(weights, [723, uid], block_hash=expected) for uid in range(3)]
    print(before, after)
    assert before == [(1, 16099), (2, 65535)]
    assert after == [[(2, 65535)], [], []]
    events = sub.query(("System", "Events"), [], block_hash=expected)
    vote = [e for e in events if e["extrinsic_idx"] == 6]
    assert any(e["module_id"] == "SubtensorModule" and e["event_id"] == "WeightsSet"
               and tuple(e["attributes"]) == (723, 0) for e in vote)
    assert any(e["module_id"] == "System" and e["event_id"] == "ExtrinsicSuccess"
               for e in vote)
    print("Verified", height, expected, sub.timestamp(height))
PY
```

## Historical PID vote

On 14 December 2026, `8662296-0006` used 80 public inputs, first-received duplicate priority and clipped proportional weights. A matching baseline could earn credit. It predates [private sampling and strict improvement](VALIDATOR_HARDENING.md). The following deployment details, balances, transport and calculations describe that earlier run.

- **Network:** Bittensor Testnet (`wss://test.finney.opentensor.ai:443`)
- **Recorded Testnet NetUID:** **`723`** (`RTLForge`)
- **Deployment status:** `started` (`pool emission: on`, `neurons: 3/256`, `burn: τ0.000500000`)
- **Deployment Date:** 2026-12-14
- **SDK:** `bittensor 11.3.11` native (`btauth/1` signed HTTP + `bt.Subtensor` + `bt.metagraph.fetch` + `bt.SetWeights`)
- **Repository:** `https://github.com/williamwxz/rtlforge-subnet`

---

### Earlier read-only recheck · 2026-12-15 00:59:33–00:59:38 UTC

At 16:59 Pacific on 14 December, `btcli --network test subnet show 723` returned RTLForge, started, pool emission on, 3/256 neurons and registration block 8,662,190. The SDK returned the following values from `SubtensorModule.Weights`.

| Key | Readback |
| --- | --- |
| `[723, 0]` | `[(1, 16099), (2, 65535)]` |
| `[723, 1]` | `[]` |
| `[723, 2]` | `[]` |

This snapshot preceded the FIR vote by over five hours. The deployment record below preserves the original transactions and balances. Pool emission status and a finalized vote do not demonstrate testnet miner payouts or continuous miner uptime.

**Scope.** One operator ran all three neurons on the same machine. Both miners used localhost. The on-chain identity uses the phrase “Yosys PPA verification”. Here and in the legacy telemetry field `ppa_cost`, this means a generic-gate count and logic-depth proxy only. The experiment measured no physical power, timing or area. Simulation checked sampled inputs.

### 1. Public Testnet Identities & Exact Weight Attribution

| UID | Local Wallet Name | Public Coldkey (SS58) | Public Hotkey (SS58) | On-Chain Stake (Block 8662302) | Role in Verified Epoch (`8662296-0006`) |
| :---: | :--- | :--- | :--- | :---: | :--- |
| **`0`** | `rtlforge_owner` | `5CPDcnXZJH5pgy3jj9wuRMTUYX9SHVAULcUj4H91NvrWAs7G` | `5DFNdnNtPnwRd8yq7J4Jh6bDFEyxcypBKEmUqd4BJqEXvin9` | `7,326.759763288 alpha` | **Weight-submitting validator (`Weights[723, 0]`)** & subnet owner |
| `1` | `rtlforge_validator` | `5DcR8ZuaCSThT9bNRqbnErizFLHNyu4sKskL3mve7rJvW4yY` | `5Dkyvefr9uwxDxdBrpPHaaJ1379HkQJzveDc674UqCWCSTz1` | `493.601185852 alpha` | Staked validator neuron; acted as scored **BaselineSolver** peer (`axon 198.51.100.1:51388`) |
| `2` | `rtlforge_miner` | `5HNgQ6buyURciSKFFXmQi1s4LeP2JS9Frxgv6nMfMCn56Mu4` | `5EeFFifM37RC1DgJYRupr2yZcmAMqYJs7DnihutNB6xvZS34` | `0.000000000 alpha` | Scored **EvolutionarySolver** miner (`axon 198.51.100.1:51043`) |

> At block 8,662,302, UID 1 held 493.60 subnet alpha following a 0.35 tTAO stake purchase. The quantity of alpha and its tTAO valuation use different units.

#### Signer and rate limit

The update to `SubtensorModule.Weights[723, 0]` was signed and submitted by **`UID 0`** (`rtlforge_owner`, hotkey `5DFNdnNtPnwRd8yq7J4Jh6bDFEyxcypBKEmUqd4BJqEXvin9`), **not** `UID 1` (`rtlforge_validator`, hotkey `5Dkyvefr9uwxDxdBrpPHaaJ1379HkQJzveDc674UqCWCSTz1`). Registered validator `UID 1` was newly burn-registered at block `8662246` and remained inside the 100-block `WeightsSetRateLimit` window until block `8662346` (`SubtensorModule.Weights[723, 1] = []`). `UID 0` had registered with the subnet at block `8662190`, cleared the 100-block rate limit at block `8662290`, and submitted finalized `SetWeights` at block `8662296` (`8662296-0006`) scoring `UID 1` and `UID 2`.

---

### 2. Finalized Testnet Extrinsics & Block Evidence

| Step | Extrinsic | Extrinsic ID | Finalized Block Hash | Result |
| :--- | :--- | :---: | :--- | :---: |
| 1 | `RegisterSubnet` (`netuid=723`, `1.000 tTAO`) | `8662190-0007` | `0xf93cd9cb94fe7aa80b2edc0bdc72dbb704b58b412551359082062d33469189fc` | `Success` |
| 2 | `SetSubnetIdentity` (`RTLForge` + GitHub URL) | `8662193-0007` | `0x4e42ea475cb8cdbe62c021ffab0eab472a373342776b5d54b5e3ccfa0b60953b` | `Success` |
| 3 | `SetHyperparameter(commit_reveal_weights_enabled=False)` | `8662196-0007` | `0xf046ad2d19d454be6d42548110216d2f42a390591b27dced6461219510e4c2a4` | `Success` |
| 4 | `StartCall(netuid=723)` (Activate emissions) | `8662199-0006` | `0x439f21e5561e319e4f90a6a59daa932f6736f095badf611035ec9543c80099f2` | `Success` |
| 5 | `Transfer` (`0.45 tTAO` -> validator, `0.15 tTAO` -> miner) | `8662202-0006`, `8662205-0006` | `0xee040008...`, `0x0719e744...` | `Success` |
| 6 | `SetHyperparameter` (`min_burn=500000`, `min_allowed_weights=1`, `burn_half_life=1`) | `8662225-0008`, `8662231-0008`, `8662237-0009` | `0xc8f900dc...`, `0x13115c28...`, `0x51157d86...` | `Success` |
| 7 | `BurnedRegister(rtlforge_validator)` -> `UID 1` | `8662246-0008` | `0x93975766bf99dca9e6d8f57352b2f453d77ca14dd98e5b7e73ee4dd2fcf24e80` | `Success` |
| 8 | `BurnedRegister(rtlforge_miner)` -> `UID 2` | `8662250-0009` | `0x8785c119c0ded68b6030fe77520166b43ae21d7beeae51a5f0134e5ebfd299db` | `Success` |
| 9 | `AddStake(rtlforge_validator, 0.35 tTAO)` | `8662256-0010` | `0x15f850e3ba5a30fad1b202620e5b715552cc5dc32d96214c5916fb664eda0821` | `Success` |
| 10 | `ServeAxon` (`UID 2` port `51043`, `UID 1` port `51388`) | `8662259-0007`, `8662292-0006` | `0x3556b161...`, `0x2b87ac7a...` | `Success` |
| 11 | **`SetWeights` by `UID 0` (`rtlforge_owner`)** (`uids=[1, 2]`, `weights=[0.197206, 0.802794]`) | **`8662296-0006`** | **`0x64bd6e39d5de4c332bedcc8d509a240d7aeb701d1baf75ecdefead5c50c974cb`** | **`Success`** |

---

### 3. Execution Boundary: On-Chain Network vs. Local Off-Chain Steps

| Step | Execution Location | Details |
| :--- | :--- | :--- |
| Subnet creation, identity, activation, neuron registrations, staking, `ServeAxon` | **Live Bittensor Testnet (`wss://test.finney.opentensor.ai:443`)** | All 11+ extrinsics finalized on-chain on `NetUID 723`. |
| Metagraph discovery (`bt.metagraph.fetch(client, 723)`) | **Live Bittensor Testnet** | Validator `UID 0` fetched live UIDs, hotkeys, and advertised ports (`51388`, `51043`) from chain state. |
| FastAPI `/solve` HTTP transport (`btauth/1`) | **Localhost (`127.0.0.1:{51388, 51043}`)** | Because the test workstation sits behind NAT without a public inbound IP, miners advertised `198.51.100.1:<port>` on-chain and `run_subtensor_epoch` used `axon_host_override="127.0.0.1"` while verifying real SR25519 `btauth/1` signatures bound to each neuron's real on-chain Testnet hotkey. |
| Challenge generation, `iverilog`/`vvp` simulation, `yosys`/`abc` synthesis, WL hashing, proxy scoring | **Local validator host (off-chain, single-operator run)** | Deterministic EDA verification runs off-chain on validator nodes; only final weights go on-chain. |
| `bt.SetWeights` submission & `SubtensorModule.Weights` storage | **Live Bittensor Testnet** | Signed by `UID 0` (`rtlforge_owner` hotkey `5DFNdnNt...`), finalized at `8662296-0006`. |

---

### 4. Historical PID Scoring & Exact Translation to On-Chain `u16` Weights

- **Challenge:** `pid_datapath_e0_043b024300` (`pid_datapath`, baseline `1259 gates / 65 depth`)
- **Generic-gate proxy cost:** $C = G \cdot (1 + 0.15 \cdot D)$
  - Reference baseline: $C_{\text{base}} = 1259 \times (1 + 0.15 \times 65) = 13534.25$
- **Pareto Reward Curve ($\gamma = 2.5$):** $S_i = \operatorname{clip}\!\left((C_{\text{base}} / C_i)^{2.5},\; 0.05,\; 25.0\right)$
  - `UID 1` (`baseline_behavioral`): $C_1 = 13534.25 \Rightarrow r_1 = 1.000000 \Rightarrow S_1 = 1.000000$
  - `UID 2` (`evolutionary_yosys_search`): $C_2 = 996 \times (1 + 0.15 \times 45) = 7719.00$ (**-43.0% / 1.75x**) $\Rightarrow r_2 = 13534.25 / 7719.00 \approx 1.75336831 \Rightarrow S_2 = (13534.25 / 7719.00)^{2.5} = 4.070829$
- **Normalized Float Weights:**
  - $w_1 = \dfrac{1.000000}{1.000000 + 4.070829} = 0.197206$
  - $w_2 = \dfrac{4.070829}{1.000000 + 4.070829} = 0.802794$
- **Bittensor `u16` Max-Normalized Quantization (`U16_MAX = 65535`):**
  - `UID 2`: $\operatorname{round}(65535 \times 0.802794 / 0.802794) = \mathbf{65535}$
  - `UID 1`: $\operatorname{round}(65535 \times 0.197206 / 0.802794) = \mathbf{16099}$

| UID | Solver | Public Hotkey | Sim (`iverilog`) | Yosys (`G / D / proxy`) | WL Structural Hash | Raw Score $S_i$ | Float Weight $w_i$ | On-Chain `Weights[723, 0]` (`u16`) |
| :---: | :--- | :--- | :---: | :---: | :--- | :---: | :---: | :---: |
| `1` | `baseline_behavioral` | `5Dkyvefr...WCSTz1` | `PASS` | `1259 / 65 / 13534.25` | `ee008ca1de335e8f` | `1.000000` | `0.197206` | **`16099`** |
| `2` | **`evolutionary_yosys_search`** | `5EeFFifM...xvZS34` | **`PASS`** | **`996 / 45 / 7719.00`** | `c76bb0f2a2e58110` | **`4.070829`** | **`0.802794`** | **`65535`** |

#### Historical PID storage readback (`wss://test.finney.opentensor.ai:443`)
```text
SubtensorModule.Weights[723, 0] = [(1, 16099), (2, 65535)]   # Submitted by UID 0 (rtlforge_owner)
SubtensorModule.Weights[723, 1] = []                         # UID 1 (rtlforge_validator) did not submit weights
SubtensorModule.Weights[723, 2] = []                         # UID 2 (rtlforge_miner)
```

#### Remaining Testnet Balances (Block `8662302`–`8662303`)
- `rtlforge_owner`: `τ1.397` free (`total_value: τ1.397`)
- `rtlforge_validator`: `τ0.095` free + `τ0.472` estimated value of 493.60 subnet alpha (`total_value: τ0.567`)
- `rtlforge_miner`: `τ0.148` free (`total_value: τ0.148`)

---

## Inspect current state

These read-only commands query the latest state. For the FIR vote use the [block-specific check](#verify-the-finalized-block) above.

```bash
btcli --network test subnet show 723
btcli --network test subnet metagraph 723
btcli --network test subnet hyperparameters 723
```

```python
import bittensor as bt
with bt.Subtensor("test") as sub:
    for uid in range(3):
        print(uid, sub.query(bt.storage.SubtensorModule.Weights, [723, uid]))
```
