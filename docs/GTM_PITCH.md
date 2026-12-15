# RTLForge | Which motor controller should go to layout?

A robotics hardware engineer can write the same control loop several ways. Multiplying by a constant is easy to read. Combining shifts and additions may use fewer gates. Running every candidate through physical layout takes time, and a rewrite that saves gates can still create a longer chain of logic.

**RTLForge helps the engineer shortlist designs.** A validator generates a challenge. Miners return Verilog, the language used to describe the circuit. The validator checks outputs on test inputs, compares the resulting logic and gives later structural duplicates zero credit. The engineer can inspect the source, gate counts and rejected submissions.

## What competition adds

A team using one solver sees only the designs that solver explores. A common challenge lets different authors compete with algebraic rewrites, search or other methods without sharing the solver itself. Bittensor provides miner identities and a public record of validator weights. The [scoring rule](MECHANISM_SPEC.md) gives better designs a larger share while capping extreme scores.

On [one testnet challenge](TESTNET_PROOF.md), the reference circuit used 1,259 generic gates and 65 logic levels. Search produced 996 gates and 45 levels. Multiplying gates by a depth penalty reduced the proxy cost by 43%, earning 80.28% of the normalized vote. The test used one operator and two localhost miners. It demonstrated neither an independent market nor a testnet payout.

## First customer experiment

1. **Find a design partner.** Share the public controller benchmark with open hardware and robotics communities. Seek one team that has an existing controller and can share a non-confidential specification.
2. **Test the engineer’s decision.** Compare its current implementation with the best eligible rewrite. Check equivalence formally, then place and route both under identical constraints. Compare timing, power, area and engineer hours. Ask which version the team would use.
3. **Test willingness to pay.** Offer a per-design comparison report containing source, test results and physical measurements. Track repeat orders and whether fees cover solver compute, verification and review. No customer, price or revenue is established.

## Before scaling

The current prototype generates four families of tasks. It does not accept arbitrary confidential customer designs. Simulation can miss errors and generic gates do not measure physical performance. First test whether proxy rankings survive layout. Then isolate untrusted execution, benchmark concurrent verification, recruit independent operators and check whether validators agree on scores and duplicate handling. Mainnet depends on repeat demand and sustainable participation.
