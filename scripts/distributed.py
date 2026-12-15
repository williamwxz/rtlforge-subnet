"""Single or batched offline signed rounds. Use only trusted experiment artifacts."""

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
from rtlforge.challenges.private import validation_challenge
from rtlforge.incentive import RawSubmission, score_epoch_submissions
from rtlforge.miner.server import build_solver, create_miner_app
from rtlforge.protocol import PublicChallengeSpec, SolveResponse
from rtlforge.sealed import Reveal, Round, authenticate_reply
from rtlforge.sealed import encode as wire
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


def issue(run, spec=SPEC, issuer=None):
    issuer = issuer or make_dev_keypair()
    return sign(
        issuer,
        {
            "run": run,
            "issuer": issuer.ss58_address,
            "spec": spec.model_dump(),
            "limit_ms": LIMIT_MS,
            "origin": host(),
        },
    )


def check_task(packet, run, issuer, spec=SPEC):
    data = authenticate(packet, issuer)
    if (data["run"], data["issuer"], data["spec"], data["limit_ms"]) != (
        run,
        issuer,
        spec.model_dump(),
        LIMIT_MS,
    ):
        raise ValueError("wrong round")


async def solve(task, role, miner=None):
    miner, caller = miner or make_dev_keypair(), make_dev_keypair()
    solver = build_solver(role)

    class TimedSolver:
        name = solver.name
        generation_ms = 0.0

        def solve(self, spec):
            start = time.perf_counter()
            rtl = solver.solve(spec)
            self.generation_ms = (time.perf_counter() - start) * 1000
            return rtl

    timed = TimedSolver()
    app = create_miner_app(
        signer=miner,
        solver=timed,
        allowed_validator_hotkeys={caller.ss58_address},
    )
    # Historical single-miner artifact harness. Each call is its own sealed session.
    frame = Round.fresh(PublicChallengeSpec.model_validate(task["data"]["spec"]), 10)
    origin = host()
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://localhost"
    ) as client:
        start = time.perf_counter()
        for path in ("/commit", "/reveal"):
            body = wire(frame)
            headers = sign_btauth_request(
                caller, method="POST", path=path, body=body, receiver_ss58=miner.ss58_address
            )
            response = await client.post(path, headers=headers, content=body)
            response.raise_for_status()
            data = authenticate_reply(
                caller.ss58_address,
                miner.ss58_address,
                frame,
                response.headers["X-RTLForge-Signature"],
                response.content,
            )
            if path == "/commit":
                frame = Reveal(round=frame, digest=data.digest)
        elapsed = (time.perf_counter() - start) * 1000
        replay = await client.post(path, headers=headers, content=body)
        if replay.status_code != 401:
            raise RuntimeError("request replay accepted")
        result = SolveResponse(
            challenge_id=frame.round.challenge.challenge_id,
            miner_hotkey=miner.ss58_address,
            solver_name=solver.name,
            rtl_code=data.rtl,
            generation_time_ms=timed.generation_ms,
        )
    return sign(
        miner,
        {
            "task_hash": sha256(encode(task)).hexdigest(),
            "role": role,
            "origin": origin,
            "response": result.model_dump(),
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
        or result.challenge_id != task["data"]["spec"]["challenge_id"]
        or data["replay_status"] != 401
        or result.miner_hotkey != address
        or result.solver_name != build_solver(role).name
        or not 0 <= result.generation_time_ms <= data["request_ms"] <= LIMIT_MS
    ):
        raise ValueError("invalid binding or budget")
    if address in seen or role in seen.values():
        raise ValueError("replayed response")
    seen[address] = role
    return result


def judge(task, packets, addresses, challenge=TASK):
    start = time.perf_counter()
    seen, rows = {}, []
    challenge = validation_challenge(challenge)
    baseline = verify_rtl(challenge, challenge.baseline_rtl)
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
                verify_rtl(challenge, result.rtl_code),
            )
        )
    scored = score_epoch_submissions(rows, baseline.ppa_cost)
    return {
        "host": host(),
        "baseline": baseline.model_dump(),
        "vectors": challenge.num_test_vectors,
        "scores": [row.model_dump() for row in scored],
        "rejected_replays": len(rows),
        "judge_ms": (time.perf_counter() - start) * 1000,
    }


def write(path, packet):
    path.write_text(json.dumps(packet, indent=2) + "\n")
    print(path, sha256(path.read_bytes()).hexdigest())


def challenges():
    families = ("pid_datapath", "fir_filter", "mac_tile", "crc_engine") * 2
    return [TASK] + [
        generate_challenge(seed=f"0xrtlforge2026_demo_{i}", epoch=i, family=families[i])
        for i in range(1, len(families))
    ]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["issue", *ROLES, "judge", "control"])
    parser.add_argument("directory", type=Path)
    parser.add_argument("--batch", action="store_true")
    args = parser.parse_args()
    mode, root = args.mode, args.directory
    start = time.perf_counter()
    root.mkdir(exist_ok=True, parents=True)
    cases = challenges() if args.batch else [TASK]
    run = os.environ.get("ROUND", "local-" + secrets.token_hex(16))
    if mode == "control" and args.batch:
        run += "-control"
    if mode not in ("issue", "control"):
        run = os.environ["ROUND"]

    def read(name):
        payload = json.loads((root / f"{name}.json").read_text())
        if not args.batch:
            return [payload]
        if not isinstance(payload, list) or len(payload) != len(cases):
            raise ValueError("incomplete batch")
        return payload

    def save(name, items):
        write(root / f"{name}.json", items if args.batch else items[0])

    if mode in ("issue", "control"):
        key = make_dev_keypair()
        tasks = [issue(run, case.public_spec, key) for case in cases]
        issuer = key.ss58_address
        save("task", tasks)
    else:
        tasks, issuer = read("task"), os.environ["ISSUER"]
    for task, case in zip(tasks, cases, strict=True):
        check_task(task, run, issuer, case.public_spec)

    roles = ROLES if mode == "control" else (mode,) if mode in ROLES else ()
    miners = {role: make_dev_keypair() for role in roles}
    packets = {role: [] for role in roles}
    addresses = {role: key.ss58_address for role, key in miners.items()}
    if mode == "judge":
        packets = {role: read(role) for role in ROLES}
        addresses = {role: os.environ[role.upper()] for role in ROLES}

    reports = []
    for i, (task, case) in enumerate(zip(tasks, cases, strict=True)):
        for role in roles:
            packet = asyncio.run(solve(task, role, miners[role]))
            packets[role].append(packet)
            print(role, i, packet["data"]["request_ms"], "ms", flush=True)
        if mode in ("judge", "control"):
            report = judge(task, {role: packets[role][i] for role in ROLES}, addresses, case)
            report["process_ms"] = (time.perf_counter() - start) * 1000
            report["challenge_id"] = case.public_spec.challenge_id
            reports.append(report)
            print("validated", i, report["challenge_id"], report["process_ms"], flush=True)
    for role in roles:
        save(role, packets[role])
    if mode in ("issue", *ROLES):
        address = issuer if mode == "issue" else addresses[mode]
        print("address=" + address)
        if os.getenv("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a") as output:
                print("address=" + address, file=output)
        return
    save("report", reports)
    if not all(row["verification"]["passed"] for r in reports for row in r["scores"]):
        raise SystemExit("verification failed")


if __name__ == "__main__":
    main()
