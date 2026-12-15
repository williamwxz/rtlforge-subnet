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


def test_batch_rejects_stale_packets():
    issue = experiment["issue"]
    accept = experiment["accept"]
    cases = experiment["challenges"]()
    assert len({case.public_spec.challenge_id for case in cases}) == 8
    assert len({case.public_spec.family for case in cases}) == 4
    issuer = experiment["make_dev_keypair"]()
    first, second = [issue("batch", case.public_spec, issuer) for case in cases[:2]]
    with pytest.raises(ValueError, match="wrong round"):
        experiment["check_task"](first, "batch", issuer.ss58_address, cases[1].public_spec)
    packet = asyncio.run(experiment["solve"](first, "optimized"))
    address = packet["data"]["response"]["miner_hotkey"]
    with pytest.raises(ValueError, match="binding"):
        accept(packet, second, "optimized", address, {})


def test_batch_rejects_missing_task(tmp_path, monkeypatch):
    monkeypatch.setenv("ROUND", "batch")
    monkeypatch.setenv("ISSUER", "unused")
    (tmp_path / "task.json").write_text("[]")
    monkeypatch.setattr("sys.argv", ["distributed.py", "optimized", str(tmp_path), "--batch"])
    with pytest.raises(ValueError, match="incomplete batch"):
        experiment["main"]()


def test_archived_batch():
    root = Path(__file__).parents[1] / "docs" / "distributed" / "batch"
    metadata = json.loads((root / "jobs.json").read_text())
    jobs = {job["name"]: job for job in metadata["jobs"]}
    assert len({job["runner_name"] for job in jobs.values()}) == 5
    cases = experiment["challenges"]()
    run = "49436614040-1-" + metadata["head_sha"]

    def recorded(job, filename):
        name = f"{filename}.json"
        directory = root / "control" if job == "control" else root
        raw = (directory / name).read_bytes()
        expected = f"round/{name} {hashlib.sha256(raw).hexdigest()}"
        assert any(line.endswith(expected) for line in jobs[job]["excerpts"])
        items = json.loads(raw)
        assert len(items) == len(cases)
        return items

    def address(job):
        return next(
            line.split("address=")[1] for line in jobs[job]["excerpts"] if "Z address=" in line
        )

    for control in (False, True):
        tasks = recorded("control" if control else "issue", "task")
        reports = recorded("control" if control else "judge", "report")
        packets = {
            role: recorded("control" if control else role, role) for role in experiment["ROLES"]
        }
        for i, case in enumerate(cases):
            task, report = tasks[i], reports[i]
            issuer = task["data"]["issuer"] if control else address("issue")
            experiment["check_task"](
                task, run + ("-control" if control else ""), issuer, case.public_spec
            )
            assert report["challenge_id"] == case.public_spec.challenge_id
            assert report["baseline"]["passed"] and report["rejected_replays"] == 2
            seen = {}
            for role, row in zip(experiment["ROLES"], report["scores"], strict=True):
                key = row["hotkey"] if control else address(role)
                result = experiment["accept"](packets[role][i], task, role, key, seen)
                assert result.miner_hotkey == row["hotkey"]
                assert row["verification"]["passed"]

    for role in experiment["ROLES"]:
        for distributed, local in zip(recorded(role, role), recorded("control", role), strict=True):
            assert (
                distributed["data"]["response"]["rtl_code"] == local["data"]["response"]["rtl_code"]
            )
    for distributed, local in zip(
        recorded("judge", "report"), recorded("control", "report"), strict=True
    ):
        for left, right in zip(distributed["scores"], local["scores"], strict=True):
            for metric in ("structural_hash", "ppa_cost"):
                assert left["verification"][metric] == right["verification"][metric]
            assert left["normalized_weight"] == right["normalized_weight"]
