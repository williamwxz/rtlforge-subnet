"""Fixed PID proof. Normalize the exact Yosys words, then SAT-check each suffix."""

import hashlib
import json
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path("build/physical")
TOP = "pid_datapath_e0"
INPUTS = ("err", "err_prev", "err_integ")
EXPECTED = (632, -154, 144, 0)  # coefficients of the three signed inputs and 1


def require(ok, message):
    if not ok:
        raise ValueError(message)


def constant(bits):
    require(set(bits) <= {"0", "1"}, "unsupported word or sign extension")
    return int("".join(reversed(bits)), 2)


def normalize(module, cuts, width):
    """Follow whole words only. Arithmetic wraps modulo 2**width."""
    ports = module["ports"]
    require(set(ports) == {*INPUTS, "ctrl_out"}, "ports")
    for name, p in ports.items():
        require(
            p["direction"] == ("output" if name == "ctrl_out" else "input")
            and len(p["bits"]) == 16
            and p["signed"] == 1
            and not p.get("upto")
            and not p.get("offset"),
            "signed port shape",
        )
    drivers = {tuple(c["connections"]["Y"]): c for c in module["cells"].values()}

    def word(name):
        bits = tuple(module["netnames"][name]["bits"])
        require(len(bits) == width and bits in drivers, "cut width or driver")
        return bits

    def operands(bits, kind):
        cell = drivers[bits]
        require(cell["type"] == kind and len(bits) == width, "wrong operator or width")
        args = [tuple(cell["connections"][k]) for k in ("A", "B") if k in cell["connections"]]
        require(len(args[0]) == width, "narrow operand")
        if kind == "$shl":
            require(constant(args[1]) < width, "overshift")
        elif kind != "$not":
            require(len(args[1]) == width, "narrow operand")
        return args

    pending = [word(name) for name in cuts]
    if width == 27:
        # Undo eight 3:2 compressors in reverse topological order. Multiset
        # replacement preserves the modular sum even across nonuniform levels.
        for tag in ("4_0", "3_0", "2_0", "1_1", "1_0", "0_2", "0_1", "0_0"):
            s, c = word("pid_ev_s" + tag), word("pid_ev_c" + tag)
            pending.remove(s)
            pending.remove(c)
            ab, d = operands(s, "$xor")
            a, b = operands(ab, "$xor")
            majority, shift = operands(c, "$shl")
            require(constant(shift) == 1, "carry shift")
            pair, last = operands(majority, "$or")
            first, second = operands(pair, "$or")
            require(
                [operands(v, "$and") for v in (first, second, last)] == [[a, b], [b, d], [a, d]],
                "carry inputs",
            )
            pending.extend([a, b, d])

    def affine(bits):
        # Recognize exact sign replication, including the input MSB.
        for i, name in enumerate(INPUTS):
            src = ports[name]["bits"]
            if bits == tuple(src + [src[-1]] * (width - 16)):
                return [int(i == j) for j in range(4)]
        if bits not in drivers:
            return [0, 0, 0, constant(bits)]
        op = drivers[bits]["type"]
        args = operands(bits, op)
        a = affine(args[0])
        if op == "$not":
            return [-v - int(i == 3) for i, v in enumerate(a)]
        if op in ("$mul", "$shl"):
            k = constant(args[1])
            return [v * (k if op == "$mul" else 1 << k) for v in a]
        require(op in ("$add", "$sub"), "nonlinear operand")
        return [x + y if op == "$add" else x - y for x, y in zip(a, affine(args[1]), strict=True)]

    coeffs = [sum(col) for col in zip(*map(affine, pending), strict=True)]
    require(
        all((x - y) % (1 << width) == 0 for x, y in zip(coeffs, EXPECTED, strict=True)),
        "coefficients",
    )
    require(sum(map(abs, EXPECTED[:3])) * 32768 < 1 << (width - 1), "signed overflow")
    return coeffs


def prove(rtl, design):
    cuts, width = (
        (["raw_sum"], 32) if design == "baseline" else (["pid_ev_s4_0", "pid_ev_c4_0"], 27)
    )
    with tempfile.TemporaryDirectory() as tmp:

        def yosys(commands):
            result = subprocess.run(
                ["yosys", "-p", commands],
                cwd=tmp,
                capture_output=True,
                text=True,
                timeout=20,
                check=True,
            )
            return result.stdout

        Path(tmp, "dut.v").write_bytes(rtl)
        read = "read_verilog dut.v; proc -noopt; check -assert; "
        yosys(read + "write_json dut.json")
        module = json.loads(Path(tmp, "dut.json").read_text())["modules"][TOP]
        coeffs = normalize(module, cuts, width)
        # Expose the exact same wires as fresh inputs, leaving the original
        # inputs free too. No assumptions about reachable carry pairs.
        Path(tmp, "ref.v").write_text(f"""
module reference(input signed [15:0] err, err_prev, err_integ,
                 input [{width - 1}:0] {", ".join(cuts)}, output signed [15:0] ctrl_out);
  wire signed [{width - 1}:0] raw = {" + ".join(cuts)};
  wire signed [31:0] extended = raw;
  wire signed [31:0] scaled = extended >>> 6;
  assign ctrl_out = scaled > 27487 ? 27487 : scaled < -23354 ? -23354 : scaled;
endmodule
""")
        log = yosys(
            "read_json dut.json; expose -input "
            + " ".join("w:" + name for name in cuts)
            + "; opt_clean; check -assert; read_verilog ref.v; "
            + f"miter -equiv -flatten reference {TOP} comparison; prep -top comparison; "
            + "sat -set-def-inputs -prove trigger 0 -timeout 10 -show-inputs"
        )
        if "SAT proof finished - model found: FAIL!" in log:
            raise ValueError("suffix counterexample")
        require("SAT proof finished - no model found: SUCCESS!" in log, "inconclusive SAT")
        return {"width": width, "coefficients": coeffs, "suffix": "proved", "cut_inputs": cuts}


def main():
    start = time.monotonic()
    archive = json.loads(Path("docs/physical/results.json").read_text())
    report = {"yosys": subprocess.check_output(["yosys", "-V"], text=True).strip()}
    report.update(
        challenge_id=archive["challenge_id"], input_bits=48, output_bits=16, checked_route_inputs=[]
    )
    for name in ("baseline", "evolutionary"):
        rtl = (ROOT / f"{name}.v").read_bytes()
        digest = hashlib.sha256(rtl).hexdigest()
        require(digest == archive[name]["sha256"], "routed hash mismatch")
        for work in (ROOT / f"{name}-3.0", ROOT / f"{name}-1.7"):
            if work.exists():
                require((work / "design.v").read_bytes() == rtl, "layout input mismatch")
                report["checked_route_inputs"].append(work.name)
        report[name] = {"sha256": digest, **prove(rtl, name)}
    report["proof_seconds"] = round(time.monotonic() - start, 4)
    # Run inside the proof boundary so the archive hash cannot reject a mutant first.
    report["controls"] = {}
    controls = [
        ("baseline", "32'sd478", "32'sd479", "coefficients"),
        ("baseline", ">>> 6", ">> 6", "suffix counterexample"),
        ("evolutionary", "11{err[15]}", "11{err[14]}", "unsupported word or sign extension"),
        ("evolutionary", "27'd4", "27'd3", "coefficients"),
        ("evolutionary", "<< 1);", "<< 2);", "carry shift"),
        (
            "evolutionary",
            "pid_ev_sk_p0 ^ pid_ev_sk_c",
            "pid_ev_sk_p0 | pid_ev_sk_c",
            "suffix counterexample",
        ),
        ("evolutionary", "16'sd27487", "16'sd27486", "suffix counterexample"),
        ("evolutionary", "scaled[15:0]", "scaled[15:0] ^ 16'h0001", "suffix counterexample"),
    ]
    for name, old, new, expected in controls:
        text = (ROOT / f"{name}.v").read_text()
        require(old in text, "missing mutation site")
        try:
            prove(text.replace(old, new, 1).encode(), name)
        except ValueError as err:
            require(str(err) == expected, f"unexpected rejection: {err}")
            report["controls"][f"{name} {old} -> {new}"] = str(err)
        else:
            raise ValueError(f"accepted {new}")
    report["total_seconds"] = round(time.monotonic() - start, 4)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
