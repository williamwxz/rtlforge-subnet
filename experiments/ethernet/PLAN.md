# Ethernet FCS comparison plan

Frozen before measuring. Start from RTLForge fa10f5c09d198b7b94fe36bd45b0f2a1a9709f8b.
Use the generator at 32 bits (four byte prefixes and keep control) and checker at its native 8 bits (stream backpressure and error control). Both exercise the same CRC polynomial. Restrict replacements to the CRC state output used by each unchanged consumer.

Compare stock AUTO, deterministic depth-two Paar sharing with balanced XORs (OptimizedSolver), and EvolutionarySolver with all four candidates, mutation base zero, minimum repository proxy per prefix. No physical feedback to selection. Report all cases, including ties and failures. Run the twelve combinations at 1.5 ns on predictive Nangate45 with seeds 42 and 43, fixed 80 µm square die, fixed pin positions and the prior PID experiment's IO timing. Primary metric is post-route non-filler area subject to setup, hold and routing checks. Also report timing margin and vectorless power.

Frozen third-party sources from [alexforencich/verilog-ethernet](https://github.com/alexforencich/verilog-ethernet/tree/77320a9471d19c7dd383914bc049e02d9f4f1ffb/rtl), unchanged with MIT notices intact. See [SHA256SUMS](SHA256SUMS).
