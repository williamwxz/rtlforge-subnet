"""Cross-check extracted STA against ORFS and retain compact evidence."""

import hashlib
import json
import re
from pathlib import Path

ROOT = Path("build/physical")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def collect(work, inputs, output):
    design, period = work.name.split("-")
    assert digest(work / "design.v") == inputs[design]["sha256"]
    logs = work / "logs/nangate45/top/base"
    results = work / "results/nangate45/top/base"
    finish = json.loads((logs / "6_report.json").read_text())
    route = json.loads((logs / "5_2_route.json").read_text())
    audit = (work / "audit.rpt").read_text()
    assert "check_setup_ok 1" in audit
    assert "Found 0 partially unannotated drivers." in audit
    assert "RCX-0045" in (logs / "6_report.log").read_text()
    assert finish["finish__design__instance__count__class:sequential_cell"] == 64
    layout = (results / "6_final.def").read_text()
    pins = layout.split("\nPINS 67 ;")[1].split("END PINS")[0]
    sdc = results / "6_final.sdc"
    assert f"-period {float(period):.4f}" in sdc.read_text()
    # OpenRCX omits dangling outputs. Check each against the final DEF.
    missing = re.search(r"Found (\d+) unannotated drivers\.\n(.*?)Found", audit, re.DOTALL)
    drivers = missing[2].split()
    assert int(missing[1]) == len(drivers)
    for driver in drivers:
        pin = "( " + driver.replace("/", " ") + " )"
        if pin in layout:
            assert re.search(r" - \S+ " + re.escape(pin) + r" \+ USE SIGNAL ;", layout)
        else:
            assert re.fullmatch(r"clkload\d+/ZN?", driver)
    setup, hold = map(float, re.findall(r"([-\d.]+) +slack \(", audit))
    for kind, value in [("setup", setup), ("hold", hold)]:
        assert abs(finish[f"finish__timing__{kind}__ws"] - value) < 0.00001
    power = float(re.search(r"^Total +(.+)$", audit, re.MULTILINE)[1].split()[3]) * 1000
    assert abs(power - finish["finish__power__total"] * 1000) < 0.00001
    drc = route["detailedroute__route__drc_errors"]
    valid = min(setup, hold) >= 0 and drc == 0
    evidence = [
        line.strip()
        for name in ("5_2_route", "6_report")
        for line in (logs / f"{name}.json").read_text().splitlines()
        if any(
            key in line
            for key in (
                "drc_errors",
                "area__stdcell",
                "timing__setup",
                "timing__hold",
                "power__total",
                "violation_count",
            )
        )
    ]
    (output / f"{work.name}.rpt").write_text(
        "\n".join(evidence)
        + "\n\n"
        + "\n".join(line.rstrip() for line in audit.splitlines())
        + "\n"
    )
    return {
        "design": design,
        "period_ns": float(period),
        "runtime_s": int((work / "seconds").read_text()),
        "area_um2": finish["finish__design__instance__area__stdcell"],
        "setup_ns": setup,
        "hold_ns": hold,
        "setup_tns_ns": finish["finish__timing__setup__tns"],
        "critical_period_ns": round(float(period) - setup, 6),
        "data_arrival_ns": float(re.search(r"([\d.]+) +data arrival time", audit)[1]),
        "unconstrained_endpoints": 0,
        "drc": drc,
        "unannotated_unused_outputs": len(drivers),
        "total_mW": round(power, 7),
        "estimated_pJ_per_result": round(power * float(period), 6) if valid else None,
        "pins_sha256": hashlib.sha256(pins.encode()).hexdigest(),
        "sdc_sha256": digest(sdc),
        "spef_sha256": digest(results / "6_final.spef"),
    }


def main():
    output = ROOT / "evidence"
    output.mkdir(exist_ok=True)
    inputs = json.loads((ROOT / "inputs.json").read_text())
    inputs["image"] = Path("scripts/physical/image.txt").read_text().strip()
    inputs["runs"] = runs = []
    for period in ("3.0", "1.7"):
        for design in ("baseline", "evolutionary"):
            runs.append(collect(ROOT / f"{design}-{period}", inputs, output))
        assert runs[-1]["sdc_sha256"] == runs[-2]["sdc_sha256"]
    assert len({r["pins_sha256"] for r in runs}) == 1
    (output / "results.json").write_text(json.dumps(inputs, indent=2) + "\n")


if __name__ == "__main__":
    main()
