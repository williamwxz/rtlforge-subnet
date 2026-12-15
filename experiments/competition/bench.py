"""Local, trusted RTL fixtures only. Never opens a wallet or calls a network."""

import argparse
import hashlib
import itertools
import json
import os
import re
import resource
import subprocess
import tempfile
import time
from dataclasses import replace
from pathlib import Path

from rtlforge.challenges import ALL_FAMILIES, generate_challenge
from rtlforge.challenges.crc_engine import _crc_reference
from rtlforge.miner.solvers import OptimizedSolver
from rtlforge.miner.solvers import evolutionary as ev
from rtlforge.verifier.eda import run_yosys_synth
from rtlforge.verifier.pipeline import verify_rtl

ROOT = Path(__file__).resolve().parent
ANCHOR = "block_8662294_netuid_723"
SEED = "rtlforge:heldout:v1"
ENV = {"PATH": os.environ["PATH"], "LC_ALL": "C"}
SEARCH_S = 3
SAT_S = 1
FORMAL_WALL = 4


def cases():
    yield generate_challenge(ANCHOR, 0)
    for epoch in range(100, 104):
        for family in ALL_FAMILIES:
            yield generate_challenge(SEED, epoch, family)


def word(s):
    """Direct arithmetic or affine XOR expansion from the specification."""
    p = s.parameters
    lines = [s.port_declaration]
    if s.family == "pid_datapath":
        a, b, c = p["kp"] + p["kd"], p["ki"], p["kd"]
        w = p["data_width"]
        lines += [
            f"wire signed [31:0] raw = {a}*err + {b}*err_integ - {c}*err_prev;",
            f"wire signed [31:0] y = raw >>> {p['frac_bits']};",
            (
                f"assign ctrl_out = y > {p['out_max']} ? {p['out_max']} : "
                f"y < {p['out_min']} ? {p['out_min']} : y[{w - 1}:0];"
            ),
        ]
    elif s.family == "fir_filter":
        n, w = p["taps"], p["data_width"]
        terms = []
        for i in range((n + 1) // 2):
            j = n - i - 1
            assert p["coeffs"][i] == p["coeffs"][j]
            pair = f"$signed(x_vec[{i * w} +: {w}])"
            if i != j:
                pair += f" + $signed(x_vec[{j * w} +: {w}])"
            terms.append(f"({pair}) * ({p['coeffs'][i]})")
        lines.append("assign y_out = " + " + ".join(terms) + ";")
    elif s.family == "mac_tile":
        w, aw = p["input_width"], p["acc_width"]
        terms = [
            f"$signed(a_vec[{i * w} +: {w}]) * $signed(b_vec[{i * w} +: {w}])"
            for i in range(p["lanes"])
        ]
        lines.append(f"wire signed [{aw - 1}:0] total = bias + " + " + ".join(terms) + ";")
        expr = "total"
        if p["clamp_max"] is not None:
            expr = f"total > {p['clamp_max']} ? {p['clamp_max']} : total"
        if p["apply_relu"]:
            expr = "total < 0 ? 0 : " + expr
        lines.append(f"assign acc_out = {expr};")
    else:
        offset = _crc_reference(0, 0, **p)
        columns = [
            (f"{name}[{i}]", _crc_reference(*args, **p) ^ offset)
            for name, width in [("crc_in", p["crc_width"]), ("data_in", p["data_width"])]
            for i in range(width)
            for args in [(1 << i, 0) if name == "crc_in" else (0, 1 << i)]
        ]
        for k in range(p["crc_width"]):
            bits = [name for name, mask in columns if mask >> k & 1]
            lines.append(
                f"assign crc_out[{k}] = " + " ^ ".join(bits + [f"1'b{offset >> k & 1}"]) + ";"
            )
    return "\n".join(lines + ["endmodule"])


def design(c, name):
    s = c.public_spec
    if name == "stock":
        return c.baseline_rtl
    if name == "ai":
        return (ROOT / "oneshot.v").read_text()
    if name == "word":
        return word(s)
    if name == "opt":
        return OptimizedSolver().solve(s)
    i = int(name[-1])
    if s.family == "crc_engine":
        seed = int(s.challenge_id.split("_")[-1], 16)
        return ev._crc_candidate(
            s, max_cse_depth=(3, 2, 2, 1)[i], mutation_seed=seed + (3, 1, 7)[i] if i < 3 else None
        )
    kind = ("sklansky", "kogge_stone")[i % 2]
    if s.family == "mac_tile":
        return ev._mac_candidate(s, adder_kind=kind, fused_partial_products=i < 2)
    if s.family == "fir_filter":
        return ev._fir_candidate(s, adder_kind=kind, preadd_prefix=i < 2)
    return ev._pid_candidate(s, adder_kind=kind, fold_derivative=i < 2)


def boundary(c):
    """Supplement the generated golden test with full-width corner cross products."""
    s = c.public_spec
    p = s.parameters
    ports = re.findall(
        r"(input|output)\s+wire\s+(?:signed\s+)?\[(\d+):0\]\s+(\w+)", s.port_declaration
    )
    assert len(ports) >= 2 and ports[-1][0] == "output"

    def extrema(width):
        return [0, 1, (1 << width) - 1, (1 << (width - 1)) - 1, 1 << (width - 1)]

    groups = []
    for _, high, name in ports[:-1]:
        width = int(high) + 1
        lane = {
            "x_vec": p.get("data_width"),
            "a_vec": p.get("input_width"),
            "b_vec": p.get("input_width"),
        }.get(name, width)
        vals = [v * ((1 << width) - 1) // ((1 << lane) - 1) for v in extrema(lane)]
        if name == "bias" and p["clamp_max"] is not None:
            vals += [p["clamp_max"] + k for k in (-1, 0, 1)]
        groups.append(vals)
    vectors = list(itertools.product(*groups))
    if s.family == "pid_datapath":
        # Hit both sides of each saturation boundary and the negative shift near zero.
        for y in [p["out_min"], 0, p["out_max"]]:
            x = (y << p["frac_bits"]) // (p["kp"] + p["kd"])
            vectors.extend((x + d, 0, 0) for d in range(-2, 3))
    lines = [c.baseline_rtl.replace(s.module_name, "gold"), c.hidden_testbench]
    out = ports[-1][2]
    args = ", ".join(t[2] for t in ports[:-1])
    lines[1] = lines[1].replace(
        "    initial begin",
        f"    wire [{ports[-1][1]}:0] expected;\n"
        f"    gold ref_dut({args}, expected);\n    initial begin",
    )
    extra = []
    for row in vectors:
        for (_, high, name), val in zip(ports[:-1], row):
            w = int(high) + 1
            extra.append(f"{name} = {w}'h{val % (1 << w):x};")
        extra.append(f"#1; if ((^{out} === 1'bx) || {out} !== expected) errors = errors + 1;")
    marker = "if (errors == 0)"
    assert marker in lines[1]
    total = c.num_test_vectors + len(vectors)
    lines[1] = lines[1].replace(f'vectors=%0d", {c.num_test_vectors}', f'vectors=%0d", {total}')
    return replace(
        c,
        public_inputs=c.public_inputs + tuple(vectors),
        num_test_vectors=total,
        hidden_testbench=lines[0]
        + "\n"
        + lines[1].replace(marker, "\n".join(extra) + "\n" + marker),
    ), len(vectors)


def formal(c, rtl, *, cap=FORMAL_WALL):
    """Check combinational interface and compare all input valuations with a SAT miter."""
    top = c.public_spec.module_name
    with tempfile.TemporaryDirectory() as td:
        Path(td, "pair.v").write_text(c.baseline_rtl.replace(top, "gold") + "\n" + rtl)
        script = (
            "read_verilog pair.v; proc; check -assert; write_json ports.json; "
            "select -assert-none t:*ff* t:*latch* t:*mem*; "
            f"miter -equiv -flatten gold {top} cmp; hierarchy -top cmp; opt; "
            f"check -assert; sat -timeout {SAT_S} -prove trigger 0"
        )
        try:
            r = subprocess.run(
                ["yosys", "-Q", "-T", "-p", script],
                check=False,
                cwd=td,
                env=ENV,
                timeout=cap,
                capture_output=True,
                text=True,
            )
        except subprocess.TimeoutExpired:
            return "wall_timeout"
        path = Path(td, "ports.json")
        if path.exists():
            modules = json.loads(path.read_text())["modules"]

            def interface(key):
                return {
                    name: (
                        v["direction"],
                        len(v["bits"]),
                        v.get("signed", 0),
                        v.get("offset", 0),
                        v.get("upto", 0),
                    )
                    for name, v in modules[key]["ports"].items()
                }

            if interface(top) != interface("gold"):
                return "port_mismatch"
        if r.returncode:
            return "tool_error"
        if "SAT proof finished - no model found: SUCCESS!" in r.stdout:
            return "proved"
        if "SAT proof finished - model found: FAIL!" in r.stdout:
            return "counterexample"
        return "timeout" if "TIMEOUT" in r.stdout else "unknown"


def cpu():
    me, children = [
        resource.getrusage(who) for who in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN)
    ]
    return sum(x.ru_utime + x.ru_stime for x in (me, children))


def measure(row, key, fn):
    start, used = time.perf_counter(), cpu()
    value = fn()
    row[key + "_cpu"] = round(cpu() - used, 6)
    row[key + "_wall"] = round(time.perf_counter() - start, 6)
    return value


def evaluate(c, name):
    s = c.public_spec
    row = {"case": s.challenge_id, "strategy": name}
    rtl = measure(row, "generate", lambda: design(c, name))
    row["rtl_sha256"] = hashlib.sha256(rtl.encode()).hexdigest()
    synth = measure(
        row, "search", lambda: run_yosys_synth(rtl, s.module_name, synth_timeout_s=SEARCH_S)
    )
    row["estimate"] = synth.ppa_cost
    if not synth.ok or row["search_wall"] + row["generate_wall"] > SEARCH_S:
        row["proof"] = (
            "search_timeout" if synth.ok or "timed out" in str(synth.error) else "search_error"
        )
        return row
    v = measure(
        row,
        "verify",
        lambda: verify_rtl(c, rtl, compile_timeout_s=3, sim_timeout_s=3, synth_timeout_s=3),
    )
    row.update(
        gates=v.gate_count, depth=v.logic_depth, cost=v.ppa_cost, fingerprint=v.structural_hash
    )
    if not v.passed:
        row["proof"] = v.stage_failed
        row["error"] = (v.error_message or "")[:100]
    else:
        assert v.ppa_cost == synth.ppa_cost
        row["proof"] = measure(row, "formal", lambda: formal(c, rtl))
    return row


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    frozen = json.loads((ROOT / "cases.json").read_text())
    with args.output.open("x") as f:
        for c, expected in zip(cases(), frozen, strict=True):
            assert c.public_spec.model_dump() == expected
            augmented, n = boundary(c)
            names = ["stock", "ev0", "ev1", "ev2", "ev3", "opt", "word"]
            if c.public_spec.epoch == 0:
                names.append("ai")
            for name in names:
                row = evaluate(augmented, name)
                row.update(extra=n, original=c.num_test_vectors)
                print(json.dumps(row), file=f, flush=True)
                print(row["case"], name, row.get("cost"), row["proof"], flush=True)


if __name__ == "__main__":
    main()
