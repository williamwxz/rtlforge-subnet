"""Bind the proof, stream traces and fresh post-route readbacks to their sources."""

import hashlib
import json
import re
import subprocess
from pathlib import Path

from .generate import CASES, HERE, OUT, VARIANTS, check_sources, digest

FLOW = Path("scripts/physical")


def metrics(folder, name, seed):
    work = folder / "build/physical" / f"{name}-1.5"
    log = (work / "flow.log").read_text()
    assert "Executing SLANG frontend" in log
    for flag in ("-random_seed", "set_global_routing_random -seed", "-or_seed"):
        assert f"{flag} {seed}" in log
    logs = work / "logs/nangate45/top/base"
    results = work / "results/nangate45/top/base"
    assert "RCX-0045" in (logs / "6_report.log").read_text()
    finish = json.loads((logs / "6_report.json").read_text())
    route = json.loads((logs / "5_2_route.json").read_text())
    audit = (work / "audit.rpt").read_text()
    assert "check_setup_ok 1" in audit
    assert "Found 0 partially unannotated drivers" in audit
    layout = (results / "6_final.def").read_text()
    singles = {
        (b if a == "PIN" else a + "/" + b)
        for a, b in re.findall(r" - \S+ \( (\S+) (\S+) \) \+ USE SIGNAL ;", layout)
    }
    missing = re.search(r"Found (\d+) unannotated drivers\.\n(.*?)Found", audit, re.DOTALL)
    assert len(missing[2].split()) == int(missing[1])
    for driver in set(missing[2].split()) - singles:
        assert (
            re.fullmatch(r"clkload\d+/ZN?", driver)
            and "( " + driver.replace("/", " ") + " )" not in layout
        )
    pins = layout.split("\nPINS ")[1].split("END PINS")[0]
    assert "FIXED" in pins
    sdc = results / "6_final.sdc"
    assert "-period 1.5000" in sdc.read_text()
    setup, hold = map(float, re.findall(r"([-\d.]+) +slack \(", audit))
    for key, slack in (("setup", setup), ("hold", hold)):
        assert abs(slack - finish[f"finish__timing__{key}__ws"]) < 0.00001
    power = float(re.search(r"^Total +(.+)$", audit, re.MULTILINE)[1].split()[3]) * 1000
    assert abs(power - finish["finish__power__total"] * 1000) < 0.00001
    row = {
        "seed": seed,
        "design": name,
        "rtl": digest(work / "design.v"),
        "sdc": digest(sdc),
        "pins": hashlib.sha256(pins.encode()).hexdigest(),
        "spef": digest(results / "6_final.spef"),
        "registers": finish["finish__design__instance__count__class:sequential_cell"],
        "area_um2": finish["finish__design__instance__area__stdcell"],
        "setup_ns": setup,
        "hold_ns": hold,
        "critical_period_ns": round(1.5 - setup, 6),
        "setup_violations": finish["finish__timing__drv__setup_violation_count"],
        "hold_violations": finish["finish__timing__drv__hold_violation_count"],
        "slew": finish["finish__timing__drv__max_slew"],
        "cap": finish["finish__timing__drv__max_cap"],
        "drc": route["detailedroute__route__drc_errors"],
        "antenna_nets": route["detailedroute__antenna__violating__nets"],
        "unconstrained_endpoints": 0,
        "unannotated_drivers": int(re.search(r"Found (\d+) unannotated drivers", audit)[1]),
        "estimated_mW": round(power, 7),
        "route_wall_s": int((work / "seconds").read_text()),
    }
    excerpt = [
        line.strip()
        for line in audit.splitlines()
        if line.startswith(
            ("OpenROAD ", "Found ", "check_setup", "Startpoint:", "Endpoint:", "Total ")
        )
        or "slack (" in line
    ]
    for filename, keys in [
        (
            "6_report.json",
            (
                '"finish__design__instance__area__stdcell"',
                '"finish__timing__drv__setup_violation_count"',
                '"finish__timing__drv__hold_violation_count"',
            ),
        ),
        (
            "5_2_route.json",
            ('"detailedroute__route__drc_errors"', '"detailedroute__antenna__violating__nets"'),
        ),
    ]:
        excerpt.extend(
            line.strip()
            for line in (logs / filename).read_text().splitlines()
            if line.strip().startswith(keys)
        )
    return row, excerpt


def main():
    check_sources()
    data = {key: json.loads((OUT / f"{key}.json").read_text()) for key in ("sim", "proof", "trace")}
    data["image"] = (FLOW / "image.txt").read_text().strip()
    data["host_yosys"] = subprocess.check_output(["yosys", "-V"], text=True).strip()
    data["source_commit"] = "77320a9471d19c7dd383914bc049e02d9f4f1ffb"
    data["period_ns"] = 1.5
    data["platform"] = "nangate45"
    data["frontend"] = "slang"
    data["inputs_sha256"] = {
        str(file): digest(file)
        for file in (
            FLOW / "config.mk",
            FLOW / "clock.sdc",
            FLOW / "audit.tcl",
            Path("experiments/ethernet/pins.tcl"),
            Path("experiments/ethernet/generator.v"),
            Path("experiments/ethernet/checker.v"),
        )
    }
    data["runs"] = {}
    reports = []
    for case, top in CASES.items():
        rows = []
        for seed in (42, 43):
            folder = OUT / f"{case}-{seed}"
            cfg = folder / "scripts/physical"
            assert digest(cfg / "top.v") == digest(HERE / f"{case}.v")
            assert digest(cfg / "pins.tcl") == digest(HERE / "pins.tcl")
            expected_config = (
                (FLOW / "config.mk").read_text().replace("_SEED = 42", f"_SEED = {seed}")
            )
            assert (
                cfg / "config.mk"
            ).read_text() == expected_config + "export SYNTH_HDL_FRONTEND = slang\n"
            for file in ("clock.sdc", "audit.tcl", "image.txt", "route.sh", "audit.sh"):
                assert digest(cfg / file) == digest(FLOW / file)
            for name in VARIANTS:
                row, excerpt = metrics(folder, name, seed)
                stem = f"{case}_{name}"
                impl = OUT / f"{name}.v"
                assert data["proof"][name]["sha256"] == digest(impl)
                combined = OUT / f"{stem}.v"
                assert (
                    combined.read_bytes()
                    == (HERE / "upstream" / f"{top}.v").read_bytes() + b"\n" + impl.read_bytes()
                )
                assert row["rtl"] == digest(combined) == data["sim"][stem]["rtl"]
                rows.append(row)
                reports.extend([f"{case} {seed} {name}", *excerpt, ""])
        for key in ("pins", "sdc", "registers"):
            assert len({r[key] for r in rows}) == 1
        data["runs"][case] = rows
    (OUT / "results.json").write_text(json.dumps(data, indent=2) + "\n")
    (OUT / "readback.rpt").write_text("\n".join(reports))


if __name__ == "__main__":
    main()
