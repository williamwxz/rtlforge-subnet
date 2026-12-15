"""Procedural parameterized signed FIR filter challenge family."""

from __future__ import annotations

import math

from rtlforge.challenges.base import ChallengeInstance, derive_rng, verilog_hex
from rtlforge.protocol import PublicChallengeSpec


def _generate_coefficients(rng, taps: int, coeff_width: int) -> list[int]:
    """Generate realistic linear-phase symmetric DSP FIR coefficients with non-trivial values."""
    max_mag = (1 << (coeff_width - 1)) - 1
    min_mag = max(3, max_mag // 8)
    half = (taps + 1) // 2
    half_coeffs: list[int] = []
    for idx in range(half):
        mag = rng.randint(min_mag, max_mag)
        # Avoid trivial pure powers-of-two for all taps so CSD optimization matters.
        if (mag & (mag - 1)) == 0 and mag > 3:
            mag -= 1
        sign = rng.choice([-1, 1]) if idx > 0 else 1
        half_coeffs.append(sign * mag)

    if taps % 2 == 0:
        coeffs = half_coeffs + list(reversed(half_coeffs))
    else:
        coeffs = half_coeffs + list(reversed(half_coeffs[:-1]))

    # Occasionally inject a zero tap pair (half-band FIR style) for dead-tap elimination.
    if taps >= 6 and rng.random() < 0.5:
        zero_idx = rng.randint(1, half - 1)
        coeffs[zero_idx] = 0
        coeffs[taps - 1 - zero_idx] = 0
    return coeffs


def _fir_reference(samples: list[int], coeffs: list[int]) -> int:
    return sum(x * c for x, c in zip(samples, coeffs))


def build_fir_baseline_rtl(
    module_name: str, taps: int, data_width: int, out_width: int, coeffs: list[int]
) -> str:
    """Clean, idiomatic behavioral Verilog FIR filter (unoptimized reference baseline)."""
    lines = [
        f"module {module_name} (",
        f"    input  wire [{taps * data_width - 1}:0] x_vec,",
        f"    output reg  signed [{out_width - 1}:0] y_out",
        ");",
    ]
    for i in range(taps):
        lo = i * data_width
        hi = lo + data_width - 1
        lines.append(f"    wire signed [{data_width - 1}:0] x_{i} = x_vec[{hi}:{lo}];")

    lines.append("    always @(*) begin")
    lines.append(f"        y_out = {out_width}'sd0;")
    for i, c in enumerate(coeffs):
        if c >= 0:
            c_lit = f"{out_width}'sd{c}"
        else:
            c_lit = f"-{out_width}'sd{abs(c)}"
        # Naive behavioral widening multiply + daisy-chain accumulation.
        lines.append(
            f"        y_out = y_out + ($signed({{{{{out_width - data_width}{{x_{i}[{data_width - 1}]}}}}, x_{i}}}) * ({c_lit}));"
        )
    lines.append("    end")
    lines.append("endmodule")
    return "\n".join(lines) + "\n"


def generate_fir_challenge(seed: str, epoch: int) -> ChallengeInstance:
    """Generate a procedural signed FIR filter challenge with hidden golden testbench."""
    rng, challenge_id = derive_rng(seed, "fir_filter", epoch)
    taps = rng.randint(4, 8)
    data_width = rng.choice([8, 10, 12, 16])
    coeff_width = min(10, data_width)
    coeffs = _generate_coefficients(rng, taps, coeff_width)

    max_abs_sum = sum(abs(c) for c in coeffs) * (1 << (data_width - 1))
    out_width = max(data_width + coeff_width + math.ceil(math.log2(taps + 1)), max_abs_sum.bit_length() + 2)
    module_name = f"fir_filter_e{epoch}"

    port_decl = (
        f"module {module_name} (\n"
        f"    input  wire [{taps * data_width - 1}:0] x_vec,\n"
        f"    output wire signed [{out_width - 1}:0] y_out\n"
        f");"
    )
    spec = (
        f"Implement a purely combinational {taps}-tap signed FIR filter.\n"
        f"- Input `x_vec` packs {taps} signed {data_width}-bit samples: "
        f"x[i] = $signed(x_vec[(i+1)*{data_width}-1 : i*{data_width}]) for i = 0..{taps - 1}.\n"
        f"- Integer tap coefficients: {coeffs}.\n"
        f"- Output `y_out` is exact signed {out_width}-bit sum: sum_{{i=0}}^{{{taps - 1}}} x[i] * coeff[i].\n"
        f"- Must be synthesizable Verilog-2001 with no delays, latches, or system tasks."
    )

    public_spec = PublicChallengeSpec(
        challenge_id=challenge_id,
        epoch=epoch,
        family="fir_filter",
        seed=seed,
        module_name=module_name,
        port_declaration=port_decl,
        specification=spec,
        parameters={
            "taps": taps,
            "data_width": data_width,
            "coeff_width": coeff_width,
            "out_width": out_width,
            "coeffs": coeffs,
        },
    )

    # Corner-case + randomized fuzz vectors.
    min_s = -(1 << (data_width - 1))
    max_s = (1 << (data_width - 1)) - 1
    vectors: list[list[int]] = [
        [0] * taps,
        [max_s] * taps,
        [min_s] * taps,
        [max_s if i % 2 == 0 else min_s for i in range(taps)],
        [min_s if i % 2 == 0 else max_s for i in range(taps)],
        [1 if i == 0 else 0 for i in range(taps)],
        [-1 if i == taps - 1 else 0 for i in range(taps)],
    ]
    for _ in range(73):
        vectors.append([rng.randint(min_s, max_s) for _ in range(taps)])

    tb_lines = [
        "`timescale 1ns/1ps",
        "module tb_hidden;",
        f"    reg [{taps * data_width - 1}:0] x_vec;",
        f"    wire signed [{out_width - 1}:0] y_out;",
        "    integer errors;",
        f"    {module_name} dut (.x_vec(x_vec), .y_out(y_out));",
        "    initial begin",
        "        errors = 0;",
    ]
    public_inputs = []
    for idx, sample_vec in enumerate(vectors):
        packed = 0
        mask = (1 << data_width) - 1
        for i, val in enumerate(sample_vec):
            packed |= (val & mask) << (i * data_width)
        expected = _fir_reference(sample_vec, coeffs)
        tb_lines.append(f"        x_vec = {verilog_hex(packed, taps * data_width)};")
        public_inputs.append((packed,))
        tb_lines.append("        #1;")
        tb_lines.append(
            f"        if (y_out !== {verilog_hex(expected, out_width)}) begin "
            f'$display("FAIL vec={idx} got=%h exp=%h", y_out, {verilog_hex(expected, out_width)}); '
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

    baseline_rtl = build_fir_baseline_rtl(module_name, taps, data_width, out_width, coeffs)
    return ChallengeInstance(
        public_spec=public_spec,
        hidden_testbench="\n".join(tb_lines) + "\n",
        baseline_rtl=baseline_rtl,
        num_test_vectors=len(vectors),
        public_inputs=tuple(public_inputs),
    )
