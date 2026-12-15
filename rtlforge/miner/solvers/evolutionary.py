"""Small fixed template sweep using Yosys proxy feedback (legacy name Evolutionary).

Explores multiple silicon microarchitectures per challenge (Brent-Kung & Kogge-Stone
parallel-prefix adders, fused Baugh-Wooley partial-product Wallace trees, exact-width
CSD shift-add factoring, and depth-swept / mutated Paar GF(2) XOR CSE), evaluates each
candidate with a local Yosys fast-pass within a time budget, and returns the lowest-PPA
architecture.
"""

from __future__ import annotations

import math
import random
import time
from collections import Counter
from dataclasses import dataclass

from rtlforge.miner.solvers.core import (
    BaseSolver,
    _emit_balanced_adder_tree,
    _sext_expr,
    int_to_csd,
)
from rtlforge.protocol import PublicChallengeSpec
from rtlforge.verifier.eda import run_yosys_synth


@dataclass(frozen=True)
class CandidateEval:
    strategy: str
    ppa_cost: float
    gate_count: int
    logic_depth: int


# ---------------------------------------------------------------------------
# Parallel-Prefix Adders (Kogge-Stone & Brent-Kung) — O(log2 W) carry depth!
# ---------------------------------------------------------------------------


def _emit_kogge_stone_adder(
    a_sig: str,
    b_sig: str,
    width: int,
    prefix: str,
    lines: list[str],
    cin: str | None = None,
) -> str:
    """Emit a Kogge-Stone parallel-prefix adder with O(log2(width)) logic depth."""
    lines.append(f"    wire [{width - 1}:0] {prefix}_p0 = {a_sig} ^ {b_sig};")
    lines.append(f"    wire [{width - 1}:0] {prefix}_g0 = {a_sig} & {b_sig};")

    prev_p = f"{prefix}_p0"
    prev_g = f"{prefix}_g0"
    dist = 1
    stage = 1
    while dist < width:
        cur_p = f"{prefix}_p{stage}"
        cur_g = f"{prefix}_g{stage}"
        lines.append(f"    wire [{width - 1}:0] {cur_p};")
        lines.append(f"    wire [{width - 1}:0] {cur_g};")
        # Low bits [dist-1:0] pass through unchanged.
        lines.append(f"    assign {cur_p}[{dist - 1}:0] = {prev_p}[{dist - 1}:0];")
        lines.append(f"    assign {cur_g}[{dist - 1}:0] = {prev_g}[{dist - 1}:0];")
        # Upper bits combine with bit i - dist in parallel.
        lines.append(
            f"    assign {cur_p}[{width - 1}:{dist}] = "
            f"{prev_p}[{width - 1}:{dist}] & {prev_p}[{width - 1 - dist}:0];"
        )
        lines.append(
            f"    assign {cur_g}[{width - 1}:{dist}] = "
            f"{prev_g}[{width - 1}:{dist}] | ({prev_p}[{width - 1}:{dist}] & {prev_g}[{width - 1 - dist}:0]);"
        )
        prev_p = cur_p
        prev_g = cur_g
        dist <<= 1
        stage += 1

    sum_sig = f"{prefix}_sum"
    if cin is None:
        lines.append(
            f"    wire signed [{width - 1}:0] {sum_sig} = {prefix}_p0 ^ {{{prev_g}[{width - 2}:0], 1'b0}};"
        )
    else:
        lines.append(
            f"    wire [{width - 1}:0] {prefix}_c = "
            f"{{{prev_g}[{width - 2}:0] | ({prev_p}[{width - 2}:0] & {{{width - 1}{{{cin}}}}}), {cin}}};"
        )
        lines.append(f"    wire signed [{width - 1}:0] {sum_sig} = {prefix}_p0 ^ {prefix}_c;")
    return sum_sig


def _emit_brent_kung_adder(
    a_sig: str,
    b_sig: str,
    width: int,
    prefix: str,
    lines: list[str],
) -> str:
    """Emit a Ladner-Fischer / hybrid sparse-prefix adder (fewer prefix gates than Kogge-Stone)."""
    lines.append(f"    wire [{width - 1}:0] {prefix}_p0 = {a_sig} ^ {b_sig};")
    lines.append(f"    wire [{width - 1}:0] {prefix}_g0 = {a_sig} & {b_sig};")

    # Build prefix carries bit-by-bit using balanced Sklansky/Ladner-Fischer grouping:
    # Divide-and-conquer binary prefix tree computes all carries in ceil(log2(width)) levels
    # with only O(width * log2(width) / 2) prefix cells.
    g_map: dict[tuple[int, int], str] = {}
    p_map: dict[tuple[int, int], str] = {}
    for i in range(width):
        g_map[(i, i)] = f"{prefix}_g0[{i}]"
        p_map[(i, i)] = f"{prefix}_p0[{i}]"

    node_id = 0

    def get_gp(hi: int, lo: int) -> tuple[str, str]:
        nonlocal node_id
        key = (hi, lo)
        if key in g_map:
            return g_map[key], p_map[key]
        mid = (hi + lo) // 2
        g_hi, p_hi = get_gp(hi, mid + 1)
        g_lo, p_lo = get_gp(mid, lo)
        nid = node_id
        node_id += 1
        g_name = f"{prefix}_g_{nid}"
        p_name = f"{prefix}_p_{nid}"
        lines.append(f"    wire {g_name} = {g_hi} | ({p_hi} & {g_lo});")
        if lo > 0:
            lines.append(f"    wire {p_name} = {p_hi} & {p_lo};")
        else:
            p_name = "1'b0"
        g_map[key] = g_name
        p_map[key] = p_name
        return g_name, p_name

    carry_exprs = ["1'b0"]
    for i in range(1, width):
        g_i, _ = get_gp(i - 1, 0)
        carry_exprs.append(g_i)

    sum_sig = f"{prefix}_sum"
    lines.append(f"    wire [{width - 1}:0] {prefix}_c = {{{', '.join(reversed(carry_exprs))}}};")
    lines.append(f"    wire signed [{width - 1}:0] {sum_sig} = {prefix}_p0 ^ {prefix}_c;")
    return sum_sig


def _emit_csa_with_prefix_adder(
    terms: list[str],
    width: int,
    prefix: str,
    lines: list[str],
    adder_kind: str = "kogge_stone",
) -> str:
    """Reduce N vectors with 3:2 Carry-Save Adders, then sum final pair with parallel-prefix adder."""
    if not terms:
        z = f"{prefix}_zero"
        lines.append(f"    wire signed [{width - 1}:0] {z} = {width}'sd0;")
        return z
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

    if adder_kind == "kogge_stone":
        return _emit_kogge_stone_adder(current[0], current[1], width, f"{prefix}_ks", lines)
    if adder_kind == "sklansky":
        return _emit_brent_kung_adder(current[0], current[1], width, f"{prefix}_sk", lines)
    out_sig = f"{prefix}_sum"
    lines.append(
        f"    wire signed [{width - 1}:0] {out_sig} = $signed({current[0]}) + $signed({current[1]});"
    )
    return out_sig


# ---------------------------------------------------------------------------
# Family-Specific Multi-Architecture Candidate Generators
# ---------------------------------------------------------------------------


def _fir_candidate(
    spec: PublicChallengeSpec,
    *,
    adder_kind: str,
    preadd_prefix: bool,
) -> str:
    """FIR candidate: coefficient sharing + CSD + CSA reduction + parallel-prefix final adder."""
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

    groups: dict[int, list[tuple[int, int]]] = {}
    for idx, c in enumerate(coeffs):
        if c == 0:
            continue
        groups.setdefault(abs(c), []).append((idx, 1 if c > 0 else -1))

    csa_terms: list[str] = []
    const_carry_in = 0

    for g_idx, (mag, members) in enumerate(sorted(groups.items())):
        grp_w = min(ow, dw + max(1, math.ceil(math.log2(len(members) + 1))))
        if preadd_prefix and len(members) == 2 and members[0][1] == members[1][1]:
            # Fast parallel-prefix pre-adder for symmetric pairs!
            t0 = f"g{g_idx}_a"
            t1 = f"g{g_idx}_b"
            s0 = members[0][0]
            s1 = members[1][0]
            lines.append(f"    wire [{grp_w - 1}:0] {t0} = {_sext_expr(f'x_{s0}', dw, grp_w)};")
            lines.append(f"    wire [{grp_w - 1}:0] {t1} = {_sext_expr(f'x_{s1}', dw, grp_w)};")
            grp_sum = _emit_brent_kung_adder(t0, t1, grp_w, f"g{g_idx}_pa", lines)
            if members[0][1] < 0:
                neg_w = f"g{g_idx}_neg"
                lines.append(f"    wire signed [{grp_w - 1}:0] {neg_w} = -$signed({grp_sum});")
                grp_sum = neg_w
        else:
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

        for d_idx, (shift, d_sgn) in enumerate(int_to_csd(mag)):
            w_name = f"csd_g{g_idx}_{d_idx}"
            ext_ow = _sext_expr(grp_sum, grp_w, ow)
            shifted = f"({ext_ow} << {shift})" if shift > 0 else ext_ow
            if d_sgn > 0:
                lines.append(f"    wire [{ow - 1}:0] {w_name} = {shifted};")
            else:
                lines.append(f"    wire [{ow - 1}:0] {w_name} = ~({shifted});")
                const_carry_in += 1
            csa_terms.append(w_name)

    if const_carry_in > 0:
        lines.append(f"    wire [{ow - 1}:0] csd_bias = {ow}'d{const_carry_in};")
        csa_terms.append("csd_bias")

    final_sum = _emit_csa_with_prefix_adder(csa_terms, ow, "fir_ev", lines, adder_kind=adder_kind)
    lines.append(f"    assign y_out = {final_sum};")
    lines.append("endmodule")
    return "\n".join(lines) + "\n"


def _mac_candidate(
    spec: PublicChallengeSpec,
    *,
    adder_kind: str,
    fused_partial_products: bool,
) -> str:
    """MAC tile candidate: fused Baugh-Wooley partial products + global Wallace CSA + prefix adder."""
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
    const_offset = 0

    for i in range(lanes):
        lo = i * iw
        hi = lo + iw - 1
        lines.append(f"    wire signed [{iw - 1}:0] a_{i} = a_vec[{hi}:{lo}];")
        lines.append(f"    wire signed [{iw - 1}:0] b_{i} = b_vec[{hi}:{lo}];")
        if fused_partial_products:
            # Signed partial-product decomposition directly into the global CSA Wallace tree!
            # Avoids L separate carry-propagate adders inside per-lane multipliers.
            # For two's complement b = -b[iw-1]*2^(iw-1) + sum_{k=0}^{iw-2} b[k]*2^k:
            for k in range(iw - 1):
                mw = f"bm_{i}_{k}"
                pp = f"pp_{i}_{k}"
                lines.append(f"    wire [{iw - 1}:0] {mw} = {{{iw}{{b_{i}[{k}]}}}} & a_{i};")
                pad = aw - iw - k
                ext_a = f"{{{{{pad}{{{mw}[{iw - 1}]}}}}, {mw}}}" if pad > 0 else mw
                shifted = f"({ext_a} << {k})" if k > 0 else ext_a
                lines.append(f"    wire [{aw - 1}:0] {pp} = {shifted};")
                terms.append(pp)
            # MSB bit k = iw - 1 has negative weight: -(a_i & {iw{b_i[iw-1]}}) << (iw-1)
            # = (~(sext(a_i & mask) << (iw-1)) + 1)
            k_msb = iw - 1
            mw_m = f"bm_{i}_msb"
            pp_msb = f"pp_{i}_msb"
            lines.append(f"    wire [{iw - 1}:0] {mw_m} = {{{iw}{{b_{i}[{k_msb}]}}}} & a_{i};")
            pad_m = aw - iw - k_msb
            ext_m = f"{{{{{pad_m}{{{mw_m}[{iw - 1}]}}}}, {mw_m}}}" if pad_m > 0 else mw_m
            lines.append(f"    wire [{aw - 1}:0] {pp_msb} = ~(({ext_m}) << {k_msb});")
            terms.append(pp_msb)
            const_offset += 1
        else:
            lines.append(f"    wire signed [{pw - 1}:0] prod_{i} = a_{i} * b_{i};")
            ext_name = f"pext_{i}"
            lines.append(f"    wire [{aw - 1}:0] {ext_name} = {_sext_expr(f'prod_{i}', pw, aw)};")
            terms.append(ext_name)

    if const_offset > 0:
        lines.append(f"    wire [{aw - 1}:0] bw_bias = {aw}'d{const_offset};")
        terms.append("bw_bias")

    acc_sig = _emit_csa_with_prefix_adder(terms, aw, "mac_ev", lines, adder_kind=adder_kind)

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


def _crc_candidate(
    spec: PublicChallengeSpec,
    *,
    max_cse_depth: int,
    mutation_seed: int | None = None,
) -> str:
    """CRC candidate: GF(2) symbolic matrix + depth-parameterized / mutated Paar XOR CSE."""
    p = spec.parameters
    cw: int = int(p["crc_width"])
    dw: int = int(p["data_width"])
    poly: int = int(p["poly"])
    init_xor: int = int(p["init_xor"])
    final_xor: int = int(p["final_xor"])

    state_vars: list[set[int]] = [{b} for b in range(cw)]
    state_const: list[int] = [(init_xor >> b) & 1 for b in range(cw)]

    for d_bit in range(dw - 1, -1, -1):
        d_var = cw + d_bit
        fb_vars = state_vars[cw - 1] ^ {d_var}
        fb_c = state_const[cw - 1]
        new_vars: list[set[int]] = [set() for _ in range(cw)]
        new_const: list[int] = [0] * cw
        for b in range(cw):
            base_v: set[int] = set() if b == 0 else set(state_vars[b - 1])
            base_c = 0 if b == 0 else state_const[b - 1]
            if (poly >> b) & 1:
                base_v ^= fb_vars
                base_c ^= fb_c
            new_vars[b] = base_v
            new_const[b] = base_c
        state_vars = new_vars
        state_const = new_const

    for b in range(cw):
        state_const[b] ^= (final_xor >> b) & 1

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

    sym_depth: dict[int, int] = {s: 0 for s in sym_expr}
    next_sym = cw + dw
    cse_count = 0
    rng = random.Random(mutation_seed) if mutation_seed is not None else None

    if max_cse_depth > 0:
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
                if cnt >= 2 and max(sym_depth[u], sym_depth[v]) < max_cse_depth
            ]
            if not candidates:
                break
            candidates.sort(reverse=True)
            if rng is not None and len(candidates) > 1:
                top_k = min(3, len(candidates))
                pick = candidates[rng.randrange(top_k)]
            else:
                pick = candidates[0]
            _, neg_depth, u, v = pick
            w_name = f"ev_cse_{cse_count}"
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

    for b in range(cw):
        terms_with_depth = [(sym_depth[s], sym_expr[s]) for s in sorted(state_vars[b])]
        stage = 0
        while len(terms_with_depth) > 1:
            terms_with_depth.sort(key=lambda item: item[0])
            d0, s0 = terms_with_depth.pop(0)
            d1, s1 = terms_with_depth.pop(0)
            w = f"ev_b{b}_x{stage}"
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


def _pid_candidate(
    spec: PublicChallengeSpec,
    *,
    adder_kind: str,
    fold_derivative: bool,
) -> str:
    """PID candidate: algebraic derivative folding + CSD + CSA + parallel-prefix adder + fast sat."""
    p = spec.parameters
    dw: int = int(p["data_width"])
    frac_bits: int = int(p["frac_bits"])
    kp: int = int(p["kp"])
    ki: int = int(p["ki"])
    kd: int = int(p["kd"])
    out_min: int = int(p["out_min"])
    out_max: int = int(p["out_max"])

    if fold_derivative:
        c_e, c_ep, c_ei = kp + kd, -kd, ki
        max_abs = (abs(c_e) + abs(c_ep) + abs(c_ei)) * (1 << (dw - 1))
    else:
        max_abs = (abs(kp) + abs(ki) + 2 * abs(kd)) * (1 << (dw - 1))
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
    if fold_derivative:
        sig_coeffs = (("err", kp + kd), ("err_prev", -kd), ("err_integ", ki))
        for sig_name, coeff in sig_coeffs:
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
    else:
        # Prefix-subtractor derivative + CSD.
        dw1 = dw + 1
        lines.append(f"    wire [{dw1 - 1}:0] e_w = {_sext_expr('err', dw, dw1)};")
        lines.append(f"    wire [{dw1 - 1}:0] ep_inv = ~({_sext_expr('err_prev', dw, dw1)});")
        deriv = _emit_kogge_stone_adder("e_w", "ep_inv", dw1, "pid_dsub", lines, cin="1'b1")
        for sig_name, sw, coeff in (("err", dw, kp), ("err_integ", dw, ki), (deriv, dw1, kd)):
            ext = _sext_expr(sig_name, sw, raw_w)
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

    raw_sum = _emit_csa_with_prefix_adder(csa_terms, raw_w, "pid_ev", lines, adder_kind=adder_kind)
    lines.append(f"    wire signed [{scaled_w - 1}:0] scaled = {raw_sum}[{raw_w - 1}:{frac_bits}];")
    # Parallel-prefix subtraction comparators avoid deep ripple comparator chains!
    lines.append(f"    wire [{scaled_w}:0] s_ext = {_sext_expr('scaled', scaled_w, scaled_w + 1)};")
    lines.append(
        f"    wire [{scaled_w}:0] hi_neg = ~({scaled_w + 1}'sd{out_max});"
    )
    hi_diff = _emit_brent_kung_adder("s_ext", "hi_neg", scaled_w + 1, "pid_hicmp", lines)
    # scaled > out_max iff scaled + (~out_max) >= 0 (since ~out_max = -out_max - 1 => scaled - out_max - 1 >= 0)
    lines.append(f"    wire hi_sat = ~{hi_diff}[{scaled_w}];")
    lines.append(
        f"    wire [{scaled_w}:0] lo_pos = {scaled_w + 1}'sd{abs(out_min)};"
    )
    lo_diff = _emit_brent_kung_adder("s_ext", "lo_pos", scaled_w + 1, "pid_locmp", lines)
    # scaled < -abs(out_min) iff scaled + abs(out_min) < 0
    lines.append(f"    wire lo_sat = {lo_diff}[{scaled_w}];")
    lines.append(
        f"    assign ctrl_out = hi_sat ? {dw}'sd{out_max} : "
        f"(lo_sat ? -{dw}'sd{abs(out_min)} : scaled[{dw - 1}:0]);"
    )
    lines.append("endmodule")
    return "\n".join(lines) + "\n"


class EvolutionarySolver(BaseSolver):
    """Try up to three arithmetic or four CRC templates within a wall-time budget."""

    name = "evolutionary_yosys_search"

    def __init__(self, time_budget_s: float = 4.0) -> None:
        self.time_budget_s = time_budget_s
        self.last_search_trace: list[CandidateEval] = []

    def _generate_candidates(self, spec: PublicChallengeSpec) -> list[tuple[str, str]]:
        if spec.family == "fir_filter":
            return [
                ("fir_sklansky_preadd", _fir_candidate(spec, adder_kind="sklansky", preadd_prefix=True)),
                ("fir_kogge_stone_preadd", _fir_candidate(spec, adder_kind="kogge_stone", preadd_prefix=True)),
                ("fir_sklansky_tree", _fir_candidate(spec, adder_kind="sklansky", preadd_prefix=False)),
            ]
        if spec.family == "mac_tile":
            return [
                (
                    "mac_fused_bw_sklansky",
                    _mac_candidate(spec, adder_kind="sklansky", fused_partial_products=True),
                ),
                (
                    "mac_fused_bw_kogge",
                    _mac_candidate(spec, adder_kind="kogge_stone", fused_partial_products=True),
                ),
                (
                    "mac_csa_sklansky",
                    _mac_candidate(spec, adder_kind="sklansky", fused_partial_products=False),
                ),
            ]
        if spec.family == "crc_engine":
            seed_base = int(spec.challenge_id.split("_")[-1], 16)
            return [
                ("crc_cse_d3_mut1", _crc_candidate(spec, max_cse_depth=3, mutation_seed=seed_base + 3)),
                ("crc_cse_d2_mut1", _crc_candidate(spec, max_cse_depth=2, mutation_seed=seed_base + 1)),
                ("crc_cse_d2_mut2", _crc_candidate(spec, max_cse_depth=2, mutation_seed=seed_base + 7)),
                ("crc_cse_d1", _crc_candidate(spec, max_cse_depth=1)),
            ]
        if spec.family == "pid_datapath":
            return [
                ("pid_folded_sklansky", _pid_candidate(spec, adder_kind="sklansky", fold_derivative=True)),
                ("pid_folded_kogge", _pid_candidate(spec, adder_kind="kogge_stone", fold_derivative=True)),
                ("pid_unfolded_sklansky", _pid_candidate(spec, adder_kind="sklansky", fold_derivative=False)),
            ]
        raise ValueError(f"Unsupported challenge family: {spec.family!r}")

    def solve(self, spec: PublicChallengeSpec) -> str:
        candidates = self._generate_candidates(spec)
        deadline = time.monotonic() + self.time_budget_s
        best_rtl = candidates[0][1]
        best_ppa = float("inf")
        trace: list[CandidateEval] = []

        for idx, (strategy, rtl) in enumerate(candidates):
            if idx > 0 and time.monotonic() >= deadline:
                break
            synth = run_yosys_synth(rtl, top_module=spec.module_name, synth_timeout_s=10.0)
            if synth.ok and synth.ppa_cost is not None:
                trace.append(
                    CandidateEval(
                        strategy=strategy,
                        ppa_cost=synth.ppa_cost,
                        gate_count=int(synth.gate_count or 0),
                        logic_depth=int(synth.logic_depth or 0),
                    )
                )
                if synth.ppa_cost < best_ppa:
                    best_ppa = synth.ppa_cost
                    best_rtl = rtl

        self.last_search_trace = trace
        return best_rtl
