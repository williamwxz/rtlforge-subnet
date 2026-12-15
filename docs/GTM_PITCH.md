# RTLForge | Which filter design should go to layout?

A signal-processing engineer can implement the same digital filter several ways. If two samples share a coefficient, adding them before multiplying may save logic. Running every candidate through physical layout takes time, and a rewrite that saves gates can still create a longer chain of logic.

**RTLForge helps the engineer shortlist designs.** A validator generates a challenge. Miners return Verilog, the language used to describe the circuit. The validator checks outputs on test inputs, compares the resulting logic and shares credit among matching designs. The engineer can inspect the source, gate counts and rejected submissions.

## What competition adds

A team using one solver sees only the designs that solver explores. A common challenge lets different authors compete with algebraic rewrites, search or other methods without sharing the solver itself. Bittensor provides miner identities and a public record of validator weights. The [scoring rule](MECHANISM_SPEC.md) rewards the three cheapest distinct improvements on sampled tests.

In the [15 December FIR round](TESTNET_PROOF.md), one operator ran two registered miners on localhost. The validator sealed submissions before reveal and tested both source and mapped gates on 4,197 inputs. Search lowered the proxy cost by 40.45% and earned the full vote. Testnet 723 recorded the vote alone. Physical measurements and customer demand remain open.

[Adding three programs](DIVERSITY_RESULTS.md) improved 40 of 48 tasks. Across all 48, the mean per-task reduction was 17.7%. A central selector with the same designs matched all results. A reason to test an open subnet is to attract methods a team lacks. Network savings remain unproved.

Under the earlier verifier and weights on the [14 December PID challenge](TESTNET_PROOF.md#historical-pid-vote), the reference circuit used 1,259 generic gates and 65 logic levels. Search produced 996 gates and 45 levels. Multiplying gates by a depth penalty reduced the proxy cost by 43%, earning 80.28% of the normalized vote. The test used one operator and two localhost miners. It demonstrated neither an independent market nor a testnet payout.

On [one PID challenge with two placement and routing seeds](SHIFT_ADD_RESULTS.md), Fable’s direct shift-add design met both 3.0 and 1.7 ns targets with the lowest cell area and estimated power among three designs. The template sweep had 27–37 ps more setup margin at 3.0 ns. Direct had 7–9 ps more at 1.7 ns, where the baseline missed setup. The all-input proof covers combinational RTL only. Routed netlists remain unproved. These are predictive, single-corner estimates. A centralized team could also try the same designs.

## First customer experiment

1. **Find a design partner.** Share the public filter benchmark with open hardware and FPGA communities. Seek one team that has an existing filter and can share a non-confidential specification.
2. **Test the engineer’s decision.** Compare its current implementation with the best eligible rewrite. Check equivalence formally, then place and route both under identical constraints. Compare timing, power, area and engineer hours. Ask which version the team would use.
3. **Test willingness to pay.** Offer a per-design comparison report containing source, test results and physical measurements. Track repeat orders and whether fees cover solver compute, verification and review. No customer, price or revenue is established.

## Before scaling

The current prototype generates four families of tasks. It does not accept arbitrary confidential customer designs. Simulation can miss errors and generic gates do not measure physical performance. Test whether rankings hold on other designs and process corners. Then isolate untrusted execution, benchmark concurrent verification, recruit independent operators and check whether validators agree on scores and duplicate handling. Mainnet depends on repeat demand and sustainable participation.
