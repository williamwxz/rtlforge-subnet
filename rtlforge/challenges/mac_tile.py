"""Procedural Edge-AI INT4/INT8 vectorized MAC tile challenge family."""

from __future__ import annotations

import math

from rtlforge.challenges.base import ChallengeInstance, derive_rng, verilog_hex
from rtlforge.protocol import PublicChallengeSpec


def _mac_reference(
    a_vals: list[int],
    b_vals: list[int],
    bias: int,
    apply_relu: bool,
    clamp_max: int | None,
    acc_width: int,
) -> int:
    total = bias + sum(a * b for a, b in zip(a_vals, b_vals))
    # Wrap to signed acc_width before post-op if needed (spec guarantees no overflow in range,
    # but exact two's-complement wrap ensures bit-exactness on extreme corners).
    mask = (1 << acc_width) - 1
    wrapped = total & mask
    if wrapped >= (1 << (acc_width - 1)):
        wrapped -= 1 << acc_width
    if apply_relu and wrapped < 0:
        wrapped = 0
    if clamp_max is not None and wrapped > clamp_max:
        wrapped = clamp_max
    return wrapped


def build_mac_baseline_rtl(
    module_name: str,
    lanes: int,
    input_width: int,
    acc_width: int,
    apply_relu: bool,
    clamp_max: int | None,
) -> str:
    """Clean behavioral Verilog vectorized MAC tile (unoptimized reference baseline)."""
    lines = [
        f"module {module_name} (",
        f"    input  wire [{lanes * input_width - 1}:0] a_vec,",
        f"    input  wire [{lanes * input_width - 1}:0] b_vec,",
        f"    input  wire signed [{acc_width - 1}:0] bias,",
        f"    output reg  signed [{acc_width - 1}:0] acc_out",
        ");",
        f"    reg signed [{acc_width - 1}:0] acc;",
    ]
    for i in range(lanes):
        lo = i * input_width
        hi = lo + input_width - 1
        lines.append(f"    wire signed [{input_width - 1}:0] a_{i} = a_vec[{hi}:{lo}];")
        lines.append(f"    wire signed [{input_width - 1}:0] b_{i} = b_vec[{hi}:{lo}];")

    lines.append("    always @(*) begin")
    lines.append("        acc = bias;")
    pad = acc_width - input_width
    for i in range(lanes):
        # Naive behavioral widening multiply + serial ripple accumulation chain.
        lines.append(
            f"        acc = acc + ($signed({{{{{pad}{{a_{i}[{input_width - 1}]}}}}, a_{i}}}) "
            f"* $signed({{{{{pad}{{b_{i}[{input_width - 1}]}}}}, b_{i}}}));"
        )
    if apply_relu and clamp_max is not None:
        lines.append(f"        if (acc < {acc_width}'sd0) acc_out = {acc_width}'sd0;")
        lines.append(f"        else if (acc > {acc_width}'sd{clamp_max}) acc_out = {acc_width}'sd{clamp_max};")
        lines.append("        else acc_out = acc;")
    elif apply_relu:
        lines.append(f"        if (acc < {acc_width}'sd0) acc_out = {acc_width}'sd0;")
        lines.append("        else acc_out = acc;")
    elif clamp_max is not None:
        lines.append(f"        if (acc > {acc_width}'sd{clamp_max}) acc_out = {acc_width}'sd{clamp_max};")
        lines.append("        else acc_out = acc;")
    else:
        lines.append("        acc_out = acc;")
    lines.append("    end")
    lines.append("endmodule")
    return "\n".join(lines) + "\n"


def generate_mac_challenge(seed: str, epoch: int) -> ChallengeInstance:
    """Generate a procedural Edge-AI INT4/INT8 MAC tile challenge."""
    rng, challenge_id = derive_rng(seed, "mac_tile", epoch)
    lanes = rng.randint(4, 8)
    input_width = rng.choice([4, 8])
    min_acc = 2 * input_width + math.ceil(math.log2(lanes + 1)) + 2
    acc_width = max(min_acc, 16 if input_width == 4 else 22)
    apply_relu = rng.choice([True, False])
    use_clamp = rng.choice([True, False]) if apply_relu else True
    clamp_max: int | None = None
    if use_clamp:
        clamp_bits = rng.randint(max(6, input_width + 2), acc_width - 3)
        clamp_max = (1 << clamp_bits) - 1

    module_name = f"mac_tile_e{epoch}"
    port_decl = (
        f"module {module_name} (\n"
        f"    input  wire [{lanes * input_width - 1}:0] a_vec,\n"
        f"    input  wire [{lanes * input_width - 1}:0] b_vec,\n"
        f"    input  wire signed [{acc_width - 1}:0] bias,\n"
        f"    output wire signed [{acc_width - 1}:0] acc_out\n"
        f");"
    )
    post_desc = []
    if apply_relu:
        post_desc.append("ReLU (clamp negative values to 0)")
    if clamp_max is not None:
        post_desc.append(f"upper saturation clamp at {clamp_max}")
    post_text = ", then ".join(post_desc) if post_desc else "no post-activation"

    spec = (
        f"Implement a purely combinational Edge-AI INT{input_width} {lanes}-lane vectorized MAC tile.\n"
        f"- Inputs `a_vec` and `b_vec` each pack {lanes} signed {input_width}-bit lanes.\n"
        f"- Compute signed {acc_width}-bit sum: acc = bias + sum_{{i=0}}^{{{lanes - 1}}} a[i] * b[i].\n"
        f"- Apply {post_text} to produce signed {acc_width}-bit `acc_out`.\n"
        f"- Must be synthesizable Verilog-2001 with no delays, latches, or system tasks."
    )

    public_spec = PublicChallengeSpec(
        challenge_id=challenge_id,
        epoch=epoch,
        family="mac_tile",
        seed=seed,
        module_name=module_name,
        port_declaration=port_decl,
        specification=spec,
        parameters={
            "lanes": lanes,
            "input_width": input_width,
            "acc_width": acc_width,
            "apply_relu": apply_relu,
            "clamp_max": clamp_max,
        },
    )

    min_v = -(1 << (input_width - 1))
    max_v = (1 << (input_width - 1)) - 1
    bias_bound = 1 << (acc_width - 4)

    vectors: list[tuple[list[int], list[int], int]] = [
        ([0] * lanes, [0] * lanes, 0),
        ([max_v] * lanes, [max_v] * lanes, 0),
        ([min_v] * lanes, [min_v] * lanes, 0),
        ([max_v] * lanes, [min_v] * lanes, 0),
        ([max_v] * lanes, [max_v] * lanes, clamp_max if clamp_max is not None else 100),
        ([min_v] * lanes, [max_v] * lanes, -50),
    ]
    for _ in range(74):
        a_v = [rng.randint(min_v, max_v) for _ in range(lanes)]
        b_v = [rng.randint(min_v, max_v) for _ in range(lanes)]
        bias = rng.randint(-bias_bound, bias_bound)
        vectors.append((a_v, b_v, bias))

    mask = (1 << input_width) - 1
    tb_lines = [
        "`timescale 1ns/1ps",
        "module tb_hidden;",
        f"    reg [{lanes * input_width - 1}:0] a_vec;",
        f"    reg [{lanes * input_width - 1}:0] b_vec;",
        f"    reg signed [{acc_width - 1}:0] bias;",
        f"    wire signed [{acc_width - 1}:0] acc_out;",
        "    integer errors;",
        f"    {module_name} dut (.a_vec(a_vec), .b_vec(b_vec), .bias(bias), .acc_out(acc_out));",
        "    initial begin",
        "        errors = 0;",
    ]
    public_inputs = []
    for idx, (a_v, b_v, bias) in enumerate(vectors):
        a_pack = sum((val & mask) << (i * input_width) for i, val in enumerate(a_v))
        b_pack = sum((val & mask) << (i * input_width) for i, val in enumerate(b_v))
        exp = _mac_reference(a_v, b_v, bias, apply_relu, clamp_max, acc_width)
        tb_lines.append(f"        a_vec = {verilog_hex(a_pack, lanes * input_width)};")
        tb_lines.append(f"        b_vec = {verilog_hex(b_pack, lanes * input_width)};")
        tb_lines.append(f"        bias  = {verilog_hex(bias, acc_width)};")
        public_inputs.append((a_pack, b_pack, bias))
        tb_lines.append("        #1;")
        tb_lines.append(
            f"        if (acc_out !== {verilog_hex(exp, acc_width)}) begin "
            f'$display("FAIL vec={idx} got=%h exp=%h", acc_out, {verilog_hex(exp, acc_width)}); '
            "errors = errors + 1; end"
        )
    tb_lines.extend(
        [
            '        if (errors == 0) $display("RTLFORGE_PASS vectors=%0d", ' + str(len(vectors)) + ");",
            '        else begin $display("RTLFORGE_FAIL errors=%0d", errors); $fatal(1, "Mismatch"); end',
            "        $finish;",
            "    end",
            "endmodule",
        ]
    )

    baseline_rtl = build_mac_baseline_rtl(
        module_name, lanes, input_width, acc_width, apply_relu, clamp_max
    )
    return ChallengeInstance(
        public_spec=public_spec,
        hidden_testbench="\n".join(tb_lines) + "\n",
        baseline_rtl=baseline_rtl,
        num_test_vectors=len(vectors),
        public_inputs=tuple(public_inputs),
    )
