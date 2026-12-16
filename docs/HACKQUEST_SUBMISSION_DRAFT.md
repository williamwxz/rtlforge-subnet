# RTLForge submission kit

[2026 Bittensor Global Hackathon](https://www.hackquest.io/hackathons/2026-Bittensor-Global-Hackathon) · Prepared for review. No submission or video publication is implied.

## Form fields

| Field | Copy |
| --- | --- |
| Project | RTLForge |
| Track | Track 1 — Build a Subnet |
| Tagline | Miners compete to design smaller circuits. Validators test their Verilog and score the resulting logic. |
| Repository and setup | https://github.com/williamwxz/rtlforge-subnet |
| Public interactive replay | https://williamwxz.github.io/rtlforge-subnet/ |
| Judge evidence | https://github.com/williamwxz/rtlforge-subnet/blob/main/docs/JUDGE_EVIDENCE.md |
| Testnet NetUID | 723 |
| Deployment evidence | https://github.com/williamwxz/rtlforge-subnet/blob/main/docs/TESTNET_PROOF.md |
| Written pitch | https://github.com/williamwxz/rtlforge-subnet/blob/main/docs/GTM_PITCH.md |
| Technical documentation | https://github.com/williamwxz/rtlforge-subnet/blob/main/docs/MECHANISM_SPEC.md |
| Technology | Python, Bittensor 11.3.11, signed HTTP (btauth/1), FastAPI, Icarus Verilog, Yosys and ABC |
| License | MIT |

## Short description

RTLForge helps hardware teams shortlist circuit designs for layout. Miners compete to implement the same function in Verilog. On one digital filter, search lowered a gate-count and logic-depth proxy by 40.45%. Bittensor Testnet subnet 723 recorded the validator’s vote for the only design that beat the reference.

## Prototype and results

A signal-processing engineer can implement a filter in several ways. When two inputs share a coefficient, adding them first can replace two multiplications with one. RTLForge lets an engineer inspect the proposed rewrite, generic gates and audit results before choosing a design for physical testing.

The validator [freezes signed commitments](SEALED_ROUNDS.md) before requesting source code. Late or mismatched submissions earn zero. Icarus checks the Verilog, then Yosys and ABC map it to gates. Both representations must match the same expected outputs. Only passing designs that beat the reference qualify. The three cheapest distinct costs receive ranked credit, shared across matching fingerprints. In 48 replay controls late copies gained nothing. Three coordinated identities that already know a design can still take 75% of its allocation against one honest miner.

On [15 December 2026 UTC](TESTNET_PROOF.md), one operator ran the owner validator and two registered miners on localhost using `69e95b6`. Each source and measured gate graph passed 4,197 inputs including 4,096 fresh private samples. UID 1 matched the reference. UID 2 reduced gates from 1,599 to 1,133 and depth from 56 to 46. Cost = gates × (1 + 0.15 × depth), dropping from 15,030.6 to 8,950.7. These off-chain checks leave all-input correctness and physical power, timing and area open.

Bittensor supplies a shared identity registry and records the vote. UID 0 signed `SetWeights` transaction `8664249-0006`, finalized with `[(2, 65535)]` for UID 2 alone. No miner payout or independent operation was demonstrated.

In two [local checksum comparisons](JUDGE_EVIDENCE.md), EPFL mockturtle Paar beat the best of five on 1 of 28 tasks, and NetworkX matching beat the best of three on 5 of 24 different tasks. Each added a solver slot. One operator ran third-party code. These results do not demonstrate external adoption.

In a [separate Ethernet study](ETHERNET_RESULTS.md), Search reduced post-route cell area against stock code by 9.2–9.6% on the generator and 3.6–3.8% on the checker. Against RTLForge’s tuned Optimizer, Search saved 0.06–0.18% on the generator and used 0.28–0.46% more on the checker. All 12 predictive layouts met 1.5 ns at one corner. Silicon performance remains unmeasured.

In a [separate comparison](DIVERSITY_RESULTS.md), three additional programs under one operator improved 40 of 48 tasks. The average proxy gain was 17.7% including eight ties. A central selector matched every result with equal access. A network cost advantage remains unproved.

## Separate PID evidence

The [14 December PID vote](TESTNET_PROOF.md#historical-pid-vote) used older public samples and clipped scoring. Its 43% proxy reduction and split vote belong to that historical controller round.

On [one PID challenge with two placement and routing seeds](SHIFT_ADD_RESULTS.md), Fable’s direct shift-add design met both 3.0 and 1.7 ns targets with the lowest cell area and estimated power among three designs. The template sweep had 27–37 ps more setup margin at 3.0 ns. Direct had 7–9 ps more at 1.7 ns, where the baseline missed setup. The all-input proof covers combinational RTL only. Routed netlists remain unproved. These are predictive, single-corner estimates. A centralized team could also try the same designs.

In a [signed local experiment](VALIDATOR_HARDENING.md), Direct ranked first with 83.17% of the proposed weight. [Four of five PID comparisons](COMPETITION_RESULTS.md) favored Direct against one folded template. [Separate runners](DISTRIBUTED_RESULTS.md) measured overhead, with identical solvers and a faster centralized control. Those comparisons were off chain.

## Written go-to-market pitch

Start with a signal-processing team choosing a filter implementation. Publish a reproducible benchmark in open hardware communities and invite engineers to compare solver output with their existing designs. Run both through the same physical layout flow and see whether engineers would keep the proposed rewrite. If the gain survives, test a paid comparison report per public design. Measure engineer time saved, verification cost and repeat use before expanding to more challenges or considering mainnet. Customer demand and pricing remain untested.

## Prior work disclosure

The initial scaffold came from RaoFoundation’s Bittensor subnet template (539b77c). The project replaced its legacy networking stack. Hackathon work in this repository includes four challenge generators, solvers, signed miner and validator services, the verifier, scoring, dashboard, localnet testing and NetUID 723 deployment. The project uses existing Bittensor and open-source hardware tools.

## Evidence notes for the presenter

- **[V4.1 viewing guide](DEMO_SCRIPT.md)** covers the private 2:41.8 video with synthetic narration and captions. The [public browser replay](https://williamwxz.github.io/rtlforge-subnet/) shows archived local checks and sends no vote.
- **Try the FIR example.** Start with all four miners. At 00:23.25 inspect Search. At 00:58.92 switch off Copy. Local 1 (Optimizer) goes from 8.04% to 16.08% while Local 0 (Search) retains 83.92%. Local 2 is Baseline. The separate registered Testnet round begins at 01:13.25.
- **Benchmarks.** The checksum trials start at 01:33.80 and the Ethernet layouts at 02:05.75.
- **Walkthrough source** `04d4208`. All 140 local tests and 42 subtests passed across the main suite, experiments and demo. [CI for that commit](https://github.com/williamwxz/rtlforge-subnet/actions/runs/49725849994) ran the main suite with 97 tests and 42 subtests passing. One replay required the archived Yosys revision and passed locally.
- **Docker localnet** has its own [emission evidence](LOCALNET_PROOF.md) on NetUID 2.

## Owner checklist

The [public rules](https://www.hackquest.io/hackathons/2026-Bittensor-Global-Hackathon) list an overview and track, open-source repository with setup and working prototype, demo, Track 1 testnet deployment and NetUID, plus a short written pitch or deck. The stated deadline is **12 January 2027 at 23:59 UTC+8** (07:59 Pacific). The signed-in form may have additional fields or limits.

- [ ] Confirm registration, eligibility, team name and roster (1–5 members, one team and project per participant). Check proposal and working-prototype checkpoint status in HackQuest.
- [ ] Confirm any additional pre-existing work or awards and update the README and form together if needed.
- [ ] Check the public replay signed out. Confirm the form’s video requirements before sharing the private walkthrough. If required, supply an approved judge-accessible file or link and verify access.
- [ ] Recheck `btcli --network test subnet show 723` on submission day. Confirm the public repository links point to the reviewed revision and check CI and prototype instructions.
- [ ] Paste the fields, disclosure and written pitch. Complete any account-only fields, review the preview and submit through HackQuest. Save the confirmation.
