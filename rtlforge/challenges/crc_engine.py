"""Procedural parameterized combinational CRC engine challenge family."""

from __future__ import annotations

from rtlforge.challenges.base import ChallengeInstance, derive_rng, verilog_hex
from rtlforge.protocol import PublicChallengeSpec


def _crc_reference(
    crc_in: int,
    data_in: int,
    crc_width: int,
    data_width: int,
    poly: int,
    init_xor: int,
    final_xor: int,
) -> int:
    """Bit-serial MSB-first CRC update reference model."""
    mask = (1 << crc_width) - 1
    c = (crc_in ^ init_xor) & mask
    msb_bit = 1 << (crc_width - 1)
    for bit_idx in range(data_width - 1, -1, -1):
        d_bit = (data_in >> bit_idx) & 1
        fb = ((c & msb_bit) != 0) ^ (d_bit != 0)
        c = (c << 1) & mask
        if fb:
            c ^= poly & mask
    return (c ^ final_xor) & mask


def build_crc_baseline_rtl(
    module_name: str,
    crc_width: int,
    data_width: int,
    poly: int,
    init_xor: int,
    final_xor: int,
) -> str:
    """Unrolled bit-serial behavioral CRC engine (naive reference baseline)."""
    poly_hex = verilog_hex(poly, crc_width)
    init_hex = verilog_hex(init_xor, crc_width)
    final_hex = verilog_hex(final_xor, crc_width)
    lines = [
        f"module {module_name} (",
        f"    input  wire [{crc_width - 1}:0] crc_in,",
        f"    input  wire [{data_width - 1}:0] data_in,",
        f"    output reg  [{crc_width - 1}:0] crc_out",
        ");",
        f"    reg [{crc_width - 1}:0] c;",
        "    reg fb;",
        "    integer i;",
        "    always @(*) begin",
        f"        c = crc_in ^ {init_hex};",
        f"        for (i = {data_width - 1}; i >= 0; i = i - 1) begin",
        f"            fb = c[{crc_width - 1}] ^ data_in[i];",
        f"            if (fb) c = ({{c[{crc_width - 2}:0], 1'b0}}) ^ {poly_hex};",
        f"            else    c = ({{c[{crc_width - 2}:0], 1'b0}});",
        "        end",
        f"        crc_out = c ^ {final_hex};",
        "    end",
        "endmodule",
    ]
    return "\n".join(lines) + "\n"


def generate_crc_challenge(seed: str, epoch: int) -> ChallengeInstance:
    """Generate a procedural combinational CRC engine challenge."""
    rng, challenge_id = derive_rng(seed, "crc_engine", epoch)
    crc_width = rng.choice([8, 16])
    data_width = rng.choice([8, 16])
    # Generate a randomized non-trivial CRC polynomial (odd LSB, dense enough to stress XOR depth).
    if crc_width == 8:
        poly = (rng.randint(0x05, 0xFF) | 0x01) & 0xFF
        if poly.bit_count() < 3:
            poly |= 0x25
    else:
        poly = (rng.randint(0x0801, 0xFFFF) | 0x0001) & 0xFFFF
        if poly.bit_count() < 5:
            poly |= 0x1021

    init_xor = rng.randint(0, (1 << crc_width) - 1)
    final_xor = rng.randint(0, (1 << crc_width) - 1)
    module_name = f"crc_engine_e{epoch}"

    port_decl = (
        f"module {module_name} (\n"
        f"    input  wire [{crc_width - 1}:0] crc_in,\n"
        f"    input  wire [{data_width - 1}:0] data_in,\n"
        f"    output wire [{crc_width - 1}:0] crc_out\n"
        f");"
    )
    spec = (
        f"Implement a purely combinational MSB-first CRC-{crc_width} update engine over {data_width}-bit data.\n"
        f"- Start state: c = crc_in ^ 0x{init_xor:0{crc_width // 4}x}.\n"
        f"- For i = {data_width - 1} down to 0: fb = c[{crc_width - 1}] ^ data_in[i]; "
        f"c = (c << 1) ^ (fb ? 0x{poly:0{crc_width // 4}x} : 0).\n"
        f"- Output: crc_out = c ^ 0x{final_xor:0{crc_width // 4}x}.\n"
        f"- Must be synthesizable Verilog-2001 with no delays, latches, or system tasks."
    )

    public_spec = PublicChallengeSpec(
        challenge_id=challenge_id,
        epoch=epoch,
        family="crc_engine",
        seed=seed,
        module_name=module_name,
        port_declaration=port_decl,
        specification=spec,
        parameters={
            "crc_width": crc_width,
            "data_width": data_width,
            "poly": poly,
            "init_xor": init_xor,
            "final_xor": final_xor,
        },
    )

    crc_max = (1 << crc_width) - 1
    data_max = (1 << data_width) - 1
    vectors: list[tuple[int, int]] = [
        (0, 0),
        (crc_max, data_max),
        (0, data_max),
        (crc_max, 0),
        (0xAAAA & crc_max, 0x5555 & data_max),
        (0x5555 & crc_max, 0xAAAA & data_max),
        (1, 1),
        (1 << (crc_width - 1), 1 << (data_width - 1)),
    ]
    for _ in range(72):
        vectors.append((rng.randint(0, crc_max), rng.randint(0, data_max)))

    tb_lines = [
        "`timescale 1ns/1ps",
        "module tb_hidden;",
        f"    reg [{crc_width - 1}:0] crc_in;",
        f"    reg [{data_width - 1}:0] data_in;",
        f"    wire [{crc_width - 1}:0] crc_out;",
        "    integer errors;",
        f"    {module_name} dut (.crc_in(crc_in), .data_in(data_in), .crc_out(crc_out));",
        "    initial begin",
        "        errors = 0;",
    ]
    for idx, (c_in, d_in) in enumerate(vectors):
        exp = _crc_reference(c_in, d_in, crc_width, data_width, poly, init_xor, final_xor)
        tb_lines.append(f"        crc_in  = {verilog_hex(c_in, crc_width)};")
        tb_lines.append(f"        data_in = {verilog_hex(d_in, data_width)};")
        tb_lines.append("        #1;")
        tb_lines.append(
            f"        if (crc_out !== {verilog_hex(exp, crc_width)}) begin "
            f'$display("FAIL vec={idx} got=%h exp=%h", crc_out, {verilog_hex(exp, crc_width)}); '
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

    baseline_rtl = build_crc_baseline_rtl(
        module_name, crc_width, data_width, poly, init_xor, final_xor
    )
    return ChallengeInstance(
        public_spec=public_spec,
        hidden_testbench="\n".join(tb_lines) + "\n",
        baseline_rtl=baseline_rtl,
        num_test_vectors=len(vectors),
        public_inputs=tuple(vectors),
    )
