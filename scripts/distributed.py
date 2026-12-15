"""One offline signed round. Use only trusted experiment artifacts."""

import argparse
import asyncio
import json
import os
import platform
import secrets
import time
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path

import bittensor as bt
import httpx

from rtlforge.auth import make_dev_keypair, sign_btauth_request
from rtlforge.challenges import generate_challenge
from rtlforge.incentive import RawSubmission, score_epoch_submissions
from rtlforge.miner.server import build_solver, create_miner_app
from rtlforge.protocol import SolveRequest, SolveResponse
from rtlforge.verifier import verify_rtl

ROLES = ("optimized", "evolutionary")
TASK = generate_challenge(seed="block_8662294_netuid_723", epoch=0, family="pid_datapath")
SPEC = TASK.public_spec
LIMIT_MS = 10000


def encode(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def host():
    return {
        "hostname": platform.node(),
        "python": platform.python_version(),
        "cpus": os.cpu_count(),
        "image": os.getenv("ImageVersion"),
        "utc_ns": time.time_ns(),
    }


def sign(key, data):
    return {"data": data, "signature": key.sign(encode(data)).hex()}


def authenticate(packet, address):
    data = packet["data"]
    key = bt.sp_core.Keypair(ss58_address=address)
    if not key.verify(encode(data), bytes.fromhex(packet["signature"])):
        raise ValueError("bad signature")
    return data


def issue(run):
    issuer = make_dev_keypair()
    return sign(
        issuer,
        {
            "run": run,
            "issuer": issuer.ss58_address,
            "spec": SPEC.model_dump(),
            "limit_ms": LIMIT_MS,
            "origin": host(),
        },
    )


def check_task(packet, run, issuer):
    data = authenticate(packet, issuer)
    if (data["run"], data["issuer"], data["spec"], data["limit_ms"]) != (
        run,
        issuer,
        SPEC.model_dump(),
        LIMIT_MS,
    ):
        raise ValueError("wrong round")


async def solve(task, role):
    miner, caller = make_dev_keypair(), make_dev_keypair()
    solver = build_solver(role)
    app = create_miner_app(
        miner_hotkey_ss58=miner.ss58_address,
        solver=solver,
        allowed_validator_hotkeys={caller.ss58_address},
    )
    body = SolveRequest(challenge=task["data"]["spec"]).model_dump_json().encode()
    headers = sign_btauth_request(
        caller, method="POST", path="/solve", body=body, receiver_ss58=miner.ss58_address
    )
    origin = host()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://localhost"
    ) as client:
        start = time.perf_counter()
        response = await client.post("/solve", headers=headers, content=body)
        elapsed = (time.perf_counter() - start) * 1000
        response.raise_for_status()
        replay = await client.post("/solve", headers=headers, content=body)
        if replay.status_code != 401:
            raise RuntimeError("request replay accepted")
    return sign(
        miner,
        {
            "task_hash": sha256(encode(task)).hexdigest(),
            "role": role,
            "origin": origin,
            "response": response.json(),
            "request_ms": elapsed,
            "replay_status": replay.status_code,
            "trace": [asdict(t) for t in getattr(solver, "last_search_trace", [])],
        },
    )


def accept(packet, task, role, address, seen):
    data = authenticate(packet, address)
    result = SolveResponse.model_validate(data["response"])
    if (
        data["task_hash"] != sha256(encode(task)).hexdigest()
        or data["role"] != role
        or result.challenge_id != SPEC.challenge_id
        or result.miner_hotkey != address
        or result.solver_name != build_solver(role).name
        or not 0 <= result.generation_time_ms <= data["request_ms"] <= LIMIT_MS
    ):
        raise ValueError("invalid binding or budget")
    if address in seen or role in seen.values():
        raise ValueError("replayed response")
    seen[address] = role
    return result


def judge(task, packets, addresses):
    start = time.perf_counter()
    seen, rows = {}, []
    baseline = verify_rtl(TASK, TASK.baseline_rtl)
    if not baseline.passed:
        raise RuntimeError(baseline.error_message)
    for uid, role in enumerate(ROLES):
        args = packets[role], task, role, addresses[role], seen
        result = accept(*args)
        try:
            accept(*args)
        except ValueError as exc:
            if str(exc) != "replayed response":
                raise
        else:
            raise RuntimeError("response replay accepted")
        rows.append(
            RawSubmission(
                uid,
                result.miner_hotkey,
                result.solver_name,
                time.time_ns(),
                verify_rtl(TASK, result.rtl_code),
            )
        )
    scored = score_epoch_submissions(rows, baseline.ppa_cost)
    return {
        "host": host(),
        "baseline": baseline.model_dump(),
        "vectors": TASK.num_test_vectors,
        "scores": [row.model_dump() for row in scored],
        "rejected_replays": len(rows),
        "judge_ms": (time.perf_counter() - start) * 1000,
    }


def write(path, packet):
    path.write_text(json.dumps(packet, indent=2) + "\n")
    print(path, sha256(path.read_bytes()).hexdigest())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["issue", *ROLES, "judge", "control"])
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    mode, root = args.mode, args.directory
    start = time.perf_counter()
    root.mkdir(exist_ok=True, parents=True)
    run = os.environ.get("ROUND", "local-" + secrets.token_hex(16))
    if mode in ("issue", "control"):
        task = issue(run)
        issuer = task["data"]["issuer"]
        write(root / "task.json", task)
    else:
        run, issuer = os.environ["ROUND"], os.environ["ISSUER"]
        task = json.loads((root / "task.json").read_text())
    check_task(task, run, issuer)
    packets, addresses = {}, {}
    if mode in ROLES or mode == "control":
        for role in ROLES if mode == "control" else (mode,):
            packet = asyncio.run(solve(task, role))
            write(root / f"{role}.json", packet)
            packets[role] = packet
            addresses[role] = packet["data"]["response"]["miner_hotkey"]
            print(role, packet["data"]["request_ms"], "ms")
    if mode in ("issue", *ROLES):
        address = issuer if mode == "issue" else addresses[mode]
        print("address=" + address)
        if os.getenv("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a") as output:
                print("address=" + address, file=output)
        return
    if mode == "judge":
        for role in ROLES:
            packets[role] = json.loads((root / f"{role}.json").read_text())
            addresses[role] = os.environ[role.upper()]
    report = judge(task, packets, addresses)
    report["process_ms"] = (time.perf_counter() - start) * 1000
    write(root / "report.json", report)
    print(json.dumps(report))
    if not all(row["verification"]["passed"] for row in report["scores"]):
        raise SystemExit("verification failed")


if __name__ == "__main__":
    main()
