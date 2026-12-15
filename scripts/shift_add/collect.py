"""Reuse the post-route checks and record only incremental runs."""

import json
from pathlib import Path

from scripts.physical.collect import collect, digest
from scripts.shift_add.check import ARCHIVE, DIRECT, ROOT


def main():
    original = json.loads(ARCHIVE.read_text())
    data = json.loads(Path("build/physical/inputs.json").read_text())
    for key in ("challenge_id", "parameters", "baseline", "evolutionary"):
        assert original[key] == data[key]
    data["direct"] = json.loads((ROOT / "check.json").read_text())
    assert digest(DIRECT) == data["direct"]["sha256"]
    assert Path("scripts/physical/image.txt").read_text().strip() == original["image"]
    dest = ROOT / "evidence"
    dest.mkdir(exist_ok=True)
    data["anchor_results_sha256"] = digest(ARCHIVE)
    data["image"] = original["image"]
    data["runs"] = []
    excerpts = []
    for seed in (42, 43):
        folder = ROOT / str(seed)
        output = folder / "reports"
        output.mkdir(exist_ok=True)
        for name in ("direct",) if seed == 42 else ("direct", "baseline", "evolutionary"):
            for period in (3.0, 1.7):
                work = folder / "build/physical" / f"{name}-{period}"
                log = (work / "flow.log").read_text()
                for flag in ("-random_seed", "set_global_routing_random -seed", "-or_seed"):
                    assert f"{flag} {seed}" in log
                row = collect(work, data, output)
                anchor = next(r for r in original["runs"] if r["period_ns"] == period)
                for field in ("sdc_sha256", "pins_sha256"):
                    assert row[field] == anchor[field]
                data["runs"].append({"seed": seed, **row})
                report = (output / f"{work.name}.rpt").read_text()
                excerpts.append(f"seed {seed} {work.name}")
                excerpts.extend(
                    line.strip()
                    for line in report.splitlines()
                    if any(
                        term in line
                        for term in (
                            'drc_errors"',
                            "area__stdcell",
                            "violation_count",
                            "check_setup_ok",
                            "slack (",
                            "Total   ",
                            "unannotated drivers.",
                        )
                    )
                )
                excerpts.append("")
    (dest / "readback.rpt").write_text("\n".join(excerpts))
    (dest / "results.json").write_text(json.dumps(data, indent=2) + "\n")


if __name__ == "__main__":
    main()
