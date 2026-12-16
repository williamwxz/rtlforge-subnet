"""Build exact upstream consumers with three CRC implementations."""

import hashlib
import json
import time
from dataclasses import asdict
from pathlib import Path

from rtlforge.miner.solvers import EvolutionarySolver, OptimizedSolver
from rtlforge.protocol import PublicChallengeSpec

HERE = Path(__file__).resolve().parent
OUT = Path("build/ethernet")
CASES = {"generator": "axis_eth_fcs", "checker": "axis_eth_fcs_check"}
VARIANTS = ("stock", "tuned", "search")
WIDTHS = (8, 16, 24, 32)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_sources():
    for line in (HERE / "SHA256SUMS").read_text().splitlines():
        sha, name = line.split()
        assert digest(HERE / name) == sha


def adapter(cores):
    # Only the exact state_out-only instances in the two frozen tops are supported.
    blocks = []
    for width in WIDTHS:
        blocks.append(f"""
    if (DATA_WIDTH=={width}) begin : w{width}
        wire [31:0] forward;
        crc{width} core(.crc_in(reverse_state), .data_in(reverse_data), .crc_out(forward));
        for (i=0; i<32; i=i+1) assign state_out[i]=forward[31-i];
    end""")
    return (
        "\n".join(cores)
        + """
module lfsr #(parameter LFSR_WIDTH=32, LFSR_POLY=32'h04c11db7, LFSR_CONFIG="GALOIS",
    LFSR_FEED_FORWARD=0, REVERSE=1, DATA_WIDTH=8, STYLE="AUTO")
    (input [DATA_WIDTH-1:0] data_in, input [31:0] state_in,
     output [DATA_WIDTH-1:0] data_out, output [31:0] state_out);
    // These clients leave data_out open.
    assign data_out=0;
    wire [31:0] reverse_state;
    wire [DATA_WIDTH-1:0] reverse_data;
    genvar i;
    generate
    for (i=0;i<32;i=i+1) assign reverse_state[i]=state_in[31-i];
    for (i=0;i<DATA_WIDTH;i=i+1) assign reverse_data[i]=data_in[DATA_WIDTH-1-i];
"""
        + "\n".join(blocks)
        + "\n    endgenerate\nendmodule\n"
    )


def generate():
    check_sources()
    OUT.mkdir(parents=True, exist_ok=True)
    cores = {"tuned": [], "search": []}
    trace = {}
    for width in WIDTHS:
        spec = PublicChallengeSpec(
            challenge_id=f"ethernet_{width}_0",
            epoch=0,
            seed="0",
            family="crc_engine",
            module_name=f"crc{width}",
            port_declaration="",
            specification="MSB-first Ethernet CRC state update before bit reversal",
            parameters={
                "crc_width": 32,
                "data_width": width,
                "poly": 0x04C11DB7,
                "init_xor": 0,
                "final_xor": 0,
            },
        )
        started = time.monotonic()
        cores["tuned"].append(OptimizedSolver().solve(spec))
        split = time.monotonic()
        solver = EvolutionarySolver(time_budget_s=60)
        cores["search"].append(solver.solve(spec))
        scores = solver.last_search_trace
        assert len(scores) == 4
        trace[width] = {
            "tuned_s": round(split - started, 4),
            "search_s": round(time.monotonic() - split, 4),
            "selected": min(scores, key=lambda s: s.ppa_cost).strategy,
            "scores": [asdict(s) for s in scores],
        }
    for variant in VARIANTS:
        impl = (
            (HERE / "upstream/lfsr.v").read_text()
            if variant == "stock"
            else adapter(cores[variant])
        )
        (OUT / f"{variant}.v").write_text(impl)
        for case, top in CASES.items():
            src = (HERE / "upstream" / f"{top}.v").read_text()
            assert src.count(".data_out()") == 1
            (OUT / f"{case}_{variant}.v").write_text(src + "\n" + impl)
    (OUT / "trace.json").write_text(json.dumps(trace, indent=2) + "\n")


if __name__ == "__main__":
    generate()
