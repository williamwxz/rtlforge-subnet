"""Supplemental exact checks for specific circuit forms after a SAT timeout."""

import hashlib
import json
import re
import subprocess
import tempfile
from dataclasses import replace
from pathlib import Path

from .bench import ENV, cases, design, formal, measure


def signature(module):
    # Bit zero is the constant coefficient. Remaining bits represent independent inputs.
    values = {"0": 0, "1": 1}
    drivers = {}
    idx = 1
    outputs = []
    for name, port in sorted(module["ports"].items()):
        for bit in port["bits"]:
            if port["direction"] == "input":
                values[bit] = 1 << idx
                idx += 1
            else:
                outputs.append(bit)
    for cell in module["cells"].values():
        pins = cell["connections"]
        drivers[pins["Y"][0]] = (cell["type"], pins)

    def expr(bit):
        if bit not in values:
            op, pins = drivers[bit]
            a = expr(pins["A"][0])
            if op == "$_NOT_":
                result = a ^ 1
            elif op == "$_XOR_":
                result = a ^ expr(pins["B"][0])
            elif op == "$_MUX_":
                diff = a ^ expr(pins["B"][0])
                if diff not in (0, 1):
                    raise ValueError("nonlinear mux")
                result = a ^ (diff * expr(pins["S"][0]))
            else:
                raise ValueError(op)
            values[bit] = result
        return values[bit]

    return [expr(b) for b in outputs]


def linear(module):
    """Output mod 2^W as a constant + coefficients of individual primary input bits."""
    xs = module["ports"]["x_vec"]["bits"]
    out = module["ports"]["y_out"]["bits"]
    width = len(out)
    drivers = {}
    for cell in module["cells"].values():
        pins = cell["connections"]
        if len({len(pins[k]) for k in ("A", "B", "Y")}) != 1 or len(pins["Y"]) < width:
            raise ValueError("narrow intermediate")
        drivers[tuple(pins["Y"][:width])] = cell

    def coeff(bits):
        key = tuple(bits[:width])
        if key not in drivers:
            result = [0] * (len(xs) + 1)
            for i, bit in enumerate(key):
                if bit != "0":
                    result[0 if bit == "1" else xs.index(bit) + 1] += 1 << i
            return result
        cell = drivers[key]
        a, b = [coeff(cell["connections"][pin]) for pin in ("A", "B")]
        if cell["type"] == "$add":
            return [u + v for u, v in zip(a, b, strict=True)]
        if cell["type"] == "$mul" and not any(b[1:]):
            return [u * b[0] for u in a]
        raise ValueError("unsupported FIR expression")

    return [v % (1 << width) for v in coeff(out)]


def affine(c, rtl):
    fir = c.public_spec.family == "fir_filter"
    commands = "proc -noopt; opt_clean" if fir else "proc; opt; techmap; opt"
    canonical = linear if fir else signature
    top = c.public_spec.module_name
    with tempfile.TemporaryDirectory() as td:
        Path(td, "pair.v").write_text(c.baseline_rtl.replace(top, "gold") + "\n" + rtl)
        try:
            result = subprocess.run(
                [
                    "yosys",
                    "-q",
                    "-p",
                    f"read_verilog pair.v; {commands}; check -assert; write_json bits.json",
                ],
                cwd=td,
                env=ENV,
                timeout=2,
                capture_output=True,
                check=False,
            )
            if result.returncode:
                return "tool_error"
            modules = json.loads(Path(td, "bits.json").read_text())["modules"]

            def shape(m):
                return {
                    k: (
                        v["direction"],
                        len(v["bits"]),
                        v.get("signed", 0),
                        v.get("offset", 0),
                        v.get("upto", 0),
                    )
                    for k, v in m["ports"].items()
                }

            a, b = modules["gold"], modules[top]
            if shape(a) != shape(b):
                return "port_mismatch"
            return "proved" if canonical(a) == canonical(b) else "counterexample"
        except subprocess.TimeoutExpired:
            return "timeout"
        except (KeyError, ValueError, RecursionError):
            return "unsupported"


def folded_pid(c, rtl):
    """Recognize an exact modular linear sum, then prove the untouched suffix for all addends."""
    s = c.public_spec
    p = s.parameters
    dw = p["data_width"]
    expected = {"err": p["kp"] + p["kd"], "err_prev": -p["kd"], "err_integ": p["ki"]}
    bound = sum(map(abs, expected.values())) * (1 << (dw - 1))
    # The reference generator widens to dw+gain_width+6 before the derivative and products.
    # Both the reference intermediates and the new mathematical sum fit their signed widths.
    if not rtl.startswith(s.port_declaration + "\n"):
        return "unsupported"
    lines = rtl[len(s.port_declaration) + 1 :].splitlines()
    w = int(re.match(r"    wire \[(\d+):0\]", lines[0])[1]) + 1
    if bound >= 1 << (min(w, dw + p["gain_width"] + 6) - 1):
        return "unsupported"
    coeffs = dict.fromkeys(expected, 0)
    constants = 0
    pending = set()
    lhs = f"    wire [{w - 1}:0] "
    # Build a whitelist of exact sign extensions and shifts. ~x = -x-1 mod 2^w.
    lookup = {}
    for name in expected:
        ext = "{{" + f"{w - dw}{{{name}[{dw - 1}]}}}}, {name}}}"
        for k in range(w):
            term = f"({ext} << {k})" if k else ext
            lookup[term] = (name, 1 << k, 0)
            lookup[f"~({term})"] = (name, -(1 << k), -1)
    while lines[0].startswith(lhs + "csd_"):
        dst, source = lines.pop(0)[len(lhs) :].removesuffix(";").split(" = ")
        if dst in pending or not re.fullmatch(r"csd_\w+", dst):
            return "unsupported"
        pending.add(dst)
        if dst == "csd_bias":
            constants += int(re.fullmatch(rf"{w}'d(\d+)", source)[1])
        else:
            name, weight, bias = lookup[source]
            coeffs[name] += weight
            constants += bias
    if constants or coeffs != expected:
        return "unsupported"
    # A 3:2 compressor preserves a+b+c modulo 2^w by the full-adder truth table.
    # Consume each produced term once; no unused or duplicated carries.
    seen = pending.copy()
    while len(pending) > 2:
        total, carry = lines.pop(0), lines.pop(0)
        match = re.fullmatch(
            re.escape(lhs) + r"(pid_ev_s\d+_\d+) = (\w+) \^ (\w+) \^ (\w+);", total
        )
        if not match:
            return "unsupported"
        out, a, b, d = match.groups()
        co = out.replace("ev_s", "ev_c")
        if carry != lhs + f"{co} = ((({a} & {b}) | ({b} & {d}) | ({a} & {d})) << 1);":
            return "unsupported"
        for arg in [a, b, d]:
            pending.remove(arg)
        if seen.intersection([out, co]):
            return "unsupported"
        pending.update([out, co])
        seen.update(pending)
    a, b = sorted(pending)
    head = (
        f"module {s.module_name}(input wire [{w - 1}:0] {a}, input wire [{w - 1}:0] {b}, "
        f"output wire signed [{dw - 1}:0] ctrl_out);\n"
    )
    # Compare all pairs, including unreachable pairs, after modulo addition.
    reference = (
        head
        + f"""wire signed [{w - 1}:0] z = {a}+{b};
wire signed [{w - 1}:0] scaled = z >>> {p["frac_bits"]};
assign ctrl_out = scaled > {p["out_max"]} ? {p["out_max"]} :
                  scaled < {p["out_min"]} ? {p["out_min"]} : scaled;
endmodule"""
    )
    return formal(replace(c, baseline_rtl=reference), head + "\n".join(lines))


def supplement(row, c):
    if row["proof"] != "timeout":
        return
    if c.public_spec.family == "crc_engine" or (
        c.public_spec.family == "fir_filter" and row["strategy"] == "word"
    ):
        checker = affine
    elif c.public_spec.family == "pid_datapath" and row["strategy"] in ("ev0", "ev1"):
        checker = folded_pid
    else:
        return
    rtl = design(c, row["strategy"])
    assert hashlib.sha256(rtl.encode()).hexdigest() == row["rtl_sha256"]
    row["method"] = checker.__name__
    row["secondary"] = measure(row, "secondary", lambda: checker(c, rtl))


if __name__ == "__main__":
    import sys

    tasks = {c.public_spec.challenge_id: c for c in cases()}
    for line in sys.stdin:
        row = json.loads(line)
        supplement(row, tasks[row["case"]])
        print(json.dumps(row))
