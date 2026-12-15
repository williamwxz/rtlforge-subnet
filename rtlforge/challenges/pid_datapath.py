"""Procedural fixed-point robotics motor-control PID datapath challenge family."""

from __future__ import annotations

from rtlforge.challenges.base import ChallengeInstance, derive_rng, verilog_hex
from rtlforge.protocol import PublicChallengeSpec


def _pid_reference(
    err: int,
    err_prev: int,
    err_integ: int,
    kp: int,
    ki: int,
    kd: int,
    frac_bits: int,
    out_min: int,
    out_max: int,
) -> int:
    deriv = err - err_prev
    raw = kp * err + ki * err_integ + kd * deriv
    scaled = raw >> frac_bits  # Python >> is arithmetic right shift (floor toward -inf).
    if scaled > out_max:
        return out_max
    if scaled < out_min:
        return out_min
    return scaled


def build_pid_baseline_rtl(
    module_name: str,
    data_width: int,
    gain_width: int,
    frac_bits: int,
    kp: int,
    ki: int,
    kd: int,
    out_min: int,
    out_max: int,
) -> str:
    """Naive behavioral fixed-point PID datapath (unoptimized reference baseline)."""
    # Deliberately straightforward behavioral RTL with wide multiplies and serial derivative.
    acc_w = data_width + gain_width + 6
    lines = [
        f"module {module_name} (",
        f"    input  wire signed [{data_width - 1}:0] err,",
        f"    input  wire signed [{data_width - 1}:0] err_prev,",
        f"    input  wire signed [{data_width - 1}:0] err_integ,",
        f"    output reg  signed [{data_width - 1}:0] ctrl_out",
        ");",
        f"    reg signed [{acc_w - 1}:0] e_ext;",
        f"    reg signed [{acc_w - 1}:0] ep_ext;",
        f"    reg signed [{acc_w - 1}:0] ei_ext;",
        f"    reg signed [{acc_w - 1}:0] deriv;",
        f"    reg signed [{acc_w - 1}:0] raw_sum;",
        f"    reg signed [{acc_w - 1}:0] scaled;",
        "    always @(*) begin",
        f"        e_ext   = {{{{{acc_w - data_width}{{err[{data_width - 1}]}}}}, err}};",
        f"        ep_ext  = {{{{{acc_w - data_width}{{err_prev[{data_width - 1}]}}}}, err_prev}};",
        f"        ei_ext  = {{{{{acc_w - data_width}{{err_integ[{data_width - 1}]}}}}, err_integ}};",
        "        deriv   = e_ext - ep_ext;",
        f"        raw_sum = (e_ext * {acc_w}'sd{kp}) + (ei_ext * {acc_w}'sd{ki}) + (deriv * {acc_w}'sd{kd});",
        f"        scaled  = raw_sum >>> {frac_bits};",
        f"        if (scaled > {acc_w}'sd{out_max}) ctrl_out = {data_width}'sd{out_max};",
        f"        else if (scaled < -{acc_w}'sd{abs(out_min)}) ctrl_out = -{data_width}'sd{abs(out_min)};",
        f"        else ctrl_out = scaled[{data_width - 1}:0];",
        "    end",
        "endmodule",
    ]
    return "\n".join(lines) + "\n"


def generate_pid_challenge(seed: str, epoch: int) -> ChallengeInstance:
    """Generate a procedural fixed-point robotics PID datapath challenge."""
    rng, challenge_id = derive_rng(seed, "pid_datapath", epoch)
    data_width = rng.choice([12, 16])
    frac_bits = rng.randint(4, 7)
    gain_width = frac_bits + 4
    max_gain = (1 << (gain_width - 1)) - 1

    def pick_gain(lo: int, hi: int) -> int:
        g = rng.randint(lo, hi)
        if (g & (g - 1)) == 0 and g > 3:
            g += 1
        return g

    kp = pick_gain(max(5, max_gain // 4), max_gain)
    ki = pick_gain(max(3, max_gain // 8), max(6, max_gain // 2))
    kd = pick_gain(max(5, max_gain // 5), max(10, (3 * max_gain) // 4))

    max_out_pos = (1 << (data_width - 1)) - 1
    out_max = rng.randint(max_out_pos // 2, max_out_pos - 1)
    out_min = -rng.randint(max_out_pos // 2, max_out_pos - 1)

    module_name = f"pid_datapath_e{epoch}"
    port_decl = (
        f"module {module_name} (\n"
        f"    input  wire signed [{data_width - 1}:0] err,\n"
        f"    input  wire signed [{data_width - 1}:0] err_prev,\n"
        f"    input  wire signed [{data_width - 1}:0] err_integ,\n"
        f"    output wire signed [{data_width - 1}:0] ctrl_out\n"
        f");"
    )
    spec = (
        f"Implement a purely combinational {data_width}-bit fixed-point (Q{gain_width - frac_bits}.{frac_bits}) "
        f"robotics motor-control PID datapath.\n"
        f"- Compute exact signed sum: raw = ({kp} * err) + ({ki} * err_integ) + ({kd} * (err - err_prev)).\n"
        f"- Arithmetic right shift: scaled = raw >>> {frac_bits}.\n"
        f"- Saturate `scaled` to signed range [{out_min}, {out_max}] to produce {data_width}-bit `ctrl_out`.\n"
        f"- Must be synthesizable Verilog-2001 with no delays, latches, or system tasks."
    )

    public_spec = PublicChallengeSpec(
        challenge_id=challenge_id,
        epoch=epoch,
        family="pid_datapath",
        seed=seed,
        module_name=module_name,
        port_declaration=port_decl,
        specification=spec,
        parameters={
            "data_width": data_width,
            "gain_width": gain_width,
            "frac_bits": frac_bits,
            "kp": kp,
            "ki": ki,
            "kd": kd,
            "out_min": out_min,
            "out_max": out_max,
        },
    )

    min_s = -(1 << (data_width - 1))
    max_s = (1 << (data_width - 1)) - 1
    vectors: list[tuple[int, int, int]] = [
        (0, 0, 0),
        (max_s, min_s, max_s),
        (min_s, max_s, min_s),
        (max_s, max_s, 0),
        (min_s, min_s, 0),
        (1, 0, 0),
        (-1, 0, 0),
        (10, 5, -3),
        (-10, -5, 3),
    ]
    # Mix small (non-saturated) and large (saturated) inputs to thoroughly exercise both datapath & clamps.
    small_bound = max(16, (1 << (data_width - 4)))
    for _ in range(41):
        vectors.append(
            (
                rng.randint(-small_bound, small_bound),
                rng.randint(-small_bound, small_bound),
                rng.randint(-small_bound, small_bound),
            )
        )
    for _ in range(30):
        vectors.append(
            (
                rng.randint(min_s, max_s),
                rng.randint(min_s, max_s),
                rng.randint(min_s, max_s),
            )
        )

    tb_lines = [
        "`timescale 1ns/1ps",
        "module tb_hidden;",
        f"    reg signed [{data_width - 1}:0] err;",
        f"    reg signed [{data_width - 1}:0] err_prev;",
        f"    reg signed [{data_width - 1}:0] err_integ;",
        f"    wire signed [{data_width - 1}:0] ctrl_out;",
        "    integer errors;",
        f"    {module_name} dut (.err(err), .err_prev(err_prev), .err_integ(err_integ), .ctrl_out(ctrl_out));",
        "    initial begin",
        "        errors = 0;",
    ]
    for idx, (e, ep, ei) in enumerate(vectors):
        exp = _pid_reference(e, ep, ei, kp, ki, kd, frac_bits, out_min, out_max)
        tb_lines.append(f"        err       = {verilog_hex(e, data_width)};")
        tb_lines.append(f"        err_prev  = {verilog_hex(ep, data_width)};")
        tb_lines.append(f"        err_integ = {verilog_hex(ei, data_width)};")
        tb_lines.append("        #1;")
        tb_lines.append(
            f"        if (ctrl_out !== {verilog_hex(exp, data_width)}) begin "
            f'$display("FAIL vec={idx} got=%h exp=%h", ctrl_out, {verilog_hex(exp, data_width)}); '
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

    baseline_rtl = build_pid_baseline_rtl(
        module_name, data_width, gain_width, frac_bits, kp, ki, kd, out_min, out_max
    )
    return ChallengeInstance(
        public_spec=public_spec,
        hidden_testbench="\n".join(tb_lines) + "\n",
        baseline_rtl=baseline_rtl,
        num_test_vectors=len(vectors),
        public_inputs=tuple(vectors),
    )
