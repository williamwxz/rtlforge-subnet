"""Exact GF(2) equivalence for every connected LFSR output and width."""

import hashlib
import json
import subprocess
import time
from pathlib import Path

from experiments.competition.certify import signature

from .generate import OUT, VARIANTS, WIDTHS, check_sources, digest


def harness():
    instances = []
    for i, w in enumerate(WIDTHS):
        instances.append(f"""
lfsr #(.LFSR_WIDTH(32), .LFSR_POLY(32'h4c11db7), .LFSR_CONFIG("GALOIS"),
       .LFSR_FEED_FORWARD(0), .REVERSE(1), .DATA_WIDTH({w}), .STYLE("AUTO"))
    u{w}(.state_in(state), .data_in(data[{w - 1}:0]), .data_out(),
         .state_out(result[{32 * i + 31}:{32 * i}]));
""")
    return (
        "module proof(input [31:0] state, data, output [127:0] result);\n"
        + "".join(instances)
        + "endmodule\n"
    )


def matrix(name):
    path = OUT / f"{name}.json"
    cmd = (
        f"read_slang --top proof {name}.v proof.v; "
        f"flatten; opt; techmap; opt; check -assert; write_json {name}.json"
    )
    start = time.monotonic()
    with (OUT / f"{name}.log").open("w") as log:
        image = Path("scripts/physical/image.txt").read_text().strip()
        subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                "--network",
                "none",
                "--platform",
                "linux/amd64",
                "-v",
                f"{OUT.resolve()}:/src",
                image,
                "bash",
                "-ec",
                'source env.sh; cd /src; yosys -p "$1"',
                "proof",
                cmd,
            ],
            stdout=log,
            stderr=subprocess.STDOUT,
            timeout=180,
            check=True,
        )
    m = json.loads(path.read_text())["modules"]["proof"]
    assert {k: (v["direction"], len(v["bits"])) for k, v in m["ports"].items()} == {
        "state": ("input", 32),
        "data": ("input", 32),
        "result": ("output", 128),
    }
    assert all(c["type"] in {"$_XOR_", "$_NOT_", "$_MUX_"} for c in m["cells"].values())
    return signature(m), round(time.monotonic() - start, 3)


def main():
    check_sources()
    (OUT / "proof.v").write_text(harness())
    rows = {}
    for name in VARIANTS:
        values, elapsed = matrix(name)
        if name == "stock":
            gold = values
        assert values == gold and len(values) == 128
        rows[name] = {
            "sha256": digest(OUT / f"{name}.v"),
            "wall_s": elapsed,
            "matrix_sha256": hashlib.sha256(json.dumps(values).encode()).hexdigest(),
        }
    text = (OUT / "search.v").read_text()
    for i, (old, new) in enumerate(
        [
            ("state_in[31-i]", "state_in[i]"),
            ("data_in[DATA_WIDTH-1-i]", "data_in[i]"),
            ("forward[31-i]", "~forward[31-i]"),
        ]
    ):
        assert old in text
        (OUT / "mutant.v").write_text(text.replace(old, new, 1))
        values, _ = matrix("mutant")
        delta = sum(a != b for a, b in zip(values, gold, strict=True))
        assert delta > 0
        rows[f"control_{i}"] = {"change": f"{old} -> {new}", "different_rows": delta}
    (OUT / "proof.json").write_text(json.dumps(rows, indent=2) + "\n")


if __name__ == "__main__":
    main()
