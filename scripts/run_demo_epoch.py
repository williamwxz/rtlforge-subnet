#!/usr/bin/env python3
"""Multi-epoch RTLForge end-to-end demo over live FastAPI miners + Bittensor 11 btauth/1."""

from __future__ import annotations

import argparse
from pathlib import Path

from rich.console import Console
from rich.table import Table

from rtlforge.validator.validator import print_summary_table, run_local_multi_epoch


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run multi-epoch RTLForge validation with live btauth/1 FastAPI miners."
    )
    parser.add_argument("--epochs", type=int, default=8, help="Number of epochs to run (default: 8).")
    parser.add_argument(
        "--seed-prefix",
        type=str,
        default="0xrtlforge2026_demo",
        help="Deterministic epoch seed prefix.",
    )
    parser.add_argument(
        "--telemetry-out",
        type=Path,
        default=Path("artifacts/demo_telemetry.json"),
        help="Output JSON telemetry path.",
    )
    args = parser.parse_args()

    console = Console()
    console.print(
        f"[bold cyan]Starting RTLForge {args.epochs}-epoch live demo "
        f"(3 btauth/1 FastAPI miners + real Icarus Verilog & Yosys)...[/bold cyan]"
    )
    summary = run_local_multi_epoch(
        num_epochs=args.epochs,
        seed_prefix=args.seed_prefix,
        telemetry_out=args.telemetry_out,
    )
    print_summary_table(summary)

    # Print per-family PPA comparison table (Baseline vs Optimized).
    cmp_table = Table(title="Per-Epoch PPA Reduction (BaselineSolver vs OptimizedSolver)")
    cmp_table.add_column("Epoch", justify="right")
    cmp_table.add_column("Family")
    cmp_table.add_column("Baseline (G / D / PPA)", justify="right")
    cmp_table.add_column("Optimized (G / D / PPA)", justify="right")
    cmp_table.add_column("PPA Improvement", justify="right")
    cmp_table.add_column("Adversary Outcome")

    for ep in summary["epochs"]:
        subs = {s["uid"]: s for s in ep["submissions"]}
        opt_v = subs[0]["verification"]
        base_v = subs[1]["verification"]
        adv_s = subs[2]
        adv_v = adv_s["verification"]
        imp_pct = (1.0 - (opt_v["ppa_cost"] / base_v["ppa_cost"])) * 100.0
        adv_outcome = (
            "CAUGHT: duplicate hash -> 0.0"
            if adv_s["is_duplicate"]
            else f"REJECTED({adv_v['stage_failed']}) -> 0.0"
        )
        cmp_table.add_row(
            str(ep["epoch"]),
            ep["family"],
            f"{base_v['gate_count']} / {base_v['logic_depth']} / {base_v['ppa_cost']:.1f}",
            f"{opt_v['gate_count']} / {opt_v['logic_depth']} / {opt_v['ppa_cost']:.1f}",
            f"-{imp_pct:.1f}% ({base_v['ppa_cost'] / opt_v['ppa_cost']:.2f}x)",
            adv_outcome,
        )
    console.print(cmp_table)
    console.print(f"[green]Telemetry written to {args.telemetry_out}[/green]")

    # Enforce strict convergence assertions.
    w = summary["final_ema_weights"]
    assert w["0"] > w["1"] > 0.0, f"Expected Optimized (UID 0) > Baseline (UID 1) > 0, got {w}"
    assert w["2"] == 0.0, f"Expected Adversarial (UID 2) == 0.0, got {w}"
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
