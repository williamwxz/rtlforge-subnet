"""Exercise a real signed FastAPI request and the offline envelope checks."""

import asyncio
import hashlib
import json
import runpy
from copy import deepcopy
from pathlib import Path

import pytest

experiment = runpy.run_path(str(Path(__file__).parents[1] / "scripts" / "distributed.py"))


def test_signed_round_bindings():
    accept, check_task, issue, solve = (
        experiment[name] for name in ("accept", "check_task", "issue", "solve")
    )
    assert experiment["SPEC"].challenge_id == "pid_datapath_e0_043b024300"
    task = issue("first")
    issuer = task["data"]["issuer"]
    check_task(task, "first", issuer)
    with pytest.raises(ValueError, match="wrong round"):
        check_task(task, "second", issuer)

    packet = asyncio.run(solve(task, "optimized"))
    address = packet["data"]["response"]["miner_hotkey"]
    assert packet["data"]["replay_status"] == 401
    seen = {}
    with pytest.raises(ValueError, match="binding"):
        accept(packet, issue("second"), "optimized", address, seen)
    with pytest.raises(ValueError, match="binding"):
        accept(packet, task, "evolutionary", address, seen)
    with pytest.raises(ValueError, match="bad signature"):
        accept(packet, task, "optimized", issuer, seen)
    invalid = deepcopy(packet)
    invalid["data"]["response"]["rtl_code"] += " // modified"
    with pytest.raises(ValueError, match="bad signature"):
        accept(invalid, task, "optimized", address, seen)
    assert not seen
    accept(packet, task, "optimized", address, seen)
    with pytest.raises(ValueError, match="replayed response"):
        accept(packet, task, "optimized", address, seen)


def test_recorded_competition_matches_control():
    root = Path(__file__).parents[1] / "docs" / "distributed"

    def verify(directory):
        task = json.loads((directory / "task.json").read_text())
        report = json.loads((directory / "report.json").read_text())
        experiment["check_task"](
            task, "49435782913-1-b3b3e2a42d6e5fa1f14e42e42cbcf0b056317663", task["data"]["issuer"]
        )
        seen = {}
        for role, row in zip(experiment["ROLES"], report["scores"], strict=True):
            packet = json.loads((directory / f"{role}.json").read_text())
            result = experiment["accept"](packet, task, role, row["hotkey"], seen)
            assert packet["data"]["replay_status"] == 401
            assert row["verification"]["passed"]
            yield result.rtl_code, row["verification"]["structural_hash"], row["normalized_weight"]

    assert list(verify(root)) == list(verify(root / "control"))

    jobs = json.loads((root / "jobs.json").read_text())
    assert len({job["runner_name"] for job in jobs}) == 4
    digests = {}
    for job in jobs:
        for line in job["excerpts"]:
            if "Z round/" in line:
                path, digest = line.split("Z round/")[1].split()
                digests[path] = digest
    for prefix in ("", "control/"):
        for name in ("task", "optimized", "evolutionary", "report"):
            path = f"{prefix}{name}.json"
            assert hashlib.sha256((root / path).read_bytes()).hexdigest() == digests[path]
