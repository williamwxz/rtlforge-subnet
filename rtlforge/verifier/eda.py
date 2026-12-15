"""Temporary-directory subprocess drivers for Icarus Verilog (iverilog/vvp) and Yosys synthesis."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from rtlforge.challenges.base import ChallengeInstance
from rtlforge.verifier.netlist import interface, measure_netlist
from rtlforge.verifier.security import check_rtl_security, strip_verilog_comments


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
    mapped_checked: bool = False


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
    private_vectors: str = "",
    compile_timeout_s: float = 10.0,
    sim_timeout_s: float = 10.0,
) -> SimResult:
    """Compile and run miner RTL against hidden golden testbench in an isolated tempdir."""
    if not shutil.which("iverilog") or not shutil.which("vvp"):
        return SimResult(
            passed=False, error="iverilog/vvp binary not found on PATH", elapsed_ms=0.0
        )

    t0 = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="rtlforge_sim_") as tmp:
        tmp_path = Path(tmp)
        dut_file = tmp_path / "dut.v"
        tb_file = tmp_path / "tb_hidden.v"
        vvp_file = tmp_path / "sim.vvp"
        dut_file.write_text(rtl_code, encoding="utf-8")
        if private_vectors:
            (tmp_path / "vectors.hex").write_text(private_vectors, encoding="ascii")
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
            snippet = "private checks failed" if private_vectors else combined.strip()[:400]
            return SimResult(
                passed=False,
                error=f"Simulation mismatch or failure: {snippet}",
                elapsed_ms=elapsed_ms,
            )

        return SimResult(passed=True, error=None, elapsed_ms=elapsed_ms)


def canonicalize_verilog_layout(rtl_code: str) -> str:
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
    port_declaration: str | None = None,
    challenge: ChallengeInstance | None = None,
    synth_timeout_s: float = 20.0,
) -> SynthResult:
    """Estimate a mapping, or require its sampled behavior when given a challenge."""
    t0 = time.perf_counter()

    def failed(reason):
        return SynthResult(
            False, reason, None, None, None, {}, None, (time.perf_counter() - t0) * 1000
        )

    if not shutil.which("yosys"):
        return failed("yosys binary not found on PATH")
    if challenge is not None:
        if challenge.public_spec.module_name != top_module:
            return failed("Challenge mismatch")
        port_declaration = challenge.public_spec.port_declaration
    check = check_rtl_security(rtl_code, top_module)
    if not check.ok:
        return failed(check.reason)
    source = canonicalize_verilog_layout(rtl_code)
    try:
        # Standalone search estimates have no challenge. Scored checks supply a trusted header.
        expected = interface(
            port_declaration if port_declaration is not None else source.partition(";")[0] + ";",
            top_module,
        )
    except ValueError:
        return failed("Invalid interface")
    with tempfile.TemporaryDirectory(prefix="rtlforge_synth_") as tmp:
        tmp_path = Path(tmp)
        dut_file = tmp_path / "dut.v"
        netlist_file = tmp_path / "netlist.json"
        script_file = tmp_path / "synth.ys"

        dut_file.write_text(source, encoding="utf-8")
        # Layout normalization reduces incidental differences. Validators must pin
        # the same toolchain: costs and hashes vary across builds and platforms.
        script_file.write_text(
            "\n".join(
                [
                    "read_verilog -noautowire dut.v",
                    f"hierarchy -check -top {top_module}",
                    "rename -hide",
                    f"synth -flatten -top {top_module}",
                    "abc -g AND,OR,XOR,NAND,NOR,XNOR,MUX",
                    "opt_clean",
                    "check -assert",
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
        except (OSError, subprocess.TimeoutExpired, UnicodeError):
            return failed("Yosys failed or timed out")
        if proc.returncode:
            return failed(f"Yosys synthesis failed: {(proc.stderr or proc.stdout).strip()[:400]}")
        try:
            data = json.loads(netlist_file.read_text(encoding="utf-8"))
            cell_counts, logic_depth, structural_hash = measure_netlist(
                data, top_module, expected, challenge=challenge, deadline=t0 + synth_timeout_s
            )
            if time.perf_counter() - t0 >= synth_timeout_s:
                return failed("Mapped evaluation timed out")
        except TimeoutError:
            return failed("Mapped evaluation timed out")
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
            RecursionError,
            StopIteration,
        ):
            return failed("Mapped graph or sampled behavior failed validation")
        gate_count = sum(cell_counts.values())
        elapsed_ms = (time.perf_counter() - t0) * 1000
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
            mapped_checked=challenge is not None,
        )
