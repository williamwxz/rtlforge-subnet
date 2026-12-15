#!/usr/bin/env python3
"""Multi-epoch 4-miner RTLForge demo over live FastAPI miners + Bittensor 11 btauth/1."""

from __future__ import annotations

import argparse
from pathlib import Path

from rich.console import Console
from rich.table import Table

from rtlforge.validator.validator import print_summary_table, run_local_multi_epoch


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run multi-epoch 4-miner RTLForge validation with live btauth/1 FastAPI miners."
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
        f"[bold cyan]Starting RTLForge {args.epochs}-epoch 4-miner live demo "
        f"(Evolutionary, Optimized, Baseline, Adversarial + btauth/1 + Icarus Verilog & Yosys)...[/bold cyan]"
    )
    summary = run_local_multi_epoch(
        num_epochs=args.epochs,
        seed_prefix=args.seed_prefix,
        telemetry_out=args.telemetry_out,
    )
    print_summary_table(summary)

    # Print per-epoch proxy comparison table across Baseline, Optimized, and Evolutionary.
    cmp_table = Table(title="Per-Epoch Proxy Cost Reduction (Baseline vs Optimized vs Evolutionary)")
    cmp_table.add_column("Epoch", justify="right")
    cmp_table.add_column("Family")
    cmp_table.add_column("Baseline (G / D / Proxy)", justify="right")
    cmp_table.add_column("Optimized (G / D / Proxy)", justify="right")
    cmp_table.add_column("Evolutionary (G / D / Proxy)", justify="right")
    cmp_table.add_column("Best Gain", justify="right")
    cmp_table.add_column("Adversary Outcome")

    for ep in summary["epochs"]:
        subs = {s["uid"]: s for s in ep["submissions"]}
        evol_v = subs[0]["verification"]
        opt_v = subs[1]["verification"]
        base_v = subs[2]["verification"]
        adv_s = subs[3]
        adv_v = adv_s["verification"]
        best_ppa = min(evol_v["ppa_cost"], opt_v["ppa_cost"])
        imp_pct = (1.0 - (best_ppa / base_v["ppa_cost"])) * 100.0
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
            f"{evol_v['gate_count']} / {evol_v['logic_depth']} / {evol_v['ppa_cost']:.1f}",
            f"-{imp_pct:.1f}% ({base_v['ppa_cost'] / best_ppa:.2f}x)",
            adv_outcome,
        )
    console.print(cmp_table)
    console.print(f"[green]Telemetry written to {args.telemetry_out}[/green]")

    # Enforce strict convergence assertions across all 4 miners.
    w = summary["final_ema_weights"]
    assert w["0"] > w["2"] > 0.0, f"Expected Evolutionary (UID 0) > Baseline (UID 2) > 0, got {w}"
    assert w["1"] > w["2"] > 0.0, f"Expected Optimized (UID 1) > Baseline (UID 2) > 0, got {w}"
    assert w["3"] == 0.0, f"Expected Adversarial (UID 3) == 0.0, got {w}"
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
