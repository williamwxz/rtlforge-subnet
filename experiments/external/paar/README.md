# Frozen mockturtle CRC comparison

## What runs

We operate all methods. EPFL's [mockturtle v0.3](https://github.com/lsils/mockturtle/releases/tag/v0.3)
is an existing C++ logic synthesis library. Its
[linear_resynthesis_paar](https://github.com/lsils/mockturtle/blob/3f28140c153adcb7888a90a72b9763ea139aa411/include/mockturtle/algorithms/linear_resynthesis.hpp#L185-L375)
implements C. Paar's frequent-pair XOR resynthesis. The header credits Eleonora
Testa, Heinz Riener, Mathias Soeken and Siang-Yun (Sonia) Lee. See its
[MIT notice](NOTICE.txt) and [upstream license](https://github.com/lsils/mockturtle/blob/3f28140c153adcb7888a90a72b9763ea139aa411/LICENSE).
No outside engineer supplied or operated a node. No upstream endorsement is implied.

The local bridge builds a serial MSB-first CRC as an XOR-only xag_network.
The optimizer accepts linear forms without NOT gates, so the bridge carries
the affine offset through the zero-data recurrence separately. It calls
the original API once, prints every returned XOR gate and applies the
constant output polarities. No local pairing, balancing, candidate selection
or synthesis call. Yosys and ABC only enter during common validator checking.

## Source review and build

The public lsils/mockturtle v0.3 tag resolved to
`3f28140c153adcb7888a90a72b9763ea139aa411`. Before execution we reviewed the
Paar implementation, XAG construction and fanin behavior, compared the raw
header to the archive, inspected compiler dependencies for process or socket
calls, and checked the preview binary's imports and Paar symbols. The preview
linked only system C++ and system runtime libraries. This is targeted review,
not a complete audit of transitive C++ headers. No upstream build scripts,
binaries or installers run. The build uses selected regular headers in a
temporary directory and a local compiler. Nothing is installed or vendored.
Archive SHA-256 is `2b2d50e10b779b26d065481a48540f6c1424d7cfa31bc7ff5e3c6b8dfb73b08d`.
The checked linear_resynthesis.hpp SHA-256 is
`7d941798330e97cf6434cfcc5b2ae6a0856cb74fab2d8c45e1d5e0ae5db443bc`.
build.py records the exact clang++ C++17 invocation with the header-only fmt
flag and -O2 -fPIC -shared. Use the parent kit's Python and EDA dependencies.
Run from the repository root with the original clean freeze commit checked out.

```sh
work=$(mktemp -d)
export MOCKTURTLE_ARCHIVE="$work/src.tgz"
curl --proto '=https' -fsSL --max-filesize 40000000 https://codeload.github.com/lsils/mockturtle/tar.gz/3f28140c153adcb7888a90a72b9763ea139aa411 -o "$MOCKTURTLE_ARCHIVE"
python -m pytest -q experiments/external/paar
python -m experiments.external.paar.run "$MOCKTURTLE_ARCHIVE" "$work/run.jsonl"
python -m experiments.external.paar.report "$work/run.jsonl"
```

## Policy fixed before draw

Freeze directly above `4c2508e248b3a2306c51a4c782f06f2eeedba4d6`, adding only
this directory. Seed is the lowercase SHA-256 hex of ASCII
`rtlforge:mockturtle:v1:<full freeze Git ID>:<archive SHA-256>`. Take the first
28 unique CRC parameter sets from epoch 0 onward. Exclude all prior parent
kit exclusions, diversity archive, NetworkX experiment and matching-dev epochs
0–10 (including inspections). Log rejections. Unknown prior exposures cannot
be excluded. No retries, tuning or selected omissions.

Use the unchanged parent play function and production run_epoch, signed
commit/reveal over in-memory HTTP with ephemeral development keys. No wallet
or chain. Rotate seven one-slot peers each round, four complete rotations.
Compare Paar to Blossom, Marlin, opt, e0 and greedy, plus a deliberately
incorrect constant-zero submission. Every peer gets one cold single-thread
worker, 100 ms solve CPU excluding Python imports, 5 s worker wall, 7 s per
phase, 256 KiB and the same 10/10/20 s verification limits. Paar loads its
native library **inside solve**. The in-process timer includes load, conversion
both ways and optimization. The worker CPU subtotal also includes Python
startup through generation. Missing timing contributes zero to subtotals.
Full round CPU includes reaped children, failures, signing, source and mapped
checks and reference. Build CPU is reported separately once. Exclude development
and prior training. Elapsed time overlaps concurrent workers.

Score all slots with the existing top-three pre-EMA scorer. Require the invalid
control to open, fail source simulation and get zero raw and normalized scores.
Count failures, passes and strict improvements. Compare per-round generic PPA
divided by reference, falling back to 1 for missing, invalid or non-improving
answers. Lower wins. Report pairwise comparisons, best of the five incumbents
and their union with Paar. Portfolio comparisons use more slots. Interpretation
is limited to this sampled CRC workload, compiler, platform and mapping tools.
Unordered container iteration can change tie choices on other C++ libraries.
