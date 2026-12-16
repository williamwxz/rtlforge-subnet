"""Record only public design evidence from signed loopback rounds."""

import json
import sys
from pathlib import Path

from rtlforge.auth import make_dev_keypair
from rtlforge.challenges import generate_challenge
from rtlforge.miner.solvers import (
    AdversarialSolver,
    BaselineSolver,
    EvolutionarySolver,
    OptimizedSolver,
)
from rtlforge.sealed import Round
from rtlforge.validator.validator import RTLForgeValidator, _BackgroundMinerServer

SEEDS = {
    "fir_filter": "block_8664243_netuid_723",
    "pid_datapath": "block_8662294_netuid_723",
    "mac_tile": "rtlforge-judge-demo-1",
    "crc_engine": "rtlforge-judge-demo-1",
}


class Recorder(RTLForgeValidator):
    def _phase(self, client, requests, deadline):
        accepted = super()._phase(client, requests, deadline)
        if isinstance(requests[0][1], Round):
            self.committed = {t.uid: v[0].digest for t, v in accepted.items()}
        else:
            self.opened = sorted(t.uid for t in accepted)
        return accepted


def record(family, seed):
    v = Recorder(signer=make_dev_keypair(), http_timeout_s=25)
    opt = OptimizedSolver()
    mode = "hardcoded_zero" if family == "mac_tile" else "plagiarism"
    solvers = [
        EvolutionarySolver(time_budget_s=3.0),
        opt,
        BaselineSolver(),
        AdversarialSolver(mode=mode, copy_source=opt),
    ]
    servers = [
        _BackgroundMinerServer(uid=i, solver=s, allowed_validator_hotkeys={v.hotkey_ss58})
        for i, s in enumerate(solvers)
    ]
    try:
        targets = [s.start() for s in servers]
        result = v.run_epoch(epoch=0, seed=seed, targets=targets, family=family)
    finally:
        for server in servers:
            server.stop()
    rows = sorted(result.submissions, key=lambda x: x.uid)
    if not sorted(v.committed) == v.opened == [s.uid for s in rows if s.rtl_code] == list(range(4)):
        raise ValueError("Incomplete round")
    print(
        family,
        result.sampled_vectors,
        [
            (s.uid, s.verification.stage_failed, s.verification.ppa_cost, s.normalized_weight)
            for s in rows
        ],
    )
    return {
        "spec": generate_challenge(seed, 0, family).public_spec.model_dump(),
        "policy": result.validation_policy,
        "samples": result.sampled_vectors,
        "reference": result.baseline_ppa_cost,
        "control": mode,
        "rows": [
            {
                "uid": s.uid,
                "commit": v.committed[s.uid],
                "rtl": s.rtl_code,
                "check": s.verification.model_dump(
                    include={
                        "passed",
                        "stage_failed",
                        "gate_count",
                        "logic_depth",
                        "ppa_cost",
                        "structural_hash",
                    }
                ),
                "raw": s.raw_score,
                "weight": s.normalized_weight,
            }
            for s in rows
        ],
    }


if __name__ == "__main__":
    with Path(sys.argv[1]).open("x") as f:
        json.dump([record(*pair) for pair in SEEDS.items()], f, indent=2)
        f.write("\n")
