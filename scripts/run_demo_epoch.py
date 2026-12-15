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
    parser.add_argument(
        "--epochs", type=int, default=8, help="Number of epochs to run (default: 8)."
    )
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
    cmp_table = Table(
        title="Per-Epoch Proxy Cost Reduction (Baseline vs Optimized vs Evolutionary)"
    )
    cmp_table.add_column("Epoch", justify="right")
    cmp_table.add_column("Family")
    cmp_table.add_column("Baseline (G / D / Proxy)", justify="right")
    cmp_table.add_column("Optimized (G / D / Proxy)", justify="right")
    cmp_table.add_column("Evolutionary (G / D / Proxy)", justify="right")
    cmp_table.add_column("Best Gain", justify="right")
    cmp_table.add_column("Adversary Outcome")

    def details(v):
        if not v["passed"]:
            return f"Failed {v['stage_failed']}"
        return f"{v['gate_count']} / {v['logic_depth']} / {v['ppa_cost']:.1f}"

    for ep in summary["epochs"]:
        subs = {s["uid"]: s for s in ep["submissions"]}
        eligible = [
            s["verification"]["ppa_cost"] for s in subs.values() if s["normalized_weight"] > 0
        ]
        gain = "No winner"
        if eligible:
            ratio = ep["baseline_ppa_cost"] / min(eligible)
            gain = f"-{100 * (1 - 1 / ratio):.1f}% ({ratio:.2f}x)"
        adv = subs[3]
        reason = (
            "Shared hash"
            if adv["is_duplicate"]
            else adv["verification"]["stage_failed"] or "Passed"
        )
        cmp_table.add_row(
            str(ep["epoch"]),
            ep["family"],
            *(details(subs[i]["verification"]) for i in (2, 1, 0)),
            gain,
            f"{reason} -> {adv['normalized_weight']:.4f}",
        )
    console.print(cmp_table)
    console.print(f"[green]Telemetry written to {args.telemetry_out}[/green]")

    for ep in summary["epochs"]:
        for sub in ep["submissions"]:
            v = sub["verification"]
            if not v["passed"] or v["ppa_cost"] >= ep["baseline_ppa_cost"]:
                assert sub["normalized_weight"] == sub["ema_weight"] == 0.0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
