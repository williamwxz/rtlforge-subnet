"""Check the fixed direct alternative against the archived PID arithmetic."""

import hashlib
import json
import subprocess
import tempfile
import time
from pathlib import Path

from rtlforge.challenges.generator import generate_challenge
from rtlforge.verifier.pipeline import verify_rtl
from scripts.physical.prove import EXPECTED, INPUTS, TOP, constant, require

ROOT = Path("build/shift_add")
DIRECT = Path("scripts/shift_add/direct.v")
ARCHIVE = Path("docs/physical/results.json")


def coefficients(module):
    """The unsized leading zero makes 32-bit arithmetic. Only low 26 bits survive."""
    ports = module["ports"]
    require(set(ports) == {*INPUTS, "ctrl_out"}, "ports")
    for name, port in ports.items():
        require(
            port["direction"] == ("output" if name == "ctrl_out" else "input")
            and len(port["bits"]) == 16
            and port.get("signed") == 1
            and not port.get("upto")
            and not port.get("offset"),
            "port shape",
        )
    extended = {}
    for name in INPUTS:
        bits = ports[name]["bits"]
        extended[tuple(bits + [bits[-1]] * 10)] = name
    # Track only bits 25:0. Carries out of that range cannot affect them.
    drivers = {tuple(cell["connections"]["Y"][:26]): cell for cell in module["cells"].values()}
    coeff = dict.fromkeys(INPUTS, 0)

    def visit(word, sign):
        if word == ["0"] * 32:
            return
        cell = drivers[tuple(word[:26])]
        pins = cell["connections"]
        require(len(pins["Y"]) == 32 and len(pins["B"]) == 32, "width")
        op = cell["type"]
        if op == "$sshl":
            require(
                int(cell["parameters"]["A_SIGNED"], 2) == 1 and tuple(pins["A"]) in extended,
                "extension",
            )
            shift = constant(pins["B"])
            require(shift < 26, "shift amount")
            coeff[extended[tuple(pins["A"])]] += sign << shift
        else:
            require(op in ("$add", "$sub") and len(pins["A"]) == 32, "arithmetic")
            visit(pins["A"], sign)
            visit(pins["B"], sign if op == "$add" else -sign)

    raw = module["netnames"]["raw"]
    require(len(raw["bits"]) == 26 and raw.get("signed") == 1, "raw width")
    visit(raw["bits"], 1)
    require((*coeff.values(), 0) == EXPECTED, "coefficients")
    require(sum(map(abs, coeff.values())) * 32768 < (1 << 25), "overflow")
    return coeff


def prove(rtl):
    with tempfile.TemporaryDirectory() as tmp:

        def yosys(commands):
            return subprocess.run(
                ["yosys", "-p", commands],
                cwd=tmp,
                text=True,
                capture_output=True,
                check=True,
                timeout=15,
            ).stdout

        Path(tmp, "dut.v").write_text(rtl)
        yosys("read_verilog dut.v; proc -noopt; check -assert; write_json dut.json")
        coeff = coefficients(json.loads(Path(tmp, "dut.json").read_text())["modules"][TOP])
        Path(tmp, "ref.v").write_text("""
module ref_pid(input signed [15:0] err, err_prev, err_integ,
               input signed [25:0] raw, output signed [15:0] ctrl_out);
  wire signed [31:0] extended = raw;
  wire signed [31:0] scaled = extended >>> 6;
  assign ctrl_out = scaled > 27487 ? 27487 : scaled < -23354 ? -23354 : scaled;
endmodule
""")
        log = yosys(
            "read_json dut.json; expose -input w:raw; opt_clean; check -assert; "
            f"read_verilog ref.v; miter -equiv -flatten ref_pid {TOP} comparison; "
            "prep -top comparison; sat -set-def-inputs -prove trigger 0 -timeout 10"
        )
        if "SAT proof finished - model found: FAIL!" in log:
            raise ValueError("suffix counterexample")
        require("SAT proof finished - no model found: SUCCESS!" in log, "inconclusive")
        return coeff


def check():
    archived = json.loads(ARCHIVE.read_text())
    ch = generate_challenge(archived["seed"], 0)
    require(ch.public_spec.challenge_id == archived["challenge_id"], "challenge")
    rtl = DIRECT.read_text()
    result = verify_rtl(ch, rtl)
    require(result.passed, result.error_message)
    start = time.monotonic()
    coeff = prove(rtl)
    elapsed = time.monotonic() - start
    controls = {}
    for old, new, reason in [
        ("X_err<<<3", "X_err<<<2", "coefficients"),
        ("X_err=err", "X_err=err_prev", "coefficients"),
        ("signed [25:0] X_err=", "[25:0] X_err=", "extension"),
        ("[25:0] raw", "[24:0] raw", "raw width"),
        (">>> 6", ">> 6", "suffix counterexample"),
        ("? 27487", "? 27486", "suffix counterexample"),
        ("y[15:0]", "y[15:0] ^ 16'h0001", "suffix counterexample"),
    ]:
        try:
            prove(rtl.replace(old, new, 1))
        except ValueError as exc:
            require(str(exc) == reason, "unexpected rejection")
            controls[f"{old} -> {new}"] = reason
        else:
            raise ValueError(f"accepted {new}")
    return {
        "sha256": hashlib.sha256(rtl.encode()).hexdigest(),
        "gates": result.gate_count,
        "depth": result.logic_depth,
        "proxy": result.ppa_cost,
        "vectors": ch.num_test_vectors,
        "coefficients": coeff,
        "suffix": "proved",
        "controls": controls,
        "proof_seconds": round(elapsed, 4),
        "with_controls_seconds": round(time.monotonic() - start, 4),
    }


if __name__ == "__main__":
    ROOT.mkdir(exist_ok=True, parents=True)
    (ROOT / "check.json").write_text(json.dumps(check(), indent=2) + "\n")
