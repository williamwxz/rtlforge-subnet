# RTLForge — Subtensor Localnet End-to-End On-Chain Proof

This is a historical localnet run under the previous verifier and scoring rules. The [15 December Testnet vote](TESTNET_PROOF.md) followed separate sealed checks on localhost under the newer policy.

**Date:** 2026-12-14  
**Command:** `./scripts/localnet_e2e.sh` (exit code `0`)  
**Node Image:** `ghcr.io/raofoundation/subtensor-localnet:latest` (`linux/arm64` native, Docker `29.9.2`)  
**SDK:** `bittensor 11.3.11` (`btauth/1` signed HTTP + `bt.Subtensor` + `bt.metagraph.fetch` + `bt.SetWeights`)

---

## 1. On-Chain Lifecycle Evidence (All Extrinsics Succeeded)

| Step | Extrinsic / Action | Block / ID | Block Hash | Result |
| :--- | :--- | :---: | :--- | :---: |
| 1 | `RegisterSubnet` (`//Alice` owner) | `netuid=2`, `extrinsic 29-0002` | `0xd475c3fb32245463a9e57d869ac2031ed67e189cd43a346d9e5e2559e24cb173` | `Success` |
| 2 | `SetHyperparameter(commit_reveal_weights_enabled=False)` | `block 40` | — | `Success` |
| 3 | `BurnedRegister` (Validator + 3 Miners, MEV-shielded) | `netuid=2` | `0xee1d50cb...`, `0x4dc69b1e...`, `0xb5a448af...`, `0xfaa3d6df...` | `Success` (4/4) |
| 4 | `StartCall(netuid=2)` (Activate emissions) | `netuid=2` | `0xed964e45b44bb24306140af18aef2b5a385fb1a04b52937b9fbac674b8f46964` | `Success` |
| 5 | `AddStake(validator, 50 TAO)` | `netuid=2` | `0x55f2e01347ac69b253fd6e93775ada2728a334544eb34b4e141bbdb378543c98` | `Success` |
| 6 | `ServeAxon` (3 live `btauth/1` FastAPI miners) | `netuid=2` | `0xbb22b86d...`, `0xcd491115...`, `0x538c4138...` | `Success` (3/3) |
| 7 | `SetWeights(netuid=2, uids=[2,3,4], weights=[...])` | `extrinsic 231-0002` | `0xe41b6a2a8c9525951c86e9d3a28366af8ee14686572db10256e64c2d731042ad` | `Success` |

---

## 2. Local Yosys proxy Verification & On-Chain Weights (`netuid=2`)

- **Challenge:** `crc_engine_e0_b8dd59ac8d` (`crc_engine`, baseline `65 gates / 14 depth / proxy 201.5`)
- **Validator Discovery:** Live `bt.metagraph.fetch(client, 2)` discovered all 3 miner hotkeys and advertised ports (`198.51.100.1:{63422, 63497, 63581}`), queried each over SR25519 `btauth/1` signed HTTP, checked simulation vectors in `iverilog/vvp` + measured generic-gate proxy cost in `yosys/abc`, and submitted `bt.SetWeights` on-chain.

| UID | Role / Solver | Public Hotkey (SS58) | Yosys (`G / D / proxy`) | Submitted Weight | On-Chain `Weights[2, 1]` (`u16`) | Post-Tempo Alpha Stake (Block 237) |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: |
| `0` | Subnet Owner (`//Alice`) | `5FBy7nNZZ3gBHSPdNQh8msKHxG1yf9pzrCDrnSXphZhJug2P` | — | — | — | `9.092010076β` (`vpermit=True`) |
| `1` | RTLForge Validator | `5E1VgK4vkeGcrfmHqwYbn8JywBpDUsi8RAYAMLndFTk577oZ` | — | — | — | `75.603182431β` (`vpermit=True`) |
| `2` | **`evolutionary_yosys_search`** | `5CMHRwtmqWwQxQGVmh7i5LJhVdshXjviV4JseHTWgG668TWy` | **`81 / 5 / 141.75`** (`-29.7%`) | **`0.424464`** | **`(2, 65535)`** | **`1.740308944β`** |
| `3` | **`optimized_rtl_synth`** | `5FC8898Uf9pvRBoyzQLVrmdDuermWpwgHfhC7RhNZ9si86rn` | `83 / 5 / 145.25` (`-27.9%`) | `0.399354` | `(3, 61658)` | `1.637353610β` |
| `4` | `baseline_behavioral` | `5EqZ22JDbxAvVFwzK2NhYEsPYDbMBoW5f7XYFW21xDjd1MDZ` | `65 / 14 / 201.50` (`0.0%`) | `0.176182` | `(4, 27202)` | `0.722360326β` |

### Verified On-Chain Storage Readback
```text
SubtensorModule.Weights[2, 1] = [(2, 65535), (3, 61658), (4, 27202)]
```
The Docker localnet recorded post-tempo alpha stakes in the same order as the submitted weights (`UID 2: 1.740β > UID 3: 1.637β > UID 4: 0.722β`). This is separate from testnet 723 and provides no evidence of a testnet payout. All ephemeral `/tmp/rtlforge-localnet-wallets` and Docker containers were cleanly torn down after verification.
