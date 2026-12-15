# RTLForge submission kit

[2026 Bittensor Global Hackathon](https://www.hackquest.io/hackathons/2026-Bittensor-Global-Hackathon) · Prepared for review. No submission or video publication is implied.

## Form fields

| Field | Copy |
| --- | --- |
| Project | RTLForge |
| Track | Track 1 — Build a Subnet |
| Tagline | Miners compete to design smaller circuits. Validators test their Verilog and score the resulting logic. |
| Repository and setup | https://github.com/williamwxz/rtlforge-subnet |
| Testnet NetUID | 723 |
| Deployment evidence | https://github.com/williamwxz/rtlforge-subnet/blob/main/docs/TESTNET_PROOF.md |
| Written pitch | https://github.com/williamwxz/rtlforge-subnet/blob/main/docs/GTM_PITCH.md |
| Technical documentation | https://github.com/williamwxz/rtlforge-subnet/blob/main/docs/MECHANISM_SPEC.md |
| Technology | Python, Bittensor 11.3.11, signed HTTP (btauth/1), FastAPI, Icarus Verilog, Yosys and ABC |
| License | MIT |

## Short description

RTLForge helps hardware teams choose which circuit designs to take into physical layout. Miners submit different ways to implement the same function in Verilog. A validator tests each design, groups matching designs and scores the number and depth of logic gates. On one motor controller challenge, the winning design cut this proxy cost by 43%. Bittensor testnet subnet 723 recorded the validator’s vote.

## Prototype and results

A robotics engineer may have several ways to compute the same motor command. Which version deserves a costly layout run? RTLForge lets solver authors try different approaches under a common test. For example, one design uses multiplication while another combines shifts and additions. The dashboard lets engineers compare the source, gate breakdown and reasons for rejection.

Icarus Verilog checks outputs on generated inputs. Yosys and ABC map passing designs to generic gates. Cost equals gate count × (1 + 0.15 × logic depth). The current local validator adds 4,096 fresh private samples and deterministic boundaries. It accepts one module with the specified ports. Both the source and the exact generic gates being scored must produce the expected answers on the same inputs. This sampled check leaves all-input and post-route correctness open. Only designs that pass and beat the reference qualify. The three cheapest distinct costs receive ranked credit, shared across matching fingerprints. The local validator [freezes signed commitments](SEALED_ROUNDS.md) before requesting any source. Three identities that know the same design in advance can still take 75% of its credit against one honest claimant. The finalized vote and private V2 predate these changes. The sealed protocol has only been tested locally. Bittensor gives participating solvers a shared registry and validators a public way to record relative weights.

On one testnet PID controller, the reference used 1,259 gates at depth 65. A small template sweep called Evolutionary found 996 gates at depth 45. Proxy cost fell from 13,534.25 to 7,719.00. Under the old public tests and clipped scoring, the normalized weights were 19.72% for the baseline and 80.28% for search. This is one example. Simulation samples inputs, and the proxy measures neither physical power, timing nor area.

One operator ran all three neurons on one machine. The two miners communicated over localhost. The UID 1 validator wallet acted as the baseline miner and was inside the 100-block rate limit. UID 2 ran evolutionary search. Owner UID 0 signed SetWeights transaction 8662296-0006. The recorded weights were [(1, 16099), (2, 65535)]. This demonstrates a finalized vote. No testnet miner payout or independent operator participation was demonstrated.

On [one PID challenge with two placement and routing seeds](SHIFT_ADD_RESULTS.md), Fable’s direct shift-add design met both 3.0 and 1.7 ns targets with the lowest cell area and estimated power among three designs. The template sweep had 27–37 ps more setup margin at 3.0 ns. Direct had 7–9 ps more at 1.7 ns, where the baseline missed setup. The all-input proof covers combinational RTL only. Routed netlists remain unproved. These are predictive, single-corner estimates. A centralized team could also try the same designs.

In a [signed local experiment](VALIDATOR_HARDENING.md), Direct ranked first with 83.17% of the proposed weight. [Four of five PID comparisons](COMPETITION_RESULTS.md) favored Direct against one folded template. [Separate runners](DISTRIBUTED_RESULTS.md) measured overhead, with identical solvers and a faster centralized control. No new testnet vote was sent.

## Written go-to-market pitch

Start with robotics teams choosing a motor controller implementation. Publish a reproducible benchmark in open hardware communities and invite engineers to compare solver output with their existing designs. Run both through the same physical layout flow and see whether engineers would keep the proposed rewrite. If the gain survives, test a paid comparison report per public design. Measure engineer time saved, verification cost and repeat use before expanding to more challenges or considering mainnet. Customer demand and pricing remain untested.

## Prior work disclosure

The initial scaffold came from RaoFoundation’s Bittensor subnet template (539b77c). The project replaced its legacy networking stack. Hackathon work in this repository includes four challenge generators, solvers, signed miner and validator services, the verifier, scoring, dashboard, localnet testing and NetUID 723 deployment. The project uses existing Bittensor and open-source hardware tools.

## Evidence notes for the presenter

- **Video v2** is the private file `artifacts/rtlforge_demo_v2.mp4`, 2:29 (148.9 seconds), 1080p H.264/AAC. It uses synthetic narration, captions, a real browser recording and dated graphics summarizing read-only queries. [Viewing guide](DEMO_SCRIPT.md).
- **Testnet** on 14 December 2026 recorded 7,326.76 subnet alpha for UID 0. UID 1 spent 0.35 tTAO on stake and held 493.60 subnet alpha at block 8,662,302. The [later read-only check](TESTNET_PROOF.md) confirmed the recorded weights. Pool emission being on does not establish a miner payout.
- **Local dashboard** uses different IDs. UID 0 runs search. The video adds a ninth local round to eight saved rounds. The selected design took 49.63 ms for simulation and 308.33 ms for synthesis, about 0.36 s combined. The full four-miner round took 2.4023 s. Timings vary. Its moving averages stay off chain.
- **Local testing** recorded 85 passing checks with `pytest -q tests experiments`, including a cross-check against Icarus simulation of the mapped gates in all four families. The [CI workflow](../.github/workflows/ci.yml) selects `ubuntu-latest`. Check the [run for the submitted revision](https://github.com/williamwxz/rtlforge-subnet/actions/workflows/ci.yml).
- **Docker localnet** has its own [emission evidence](LOCALNET_PROOF.md) on NetUID 2.

## Owner checklist

The [public rules](https://www.hackquest.io/hackathons/2026-Bittensor-Global-Hackathon) list an overview and track, open-source repository with setup and working prototype, demo, Track 1 testnet deployment and NetUID, plus a short written pitch or deck. The stated deadline is **12 January 2027 at 23:59 UTC+8** (07:59 Pacific). The signed-in form may have additional fields or limits.

- [ ] Confirm registration, eligibility, team name and roster (1–5 members, one team and project per participant). Check proposal and working-prototype checkpoint status in HackQuest.
- [ ] Confirm any additional pre-existing work or awards and update the README and form together if needed.
- [ ] Listen to the full video, especially “RTLForge” at 0:02 and “Verilog” at 1:05. Supply a judge-accessible demo file or URL in the format the form accepts and test access signed out.
- [ ] Recheck `btcli --network test subnet show 723` on submission day. Confirm the public repository links point to the reviewed revision and check CI and prototype instructions. Local changes are absent from the form links until publication.
- [ ] Paste the fields, disclosure and written pitch. Complete any account-only fields, review the preview and submit through HackQuest. Save the confirmation.
