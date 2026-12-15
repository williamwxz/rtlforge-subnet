"""Rebuild the published testnet PID example offline."""

import hashlib
import json
import sys
from dataclasses import asdict
from pathlib import Path

from rtlforge.challenges.generator import generate_challenge
from rtlforge.miner.solvers import BaselineSolver, EvolutionarySolver
from rtlforge.verifier.eda import run_iverilog_sim, run_yosys_synth


def generate(out):
    ch = generate_challenge("block_8662294_netuid_723", 0)
    spec = ch.public_spec
    assert spec.challenge_id == "pid_datapath_e0_043b024300"
    solver = EvolutionarySolver(time_budget_s=35)
    designs = {"baseline": BaselineSolver().solve(spec), "evolutionary": solver.solve(spec)}
    assert designs["baseline"] == ch.baseline_rtl
    assert len(solver.last_search_trace) == 3
    data = {
        "seed": spec.seed,
        "challenge_id": spec.challenge_id,
        "parameters": spec.parameters,
        "search": [asdict(e) for e in solver.last_search_trace],
        "vectors": ch.num_test_vectors,
    }
    for name, rtl in designs.items():
        sim = run_iverilog_sim(rtl, ch.hidden_testbench)
        assert sim.passed, sim
        synth = run_yosys_synth(rtl, top_module=spec.module_name)
        assert synth.ok
        data[name] = {
            "sha256": hashlib.sha256(rtl.encode()).hexdigest(),
            "gates": synth.gate_count,
            "depth": synth.logic_depth,
            "proxy": synth.ppa_cost,
        }
        (out / f"{name}.v").write_text(rtl)
    (out / "inputs.json").write_text(json.dumps(data, indent=2) + "\n")


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
