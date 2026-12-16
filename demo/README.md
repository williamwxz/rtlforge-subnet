# RTLForge circuit replay

Open the built HTML in a modern browser. No installation, login, wallet, backend or connection is needed to use it. Start the FIR replay. Compare Search with Optimizer, then remove Search and replay. Optimizer and Copy now earn 50% each. Select only Baseline for a round with no winner. Multiply-add includes a failed submission.

## Build and preview

Run from the repository root in the project's Python environment. Building imports the production scorer and reads the archived evidence. It needs neither hardware tools nor a running validator.

```sh
mkdir -p /tmp/rtlforge-site
python -m demo.build /tmp/rtlforge-site/index.html
python -m pytest -q demo
ruff check demo
```

Double-click the resulting file or serve just that directory on loopback with `python -m http.server 8000 --bind 127.0.0.1 --directory /tmp/rtlforge-site`. For a public release after approval, put **only index.html** at the root of a static HTTPS site, for example a GitHub Pages publishing directory. No build service, keys or server functions are needed. Test the published page once with the network disabled after loading. Keep inline scripts and styles enabled for this file. The two optional repository links require connectivity.

With Python Playwright and Chromium already available, run `python -m demo.browser_check /tmp/rtlforge-site/index.html` (optional second argument supplies the Chromium executable). This checks offline loading, keyboard interaction, four viewport widths, score presentation for all subsets on desktop, the design dialogs and overflow.

## What is recorded

[rounds.json](rounds.json) contains four signed loopback rounds from [fa10f5c](https://github.com/williamwxz/rtlforge-subnet/tree/fa10f5c09d198b7b94fe36bd45b0f2a1a9709f8b), one operator, epoch 0. Each row includes its accepted commitment digest, opened Verilog, source and mapped verification outcome, and raw and normalized round scores. The recorder requires all four authenticated responses in both phases. Private inputs, nonces, signing material, signatures and machine addresses are omitted. The browser presents recorded outcomes at an illustrative pace. It does not independently verify signatures or execute Verilog. The chip drawing is illustrative.

| Task | Public seed | Inputs | Reference → best proxy cost | Local control |
| --- | --- | ---: | ---: | --- |
| FIR filter | block_8664243_netuid_723 | 4,197 | 15,030.6 → 8,950.7 | Renamed copy |
| Motor control | block_8662294_netuid_723 | 4,316 | 13,534.25 → 7,719 | Renamed copy |
| Multiply-add | rtlforge-judge-demo-1 | 4,200 | 40,255 → 33,779.2 | Zero failed simulation |
| Checksum | rtlforge-judge-demo-1 | 4,208 | 279.5 → 122.5 | Renamed copy |

Local IDs 0–3 are Search, Optimizer, Baseline and the control. Copy knows Optimizer's solution before committing. The [sealed protocol](../docs/SEALED_ROUNDS.md) prevents adapting to an honest reveal in the same round, but cannot exclude prior coordination. The [production scorer](../rtlforge/incentive/scoring.py) computes all 16 subsets per task at build time and must reproduce the original four-miner scores exactly. Checkbox changes select these results with the same submissions, fingerprints and checks. Even if Optimizer is removed, Copy keeps its recorded code. No new search, validation, EMA or weight submission occurs.

The [15 December 2026 UTC Testnet vote](../docs/TESTNET_PROOF.md) is separate. The FIR seed and costs match, but two registered miners ran with their own private checks. UID 0 signed 8664249-0006 for UID 2 alone. The four local IDs have no chain meaning. Neither the vote nor replay demonstrates payout, hardware timing, physical area, power or network savings. Cost measures generic gates × (1 + 0.15 × logic depth).

## Recheck or recapture

For the reviewed fixture only, use the project environment with Icarus Verilog 13.0 and Yosys 0.71+post (5628c13240). Capture used Python 3.12.16 on macOS. Run trusted code in isolation. Never substitute untrusted inputs in these tools.

```sh
PYTHONHASHSEED=0 python -m demo.recheck
PYTHONHASHSEED=0 python -m demo.capture /tmp/rtlforge-new-rounds.json
```

The first command compares all 16 archived designs with a fresh production verifier run, including failure stage, costs and fingerprints. Each task shares public regressions, boundaries and 4,096 fresh private cases among submissions. Sampling can miss errors. The second command starts four local HTTP miners per task with ephemeral keys and a three-second Search budget. Use a new output path. Fresh secrets change digests, and tool versions and search timing can change designs. Preserve the archive when comparing runs. To try your own solver, implement the interface in [miner solvers](../rtlforge/miner/solvers), then replace a solver in a private copy of [capture.py](capture.py) and review the new results before sharing them.
