"""Controlled, offline scorer replay. The counterfactual rule is not deployed."""

import json
import re

from rtlforge.miner.solvers import obfuscate_verilog_identifiers
from rtlforge.protocol import MinerSubmissionRecord
from rtlforge.verifier.pipeline import verify_rtl

from .bench import boundary, cases, design, formal, measure
from .certify import affine


def replay(entries, reference):
    # Entries in receipt order. UID 0 is the honest reference competitor for this experiment.
    # Frozen 2954ca9 arithmetic for the historical report only. Never imported by the validator.
    seen = set()
    records = []
    for index, (uid, v) in enumerate(entries):
        raw = 0.0
        if v.passed and v.ppa_cost and v.structural_hash and v.structural_hash not in seen:
            seen.add(v.structural_hash)
            raw = round(min(25, max(0.05, (reference / v.ppa_cost) ** 2.5)), 6)
        records.append(
            MinerSubmissionRecord(
                uid=uid,
                hotkey=f"fixture{uid}",
                solver_name="control",
                submitted_at_ns=index,
                verification=v,
                raw_score=raw,
            )
        )
    records.sort(key=lambda r: r.uid)
    total = sum(r.raw_score for r in records)
    for r in records:
        r.normalized_weight = round(r.raw_score / total, 6) if total else 0
    weights = {r.uid: r.normalized_weight for r in records}
    return weights, records


def best_only(entries, reference):
    """Ablation: pay only the lowest cost eligible design, hash tie-break."""
    _, records = replay(entries, reference)
    eligible = [r for r in records if r.raw_score > 0]
    winner = min(
        eligible,
        key=lambda r: (r.verification.ppa_cost, r.verification.structural_hash),
        default=None,
    )
    return {r.uid: int(r is winner) for r in records}


def experiment():
    task = next(c for c in cases() if c.public_spec.family == "crc_engine")
    augmented, _ = boundary(task)
    s = task.public_spec
    base = task.baseline_rtl
    wrong = base.replace(
        "crc_out = c ^", "crc_out = (crc_in == 16'h1234 && data_in == 16'h5678) ^ c ^"
    )
    controls = {
        "stock": base,
        "honest": design(task, "opt"),
        "copy": obfuscate_verilog_identifiers(design(task, "opt")),
        "zero": s.port_declaration + "\nassign crc_out=0;\nendmodule",
        "rare_error": wrong,
        **{f"ev{i}": design(task, f"ev{i}") for i in range(4)},
    }
    # Rename a real internal signal even if the normal obfuscator found none.

    target = re.search(r"wire (\w+) =", controls["copy"])[1]
    controls["copy"] = re.sub(rf"\b{target}\b", "renamed", controls["copy"])
    evidence = {}
    verified = {}
    for name, rtl in controls.items():
        v = verify_rtl(augmented, rtl)
        verdict = formal(task, rtl) if name in ("zero", "rare_error") else affine(task, rtl)
        evidence[name] = {
            "passed": v.passed,
            "stage": v.stage_failed,
            "cost": v.ppa_cost,
            "fingerprint": v.structural_hash,
            "formal": verdict,
        }
        verified[name] = v
    ref = verified["stock"].ppa_cost
    scenarios = {
        "one": ["honest", "ev0"],
        "same_design_x4": ["honest", "ev0", "ev0", "ev0", "ev0"],
        "late_copy": ["honest", "copy"],
        "first_copy": ["copy", "honest"],
        "invalid": ["honest", "zero"],
        "rare_error": ["honest", "rare_error"],
        "equal_cost_pair": ["honest", "ev0", "ev1"],
        "coalition": ["honest", "ev0", "ev1", "ev2", "ev3"],
        "only_invalid": ["zero"],
        "only_rare": ["rare_error"],
    }
    results = {}
    ema = {}
    for name, slate in scenarios.items():
        uids = list(range(len(slate)))
        if name == "first_copy":
            uids.reverse()
        if name.startswith("only_"):
            uids = [1]
        entries = [(uid, verified[key]) for uid, key in zip(uids, slate, strict=True)]
        actual, records = replay(entries, ref)
        patched = best_only(entries, ref)
        results[name] = {"order": slate, "uids": uids, "current": actual, "best_only": patched}
        exact_entries = [
            (uid, v)
            for (uid, v), key in zip(entries, slate, strict=True)
            if evidence[key]["formal"] == "proved"
        ]
        gated = best_only(exact_entries, ref)
        results[name]["proved_best"] = {uid: gated.get(uid, 0) for uid in uids}
        if name in ("one", "invalid"):
            for r in records:
                ema[r.uid] = 0.65 * ema.get(r.uid, 0) + 0.35 * r.normalized_weight
            results[name]["two_round_ema"] = {k: v / sum(ema.values()) for k, v in ema.items()}
    return {"case": s.challenge_id, "fixtures": evidence, "scenarios": results}


if __name__ == "__main__":
    run = {}
    run["data"] = measure(run, "experiment", experiment)
    print(json.dumps(run, indent=2))
