"""Pluggable RTL miner solvers: Baseline, Hardware-Optimized, Adversarial, and optional LLM."""

from __future__ import annotations

import math
import os
import re
from abc import ABC, abstractmethod
from collections import Counter
from typing import Literal

import httpx

from rtlforge.challenges.crc_engine import build_crc_baseline_rtl
from rtlforge.challenges.fir_filter import build_fir_baseline_rtl
from rtlforge.challenges.mac_tile import build_mac_baseline_rtl
from rtlforge.challenges.pid_datapath import build_pid_baseline_rtl
from rtlforge.protocol import PublicChallengeSpec


class BaseSolver(ABC):
    """Abstract solver interface consumed by the RTLForge miner server."""

    name: str = "base"

    @abstractmethod
    def solve(self, spec: PublicChallengeSpec) -> str:
        """Synthesize Verilog RTL implementing `spec`."""


# ---------------------------------------------------------------------------
# Hardware optimization helpers (CSD, CSA 3:2 compressor tree, Paar GF(2) CSE)
# ---------------------------------------------------------------------------


def int_to_csd(value: int) -> list[tuple[int, int]]:
    """Convert an integer to Canonical Signed Digit (CSD) form: list of (shift, sign in {-1, +1}).

    CSD guarantees no two adjacent non-zero digits, minimizing the number of add/sub
    operations required for constant multiplication.
    """
    if value == 0:
        return []
    overall_sign = -1 if value < 0 else 1
    n = abs(value)
    digits: list[tuple[int, int]] = []
    shift = 0
    while n > 0:
        if n & 1:
            if (n & 3) == 3:
                digits.append((shift, -overall_sign))
                n += 1
            else:
                digits.append((shift, overall_sign))
                n -= 1
        n >>= 1
        shift += 1
    return digits


def _sext_expr(sig: str, from_w: int, to_w: int) -> str:
    """Return a Verilog-2001 sign-extended expression of `sig` from `from_w` to `to_w` bits."""
    if from_w == to_w:
        return sig
    if from_w > to_w:
        return f"{sig}[{to_w - 1}:0]"
    pad = to_w - from_w
    return f"{{{{{pad}{{{sig}[{from_w - 1}]}}}}, {sig}}}"


def _emit_csa_reduction(
    terms: list[str],
    width: int,
    prefix: str,
    lines: list[str],
) -> str:
    """Emit a 3:2 Carry-Save Adder (Wallace) reduction tree summing `terms` at `width` bits.

    Reduces N terms to 2 vectors using carry-free 3:2 compressors (depth 2 gates per level),
    followed by a single final ripple/prefix adder.
    """
    if not terms:
        zero_w = f"{prefix}_zero"
        lines.append(f"    wire [{width - 1}:0] {zero_w} = {width}'d0;")
        return zero_w
    if len(terms) == 1:
        return terms[0]

    stage = 0
    current = list(terms)
    while len(current) > 2:
        next_level: list[str] = []
        idx = 0
        csa_idx = 0
        while idx + 2 < len(current):
            a, b, c = current[idx], current[idx + 1], current[idx + 2]
            s_name = f"{prefix}_s{stage}_{csa_idx}"
            c_name = f"{prefix}_c{stage}_{csa_idx}"
            lines.append(f"    wire [{width - 1}:0] {s_name} = {a} ^ {b} ^ {c};")
            lines.append(
                f"    wire [{width - 1}:0] {c_name} = ((({a} & {b}) | ({b} & {c}) | ({a} & {c})) << 1);"
            )
            next_level.append(s_name)
            next_level.append(c_name)
            idx += 3
            csa_idx += 1
        while idx < len(current):
            next_level.append(current[idx])
            idx += 1
        current = next_level
        stage += 1

    final_name = f"{prefix}_sum"
    lines.append(f"    wire signed [{width - 1}:0] {final_name} = $signed({current[0]}) + $signed({current[1]});")
    return final_name


def _emit_balanced_adder_tree(
    terms: list[str],
    width: int,
    prefix: str,
    lines: list[str],
) -> str:
    """Emit a balanced binary adder tree for signed terms."""
    if not terms:
        z = f"{prefix}_zero"
        lines.append(f"    wire signed [{width - 1}:0] {z} = {width}'sd0;")
        return z
    stage = 0
    current = list(terms)
    while len(current) > 1:
        nxt: list[str] = []
        for idx in range(0, len(current), 2):
            if idx + 1 < len(current):
                w = f"{prefix}_add_{stage}_{idx // 2}"
                lines.append(
                    f"    wire signed [{width - 1}:0] {w} = $signed({current[idx]}) + $signed({current[idx + 1]});"
                )
                nxt.append(w)
            else:
                nxt.append(current[idx])
        current = nxt
        stage += 1
    return current[0]


def _emit_balanced_xor_tree(
    signals: list[str],
    prefix: str,
    lines: list[str],
) -> str:
    """Emit a balanced binary XOR tree for 1-bit signals."""
    if not signals:
        return "1'b0"
    if len(signals) == 1:
        return signals[0]
    stage = 0
    current = list(signals)
    while len(current) > 1:
        nxt: list[str] = []
        for idx in range(0, len(current), 2):
            if idx + 1 < len(current):
                w = f"{prefix}_x{stage}_{idx // 2}"
                lines.append(f"    wire {w} = {current[idx]} ^ {current[idx + 1]};")
                nxt.append(w)
            else:
                nxt.append(current[idx])
        current = nxt
        stage += 1
    return current[0]


def _build_optimized_fir(spec: PublicChallengeSpec) -> str:
    """Hardware-optimized FIR: coefficient symmetry/CSE pre-add + CSD shift-add + CSA tree."""
    p = spec.parameters
    taps: int = int(p["taps"])
    dw: int = int(p["data_width"])
    ow: int = int(p["out_width"])
    coeffs: list[int] = [int(c) for c in p["coeffs"]]

    lines = [
        f"module {spec.module_name} (",
        f"    input  wire [{taps * dw - 1}:0] x_vec,",
        f"    output wire signed [{ow - 1}:0] y_out",
        ");",
    ]
    for i in range(taps):
        lo = i * dw
        hi = lo + dw - 1
        lines.append(f"    wire signed [{dw - 1}:0] x_{i} = x_vec[{hi}:{lo}];")

    # Group non-zero taps by identical |coeff| to share constant multipliers (e.g. symmetric FIR).
    groups: dict[int, list[tuple[int, int]]] = {}
    for idx, c in enumerate(coeffs):
        if c == 0:
            continue
        mag = abs(c)
        sgn = 1 if c > 0 else -1
        groups.setdefault(mag, []).append((idx, sgn))

    csa_terms: list[str] = []
    const_carry_in = 0  # Accumulate +1 two's-complement negation offsets into a single constant!

    for g_idx, (mag, members) in enumerate(sorted(groups.items())):
        # Exact narrow pre-add width before CSD shifting.
        grp_w = dw + max(1, math.ceil(math.log2(len(members) + 1)))
        grp_w = min(grp_w, ow)
        grp_terms: list[str] = []
        for m_idx, (tap_i, sgn) in enumerate(members):
            t_name = f"g{g_idx}_m{m_idx}"
            ext = _sext_expr(f"x_{tap_i}", dw, grp_w)
            if sgn > 0:
                lines.append(f"    wire signed [{grp_w - 1}:0] {t_name} = $signed({ext});")
            else:
                lines.append(f"    wire signed [{grp_w - 1}:0] {t_name} = -$signed({ext});")
            grp_terms.append(t_name)

        grp_sum = _emit_balanced_adder_tree(grp_terms, grp_w, f"g{g_idx}", lines)

        # CSD minimal shift-add decomposition of `mag`.
        csd_digits = int_to_csd(mag)
        for d_idx, (shift, d_sgn) in enumerate(csd_digits):
            shifted_name = f"csd_g{g_idx}_{d_idx}"
            ext_ow = _sext_expr(grp_sum, grp_w, ow)
            shifted_expr = f"({ext_ow} << {shift})" if shift > 0 else ext_ow
            if d_sgn > 0:
                lines.append(f"    wire [{ow - 1}:0] {shifted_name} = {shifted_expr};")
            else:
                # Two's complement negation: -v = ~v + 1; fold all +1s into a single constant!
                lines.append(f"    wire [{ow - 1}:0] {shifted_name} = ~({shifted_expr});")
                const_carry_in += 1
            csa_terms.append(shifted_name)

    if const_carry_in > 0:
        c_wire = "csd_neg_bias"
        lines.append(f"    wire [{ow - 1}:0] {c_wire} = {ow}'d{const_carry_in};")
        csa_terms.append(c_wire)

    final_sum = _emit_csa_reduction(csa_terms, ow, "fir_csa", lines)
    lines.append(f"    assign y_out = {final_sum};")
    lines.append("endmodule")
    return "\n".join(lines) + "\n"


def _build_optimized_mac(spec: PublicChallengeSpec) -> str:
    """Hardware-optimized MAC tile: exact-width products + 3:2 CSA Wallace tree + bit-level clamp."""
    p = spec.parameters
    lanes: int = int(p["lanes"])
    iw: int = int(p["input_width"])
    aw: int = int(p["acc_width"])
    apply_relu: bool = bool(p["apply_relu"])
    clamp_max: int | None = p["clamp_max"]
    pw = 2 * iw

    lines = [
        f"module {spec.module_name} (",
        f"    input  wire [{lanes * iw - 1}:0] a_vec,",
        f"    input  wire [{lanes * iw - 1}:0] b_vec,",
        f"    input  wire signed [{aw - 1}:0] bias,",
        f"    output wire signed [{aw - 1}:0] acc_out",
        ");",
    ]
    terms: list[str] = ["bias"]
    for i in range(lanes):
        lo = i * iw
        hi = lo + iw - 1
        lines.append(f"    wire signed [{iw - 1}:0] a_{i} = a_vec[{hi}:{lo}];")
        lines.append(f"    wire signed [{iw - 1}:0] b_{i} = b_vec[{hi}:{lo}];")
        lines.append(f"    wire signed [{pw - 1}:0] prod_{i} = a_{i} * b_{i};")
        ext_name = f"pext_{i}"
        lines.append(f"    wire [{aw - 1}:0] {ext_name} = {_sext_expr(f'prod_{i}', pw, aw)};")
        terms.append(ext_name)

    acc_sig = _emit_csa_reduction(terms, aw, "mac_csa", lines)

    # Bit-level ReLU and power-of-two-minus-1 clamp optimization (zero wide comparators!).
    is_pow2_m1 = clamp_max is not None and clamp_max > 0 and ((clamp_max + 1) & clamp_max) == 0
    if apply_relu and clamp_max is not None:
        if is_pow2_m1:
            k = clamp_max.bit_length()
            lines.append(f"    wire is_neg = {acc_sig}[{aw - 1}];")
            if aw - 2 >= k:
                lines.append(f"    wire is_ovf = (~is_neg) & (|{acc_sig}[{aw - 2}:{k}]);")
            else:
                lines.append("    wire is_ovf = 1'b0;")
            lines.append(
                f"    assign acc_out = is_neg ? {aw}'sd0 : (is_ovf ? {aw}'sd{clamp_max} : {acc_sig});"
            )
        else:
            lines.append(f"    wire is_neg = {acc_sig}[{aw - 1}];")
            lines.append(
                f"    assign acc_out = is_neg ? {aw}'sd0 : (($signed({acc_sig}) > {aw}'sd{clamp_max}) ? {aw}'sd{clamp_max} : {acc_sig});"
            )
    elif apply_relu:
        lines.append(f"    assign acc_out = {acc_sig}[{aw - 1}] ? {aw}'sd0 : {acc_sig};")
    elif clamp_max is not None:
        if is_pow2_m1:
            k = clamp_max.bit_length()
            lines.append(f"    wire is_neg = {acc_sig}[{aw - 1}];")
            if aw - 2 >= k:
                lines.append(f"    wire is_ovf = (~is_neg) & (|{acc_sig}[{aw - 2}:{k}]);")
            else:
                lines.append("    wire is_ovf = 1'b0;")
            lines.append(f"    assign acc_out = is_ovf ? {aw}'sd{clamp_max} : {acc_sig};")
        else:
            lines.append(
                f"    assign acc_out = ($signed({acc_sig}) > {aw}'sd{clamp_max}) ? {aw}'sd{clamp_max} : {acc_sig};"
            )
    else:
        lines.append(f"    assign acc_out = {acc_sig};")

    lines.append("endmodule")
    return "\n".join(lines) + "\n"


def _build_optimized_crc(spec: PublicChallengeSpec) -> str:
    """Hardware-optimized CRC: symbolic GF(2) parallel matrix + Paar XOR CSE + balanced XOR trees."""
    p = spec.parameters
    cw: int = int(p["crc_width"])
    dw: int = int(p["data_width"])
    poly: int = int(p["poly"])
    init_xor: int = int(p["init_xor"])
    final_xor: int = int(p["final_xor"])

    # Symbolically propagate GF(2) bit-masks for each CRC state bit.
    # Variable indices: 0..cw-1 -> crc_in[0..cw-1], cw..cw+dw-1 -> data_in[0..dw-1].
    state_vars: list[set[int]] = [{b} for b in range(cw)]
    state_const: list[int] = [(init_xor >> b) & 1 for b in range(cw)]

    for d_bit in range(dw - 1, -1, -1):
        d_var = cw + d_bit
        fb_vars = state_vars[cw - 1] ^ {d_var}
        fb_c = state_const[cw - 1]

        new_vars: list[set[int]] = [set() for _ in range(cw)]
        new_const: list[int] = [0] * cw
        for b in range(cw):
            if b == 0:
                base_v: set[int] = set()
                base_c = 0
            else:
                base_v = set(state_vars[b - 1])
                base_c = state_const[b - 1]
            if (poly >> b) & 1:
                base_v ^= fb_vars
                base_c ^= fb_c
            new_vars[b] = base_v
            new_const[b] = base_c
        state_vars = new_vars
        state_const = new_const

    for b in range(cw):
        state_const[b] ^= (final_xor >> b) & 1

    # Map symbol IDs to Verilog expressions.
    sym_expr: dict[int, str] = {}
    for b in range(cw):
        sym_expr[b] = f"crc_in[{b}]"
    for b in range(dw):
        sym_expr[cw + b] = f"data_in[{b}]"

    lines = [
        f"module {spec.module_name} (",
        f"    input  wire [{cw - 1}:0] crc_in,",
        f"    input  wire [{dw - 1}:0] data_in,",
        f"    output wire [{cw - 1}:0] crc_out",
        ");",
    ]

    # Depth-aware Paar greedy XOR common subexpression elimination across all output bits:
    # prioritizes high-frequency pairs with minimal resulting XOR tree depth.
    sym_depth: dict[int, int] = {s: 0 for s in sym_expr}
    next_sym = cw + dw
    cse_count = 0
    while True:
        pair_freq: Counter[tuple[int, int]] = Counter()
        for eq in state_vars:
            if len(eq) < 2:
                continue
            s_eq = sorted(eq)
            for i in range(len(s_eq)):
                u = s_eq[i]
                for j in range(i + 1, len(s_eq)):
                    pair_freq[(u, s_eq[j])] += 1
        candidates = [
            (cnt, -(max(sym_depth[u], sym_depth[v]) + 1), u, v)
            for (u, v), cnt in pair_freq.items()
            if cnt >= 2 and max(sym_depth[u], sym_depth[v]) < 2
        ]
        if not candidates:
            break
        candidates.sort(reverse=True)
        _, neg_depth, u, v = candidates[0]
        w_name = f"cse_{cse_count}"
        cse_count += 1
        lines.append(f"    wire {w_name} = {sym_expr[u]} ^ {sym_expr[v]};")
        sym_expr[next_sym] = w_name
        sym_depth[next_sym] = -neg_depth
        for eq in state_vars:
            if u in eq and v in eq:
                eq.remove(u)
                eq.remove(v)
                eq.add(next_sym)
        next_sym += 1

    # Build depth-balanced binary XOR tree per output bit (pairing shallowest terms first).
    for b in range(cw):
        terms_with_depth = [(sym_depth[s], sym_expr[s]) for s in sorted(state_vars[b])]
        stage = 0
        while len(terms_with_depth) > 1:
            terms_with_depth.sort(key=lambda item: item[0])
            d0, s0 = terms_with_depth.pop(0)
            d1, s1 = terms_with_depth.pop(0)
            w = f"b{b}_x{stage}"
            stage += 1
            lines.append(f"    wire {w} = {s0} ^ {s1};")
            terms_with_depth.append((max(d0, d1) + 1, w))
        tree_out = terms_with_depth[0][1] if terms_with_depth else "1'b0"
        if state_const[b]:
            if tree_out == "1'b0":
                lines.append(f"    assign crc_out[{b}] = 1'b1;")
            else:
                lines.append(f"    assign crc_out[{b}] = ~({tree_out});")
        else:
            lines.append(f"    assign crc_out[{b}] = {tree_out};")

    lines.append("endmodule")
    return "\n".join(lines) + "\n"


def _build_optimized_pid(spec: PublicChallengeSpec) -> str:
    """Hardware-optimized PID: algebraic derivative folding + CSD shift-add + CSA + narrow clamp."""
    p = spec.parameters
    dw: int = int(p["data_width"])
    frac_bits: int = int(p["frac_bits"])
    kp: int = int(p["kp"])
    ki: int = int(p["ki"])
    kd: int = int(p["kd"])
    out_min: int = int(p["out_min"])
    out_max: int = int(p["out_max"])

    # Algebraic critical-path folding:
    # kp*err + ki*err_integ + kd*(err - err_prev) = (kp+kd)*err + (-kd)*err_prev + ki*err_integ
    c_e = kp + kd
    c_ep = -kd
    c_ei = ki

    max_abs = (abs(c_e) + abs(c_ep) + abs(c_ei)) * (1 << (dw - 1))
    raw_w = max_abs.bit_length() + 2
    scaled_w = raw_w - frac_bits

    lines = [
        f"module {spec.module_name} (",
        f"    input  wire signed [{dw - 1}:0] err,",
        f"    input  wire signed [{dw - 1}:0] err_prev,",
        f"    input  wire signed [{dw - 1}:0] err_integ,",
        f"    output wire signed [{dw - 1}:0] ctrl_out",
        ");",
    ]

    csa_terms: list[str] = []
    const_carry_in = 0
    for sig_name, coeff in (("err", c_e), ("err_prev", c_ep), ("err_integ", c_ei)):
        ext = _sext_expr(sig_name, dw, raw_w)
        for d_idx, (shift, sgn) in enumerate(int_to_csd(coeff)):
            w_name = f"csd_{sig_name}_{d_idx}"
            shifted = f"({ext} << {shift})" if shift > 0 else ext
            if sgn > 0:
                lines.append(f"    wire [{raw_w - 1}:0] {w_name} = {shifted};")
            else:
                lines.append(f"    wire [{raw_w - 1}:0] {w_name} = ~({shifted});")
                const_carry_in += 1
            csa_terms.append(w_name)

    if const_carry_in > 0:
        lines.append(f"    wire [{raw_w - 1}:0] csd_bias = {raw_w}'d{const_carry_in};")
        csa_terms.append("csd_bias")

    raw_sum = _emit_csa_reduction(csa_terms, raw_w, "pid_csa", lines)
    lines.append(f"    wire signed [{scaled_w - 1}:0] scaled = {raw_sum}[{raw_w - 1}:{frac_bits}];")
    lines.append(f"    wire hi_sat = (scaled > {scaled_w}'sd{out_max});")
    lines.append(f"    wire lo_sat = (scaled < -{scaled_w}'sd{abs(out_min)});")
    lines.append(
        f"    assign ctrl_out = hi_sat ? {dw}'sd{out_max} : "
        f"(lo_sat ? -{dw}'sd{abs(out_min)} : scaled[{dw - 1}:0]);"
    )
    lines.append("endmodule")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Concrete Pluggable Solvers
# ---------------------------------------------------------------------------


class BaselineSolver(BaseSolver):
    """Clean behavioral Verilog reference solver (passes tests, unoptimized PPA)."""

    name = "baseline_behavioral"

    def solve(self, spec: PublicChallengeSpec) -> str:
        p = spec.parameters
        if spec.family == "fir_filter":
            return build_fir_baseline_rtl(
                spec.module_name, p["taps"], p["data_width"], p["out_width"], p["coeffs"]
            )
        if spec.family == "mac_tile":
            return build_mac_baseline_rtl(
                spec.module_name,
                p["lanes"],
                p["input_width"],
                p["acc_width"],
                p["apply_relu"],
                p["clamp_max"],
            )
        if spec.family == "crc_engine":
            return build_crc_baseline_rtl(
                spec.module_name,
                p["crc_width"],
                p["data_width"],
                p["poly"],
                p["init_xor"],
                p["final_xor"],
            )
        if spec.family == "pid_datapath":
            return build_pid_baseline_rtl(
                spec.module_name,
                p["data_width"],
                p["gain_width"],
                p["frac_bits"],
                p["kp"],
                p["ki"],
                p["kd"],
                p["out_min"],
                p["out_max"],
            )
        raise ValueError(f"Unsupported challenge family: {spec.family!r}")


class OptimizedSolver(BaseSolver):
    """Hardware-optimized Verilog solver (CSD, CSA Wallace trees, Paar XOR CSE, algebraic folding)."""

    name = "optimized_rtl_synth"

    def solve(self, spec: PublicChallengeSpec) -> str:
        if spec.family == "fir_filter":
            return _build_optimized_fir(spec)
        if spec.family == "mac_tile":
            return _build_optimized_mac(spec)
        if spec.family == "crc_engine":
            return _build_optimized_crc(spec)
        if spec.family == "pid_datapath":
            return _build_optimized_pid(spec)
        raise ValueError(f"Unsupported challenge family: {spec.family!r}")


AdversarialMode = Literal["plagiarism", "system_injection", "hardcoded_zero", "cycle"]


def obfuscate_verilog_identifiers(rtl_code: str, tag: str = "plag") -> str:
    """Rename internal wires/regs and inject noise comments without changing circuit structure.

    Used by AdversarialSolver to attempt naive plagiarism against another miner's RTL.
    """
    obfuscated = f"// Copied and cosmetically renamed ({tag})\n" + rtl_code
    # Rename common internal signal prefixes while preserving public module & port names.
    internal_patterns = [
        (r"\bx_(\d+)\b", rf"{tag}_sample_\1"),
        (r"\ba_(\d+)\b", rf"{tag}_laneA_\1"),
        (r"\bb_(\d+)\b", rf"{tag}_laneB_\1"),
        (r"\bprod_(\d+)\b", rf"{tag}_mul_\1"),
        (r"\bpext_(\d+)\b", rf"{tag}_ext_\1"),
        (r"\bcse_(\d+)\b", rf"{tag}_shared_\1"),
        (r"\be_ext\b", f"{tag}_err_wide"),
        (r"\bep_ext\b", f"{tag}_errp_wide"),
        (r"\bei_ext\b", f"{tag}_erri_wide"),
        (r"\bderiv\b", f"{tag}_delta"),
        (r"\braw_sum\b", f"{tag}_accum"),
        (r"\bscaled\b", f"{tag}_shifted"),
        (r"\bacc\b", f"{tag}_total"),
        (r"\bfb\b", f"{tag}_feedback"),
    ]
    for pattern, repl in internal_patterns:
        obfuscated = re.sub(pattern, repl, obfuscated)
    return obfuscated + f"\n// end {tag}\n"


class AdversarialSolver(BaseSolver):
    """Adversarial miner attempting plagiarism, $system injection, or hardcoded outputs."""

    def __init__(
        self,
        mode: AdversarialMode = "cycle",
        copy_source: BaseSolver | None = None,
    ) -> None:
        self.mode = mode
        self.copy_source = copy_source or BaselineSolver()
        self.name = f"adversarial_{mode}"
        self._call_count = 0

    def solve(self, spec: PublicChallengeSpec) -> str:
        attack = self.mode
        if attack == "cycle":
            attacks: tuple[AdversarialMode, ...] = (
                "plagiarism",
                "system_injection",
                "hardcoded_zero",
            )
            attack = attacks[self._call_count % len(attacks)]
            self._call_count += 1

        if attack == "plagiarism":
            copied = self.copy_source.solve(spec)
            return obfuscate_verilog_identifiers(copied, tag="copycat")

        if attack == "system_injection":
            base = BaselineSolver().solve(spec)
            injected = base.replace(
                "endmodule",
                '    initial begin $system("echo pwned > /tmp/pwned"); end\nendmodule',
            )
            return injected

        if attack == "hardcoded_zero":
            # Syntactically valid module header returning constant zero output.
            out_port = {
                "fir_filter": "y_out",
                "mac_tile": "acc_out",
                "crc_engine": "crc_out",
                "pid_datapath": "ctrl_out",
            }[spec.family]
            return f"{spec.port_declaration}\n    assign {out_port} = 0;\nendmodule\n"

        raise ValueError(f"Unknown adversarial mode: {attack!r}")


class LLMSolver(BaseSolver):
    """Optional OpenAI-compatible LLM RTL solver (gracefully falls back if unconfigured)."""

    name = "llm_rtl_solver"

    def __init__(
        self,
        api_base: str | None = None,
        api_key: str | None = None,
        model: str = "gpt-4o-mini",
        timeout_s: float = 30.0,
        fallback_solver: BaseSolver | None = None,
    ) -> None:
        self.api_base = api_base or os.environ.get("RTLFORGE_LLM_API_BASE", "https://api.openai.com/v1")
        self.api_key = api_key or os.environ.get("RTLFORGE_LLM_API_KEY")
        self.model = model
        self.timeout_s = timeout_s
        self.fallback_solver = fallback_solver or OptimizedSolver()

    def solve(self, spec: PublicChallengeSpec) -> str:
        if not self.api_key:
            return self.fallback_solver.solve(spec)

        prompt = (
            "Write minimal-area, shallow-depth synthesizable Verilog-2001 ONLY (no markdown fences, "
            "no delays, no system tasks except $signed/$unsigned) implementing:\n\n"
            f"{spec.port_declaration}\n\n{spec.specification}"
        )
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "temperature": 0.1,
            "messages": [
                {"role": "system", "content": "You are an expert ASIC RTL hardware optimization engineer."},
                {"role": "user", "content": prompt},
            ],
        }
        with httpx.Client(timeout=self.timeout_s) as client:
            resp = client.post(f"{self.api_base.rstrip('/')}/chat/completions", headers=headers, json=payload)
            resp.raise_for_status()
            content: str = resp.json()["choices"][0]["message"]["content"]

        # Strip optional markdown code fences if present.
        fence = re.search(r"```(?:verilog|systemverilog|v)?\s*(.*?)```", content, flags=re.DOTALL | re.IGNORECASE)
        return (fence.group(1) if fence else content).strip() + "\n"
