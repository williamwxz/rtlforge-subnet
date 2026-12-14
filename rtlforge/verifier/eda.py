"""Sandboxed subprocess drivers for Icarus Verilog (iverilog/vvp) and Yosys synthesis."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from rtlforge.verifier.fingerprint import compute_structural_hash
from rtlforge.verifier.security import strip_verilog_comments

LTP_LENGTH_RE = re.compile(r"Longest topological path in .*?\(length=(\d+)\)")
LATCH_CELL_RE = re.compile(r"latch", re.IGNORECASE)


@dataclass(frozen=True)
class SimResult:
    passed: bool
    error: str | None
    elapsed_ms: float


@dataclass(frozen=True)
class SynthResult:
    ok: bool
    error: str | None
    gate_count: int | None
    logic_depth: int | None
    ppa_cost: float | None
    cell_counts: dict[str, int]
    structural_hash: str | None
    elapsed_ms: float


def _sanitized_env() -> dict[str, str]:
    """Minimal environment preserving PATH for Homebrew/system EDA binaries only."""
    return {
        "PATH": os.environ.get("PATH", "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"),
        "LANG": "C",
        "LC_ALL": "C",
    }


def compute_ppa_cost(gate_count: int, logic_depth: int) -> float:
    """Standard RTLForge PPA cost metric combining area (gate count) and delay (logic depth)."""
    return round(float(gate_count) * (1.0 + 0.15 * float(logic_depth)), 4)


def run_iverilog_sim(
    rtl_code: str,
    testbench_code: str,
    *,
    compile_timeout_s: float = 10.0,
    sim_timeout_s: float = 10.0,
) -> SimResult:
    """Compile and run miner RTL against hidden golden testbench in an isolated tempdir."""
    if not shutil.which("iverilog") or not shutil.which("vvp"):
        return SimResult(passed=False, error="iverilog/vvp binary not found on PATH", elapsed_ms=0.0)

    t0 = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="rtlforge_sim_") as tmp:
        tmp_path = Path(tmp)
        dut_file = tmp_path / "dut.v"
        tb_file = tmp_path / "tb_hidden.v"
        vvp_file = tmp_path / "sim.vvp"
        dut_file.write_text(rtl_code, encoding="utf-8")
        tb_file.write_text(testbench_code, encoding="utf-8")

        try:
            comp = subprocess.run(
                ["iverilog", "-g2012", "-o", str(vvp_file), str(dut_file), str(tb_file)],
                check=False,
                cwd=tmp,
                env=_sanitized_env(),
                capture_output=True,
                text=True,
                timeout=compile_timeout_s,
            )
        except subprocess.TimeoutExpired:
            return SimResult(
                passed=False,
                error=f"iverilog compilation timed out after {compile_timeout_s}s",
                elapsed_ms=(time.perf_counter() - t0) * 1000.0,
            )

        if comp.returncode != 0:
            msg = (comp.stderr or comp.stdout).strip()[:400]
            return SimResult(
                passed=False,
                error=f"iverilog compile error: {msg}",
                elapsed_ms=(time.perf_counter() - t0) * 1000.0,
            )

        try:
            sim = subprocess.run(
                ["vvp", str(vvp_file)],
                check=False,
                cwd=tmp,
                env=_sanitized_env(),
                capture_output=True,
                text=True,
                timeout=sim_timeout_s,
            )
        except subprocess.TimeoutExpired:
            return SimResult(
                passed=False,
                error=f"vvp simulation timed out after {sim_timeout_s}s",
                elapsed_ms=(time.perf_counter() - t0) * 1000.0,
            )

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        combined = f"{sim.stdout}\n{sim.stderr}"
        if sim.returncode != 0 or "RTLFORGE_FAIL" in combined or "RTLFORGE_PASS" not in combined:
            snippet = combined.strip()[:400]
            return SimResult(
                passed=False,
                error=f"Simulation mismatch or failure: {snippet}",
                elapsed_ms=elapsed_ms,
            )

        return SimResult(passed=True, error=None, elapsed_ms=elapsed_ms)


def _canonicalize_verilog_layout(rtl_code: str) -> str:
    """Strip comments and normalize all whitespace onto a canonical single-line layout.

    Verilog-2001 is free-form once comments are removed (and directives are pre-filtered).
    Normalizing layout ensures comments, blank lines, and line-wrapping cannot shift
    line numbers embedded in Yosys's private `$dut.v:<line>$...` internal IDs.
    """
    no_comments = strip_verilog_comments(rtl_code)
    return " ".join(no_comments.split()) + "\n"


def run_yosys_synth(
    rtl_code: str,
    top_module: str,
    *,
    synth_timeout_s: float = 20.0,
) -> SynthResult:
    """Synthesize passing RTL with Yosys to standard logic cells and extract PPA + fingerprint."""
    if not shutil.which("yosys"):
        return SynthResult(
            ok=False,
            error="yosys binary not found on PATH",
            gate_count=None,
            logic_depth=None,
            ppa_cost=None,
            cell_counts={},
            structural_hash=None,
            elapsed_ms=0.0,
        )

    t0 = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="rtlforge_synth_") as tmp:
        tmp_path = Path(tmp)
        dut_file = tmp_path / "dut.v"
        stat_file = tmp_path / "stat.json"
        ltp_file = tmp_path / "ltp.txt"
        netlist_file = tmp_path / "netlist.json"
        script_file = tmp_path / "synth.ys"

        dut_file.write_text(_canonicalize_verilog_layout(rtl_code), encoding="utf-8")
        # Fixed, deterministic synthesis pass mapping to generic standard cells.
        # Relative `dut.v` + comment/whitespace normalization + `rename -hide` guarantees
        # temp-dir paths, comments, line numbers, and internal wire names cannot alter
        # Yosys/ABC netlist synthesis or structural hashes across OS/Yosys versions.
        script_file.write_text(
            "\n".join(
                [
                    "read_verilog dut.v",
                    "rename -hide",
                    f"synth -top {top_module}",
                    "abc -g AND,OR,XOR,NAND,NOR,XNOR,MUX",
                    "opt_clean",
                    "tee -q -o stat.json stat -json",
                    "tee -q -o ltp.txt ltp",
                    "write_json netlist.json",
                ]
            )
            + "\n",
            encoding="utf-8",
        )

        try:
            proc = subprocess.run(
                ["yosys", "-q", "-s", str(script_file)],
                check=False,
                cwd=tmp,
                env=_sanitized_env(),
                capture_output=True,
                text=True,
                timeout=synth_timeout_s,
            )
        except subprocess.TimeoutExpired:
            return SynthResult(
                ok=False,
                error=f"yosys synthesis timed out after {synth_timeout_s}s",
                gate_count=None,
                logic_depth=None,
                ppa_cost=None,
                cell_counts={},
                structural_hash=None,
                elapsed_ms=(time.perf_counter() - t0) * 1000.0,
            )

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        if proc.returncode != 0:
            msg = (proc.stderr or proc.stdout).strip()[:400]
            return SynthResult(
                ok=False,
                error=f"yosys synthesis failed: {msg}",
                gate_count=None,
                logic_depth=None,
                ppa_cost=None,
                cell_counts={},
                structural_hash=None,
                elapsed_ms=elapsed_ms,
            )

        if not stat_file.exists() or not ltp_file.exists() or not netlist_file.exists():
            return SynthResult(
                ok=False,
                error="yosys did not emit expected stat.json / ltp.txt / netlist.json outputs",
                gate_count=None,
                logic_depth=None,
                ppa_cost=None,
                cell_counts={},
                structural_hash=None,
                elapsed_ms=elapsed_ms,
            )

        stat_data: dict[str, Any] = json.loads(stat_file.read_text(encoding="utf-8"))
        design = stat_data.get("design", {})
        gate_count = int(design.get("num_cells", 0))
        cell_counts = {str(k): int(v) for k, v in design.get("num_cells_by_type", {}).items()}

        # Reject inferred latches in combinational RTL challenges.
        for ctype in cell_counts:
            if LATCH_CELL_RE.search(ctype):
                return SynthResult(
                    ok=False,
                    error=f"Inferred latch cell rejected in combinational RTL: {ctype}",
                    gate_count=None,
                    logic_depth=None,
                    ppa_cost=None,
                    cell_counts=cell_counts,
                    structural_hash=None,
                    elapsed_ms=elapsed_ms,
                )

        ltp_text = ltp_file.read_text(encoding="utf-8")
        ltp_match = LTP_LENGTH_RE.search(ltp_text)
        if ltp_match:
            logic_depth = int(ltp_match.group(1))
        elif gate_count == 0:
            logic_depth = 0
        else:
            return SynthResult(
                ok=False,
                error=f"Could not parse longest topological path from Yosys ltp output: {ltp_text[:200]}",
                gate_count=None,
                logic_depth=None,
                ppa_cost=None,
                cell_counts=cell_counts,
                structural_hash=None,
                elapsed_ms=elapsed_ms,
            )

        netlist_data = json.loads(netlist_file.read_text(encoding="utf-8"))
        structural_hash = compute_structural_hash(netlist_data, top_module=top_module)
        ppa_cost = compute_ppa_cost(gate_count=gate_count, logic_depth=logic_depth)

        return SynthResult(
            ok=True,
            error=None,
            gate_count=gate_count,
            logic_depth=logic_depth,
            ppa_cost=ppa_cost,
            cell_counts=cell_counts,
            structural_hash=structural_hash,
            elapsed_ms=elapsed_ms,
        )
