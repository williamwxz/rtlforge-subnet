"""Local trusted fixtures. Never pass validator state to a solver."""

import json
import math
import resource
import sys
from functools import lru_cache
from time import perf_counter as now

from rtlforge.miner.solvers import OptimizedSolver, int_to_csd
from rtlforge.miner.solvers import evolutionary as ev
from rtlforge.protocol import PublicChallengeSpec

SEED = "warm-v1"
TRAIN = (0, 1)
TEST = (10, 11)
TARGET = 0.80
FLOOR = 0.01
BUDGET = 12.0


def cpu():
    return sum(
        sum(resource.getrusage(k)[:2]) for k in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN)
    )


@lru_cache(maxsize=128)
def shifts(coefficient):
    """Only cache signed digits, never RTL, vectors, scores or proofs."""
    return tuple(int_to_csd(coefficient))


def direct(s):
    # Generalize the Fable PID identity to the public widths and gains.
    p = s.parameters
    w = p["data_width"]
    gains = {"err": p["kp"] + p["kd"], "err_integ": p["ki"], "err_prev": -p["kd"]}
    hi = w + sum(map(abs, gains.values())).bit_length()
    lines = [s.port_declaration]
    terms = []
    for name, gain in gains.items():
        lines.append(f"wire signed [{hi}:0] X_{name}={name};")
        for shift, sign in shifts(gain):
            terms.append(f"{'+' if sign > 0 else '-'}(X_{name}<<<{shift})")
    lines += [
        f"wire signed [{hi}:0] raw = 0 {' '.join(terms)};",
        f"wire signed [{hi}:0] y = raw >>> {p['frac_bits']};",
        (
            f"assign ctrl_out = y > {p['out_max']} ? {p['out_max']} : "
            f"y < {p['out_min']} ? {p['out_min']} : y[{w - 1}:0];"
        ),
        "endmodule",
    ]
    return "\n".join(lines)


def names(family):
    return ["opt", "e0", "e1", "e2"] + {"pid_datapath": ["direct"], "crc_engine": ["e3"]}.get(
        family, []
    )


def template(s, name):
    if name == "opt":
        return OptimizedSolver().solve(s)
    if name == "direct":
        return direct(s)
    index = int(name[1])
    kind = "kogge_stone" if index == 1 else "sklansky"
    if s.family == "pid_datapath":
        return ev._pid_candidate(s, adder_kind=kind, fold_derivative=index < 2)
    if s.family == "fir_filter":
        return ev._fir_candidate(s, adder_kind=kind, preadd_prefix=index < 2)
    if s.family == "mac_tile":
        return ev._mac_candidate(s, adder_kind=kind, fused_partial_products=index < 2)
    seed = int(s.challenge_id.split("_")[-1], 16)
    return ev._crc_candidate(
        s,
        max_cse_depth=(3, 2, 2, 1)[index],
        mutation_seed=seed + (3, 1, 7)[index] if index < 3 else None,
    )


def solve(s, name):
    start = now()
    trace = []
    if name == "sweep":
        # Match EvolutionarySolver.solve including soft deadline, retain failed estimates.
        options = ev.EvolutionarySolver()._generate_candidates(s)
        deadline = now() + 4
        rtl = options[0][1]
        best = math.inf
        for label, code in options:
            if trace and now() >= deadline:
                break
            result = ev.run_yosys_synth(code, s.module_name, synth_timeout_s=10)
            cost = result.ppa_cost if result.ok else None
            trace.append([label, cost, result.elapsed_ms])
            if cost and cost < best:
                best, rtl = cost, code
    else:
        rtl = template(s, name)
    return {"rtl": rtl, "trace": trace, "solve_s": now() - start}


def valid(v):
    return (
        v.passed
        and not v.stage_failed
        and bool(v.structural_hash)
        and 0 < (v.ppa_cost or 0) < math.inf
        and (v.gate_count or 0) > 0
        and (v.logic_depth or 0) > 0
    )


def credits(ref, entries):
    """Pay each unique graph once for new progress beyond a fixed deadband."""
    if not valid(ref):
        return {}
    seen = {ref.structural_hash}
    best = ref.ppa_cost
    paid = {}
    for label, v in entries:
        if not valid(v) or v.structural_hash in seen:
            continue
        seen.add(v.structural_hash)
        delta = (best - v.ppa_cost) / ref.ppa_cost
        if delta > FLOOR:
            paid[label] = paid.get(label, 0) + delta - FLOOR
            best = v.ppa_cost
    return paid


if __name__ == "__main__":
    print(cpu(), flush=True)
    for line in sys.stdin:
        spec, name = json.loads(line)
        reply = solve(PublicChallengeSpec.model_validate(spec), name)
        reply["worker_cpu"] = cpu()
        print(json.dumps(reply), flush=True)
