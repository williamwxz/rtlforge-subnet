"""Bittensor 11 native RTLForge validator (local HTTP demo mode + live subtensor mode)."""

from __future__ import annotations

import asyncio
import json
import math
import socket
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any

import bittensor as bt
import httpx
import typer
import uvicorn
from rich.console import Console
from rich.table import Table

from rtlforge.auth import make_dev_keypair, resolve_hotkey_ss58, sign_btauth_request
from rtlforge.challenges import ALL_FAMILIES, generate_challenge
from rtlforge.challenges.private import validation_challenge
from rtlforge.incentive import (
    MovingAverageWeightTracker,
    RawSubmission,
    ScoringConfig,
    score_epoch_submissions,
)
from rtlforge.miner.server import create_miner_app
from rtlforge.miner.solvers import (
    AdversarialSolver,
    BaselineSolver,
    BaseSolver,
    EvolutionarySolver,
    OptimizedSolver,
)
from rtlforge.protocol import (
    ChallengeFamily,
    EpochTelemetry,
    VerificationResult,
)
from rtlforge.sealed import MAX_REPLY, Reveal, Round, authenticate_reply, encode
from rtlforge.verifier import verify_rtl

console = Console()
POLICY = "sealed-sampled-top3-v1"


@dataclass(frozen=True)
class MinerTarget:
    """Addressable miner peer discovered from local config or Bittensor metagraph."""

    uid: int
    hotkey: str
    url: str
    label: str = ""


class RTLForgeValidator:
    """Queries RTLForge miners over btauth/1 HTTP, verifies via EDA, and maintains EMA weights."""

    def __init__(
        self,
        signer: Any,
        *,
        scoring_config: ScoringConfig | None = None,
        http_timeout_s: float = 15.0,
    ) -> None:
        self.signer = signer
        self.hotkey_ss58 = resolve_hotkey_ss58(signer)
        self.scoring_config = scoring_config or ScoringConfig()
        self.weight_tracker = MovingAverageWeightTracker(alpha=self.scoring_config.ema_alpha)
        self.http_timeout_s = http_timeout_s

        self._slots = threading.BoundedSemaphore(32)

    def _exchange(self, client, target, frame, deadline):
        path = "/commit" if isinstance(frame, Round) else "/reveal"
        try:
            body = encode(frame)
            headers = sign_btauth_request(
                self.signer, method="POST", path=path, body=body, receiver_ss58=target.hotkey
            )
            headers.update({"Content-Type": "application/json", "Accept-Encoding": "identity"})
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None
            with client.stream(
                "POST",
                target.url.rstrip("/") + path,
                content=body,
                headers=headers,
                timeout=remaining,
                follow_redirects=False,
            ) as response:
                if response.status_code != 200 or "content-encoding" in response.headers:
                    return None
                data = bytearray()
                limit = MAX_REPLY if isinstance(frame, Reveal) else 128
                for chunk in response.iter_bytes():
                    if time.monotonic() >= deadline or len(data) + len(chunk) > limit:
                        return None
                    data.extend(chunk)
                payload = authenticate_reply(
                    self.hotkey_ss58,
                    target.hotkey,
                    frame,
                    response.headers.get("X-RTLForge-Signature", ""),
                    bytes(data),
                )
            end = frame.commit_by if isinstance(frame, Round) else frame.round.reveal_by
            if time.monotonic() < deadline and time.time_ns() < end:
                return payload, time.time_ns()
        except Exception:  # noqa: BLE001 - untrusted responses must not escape to telemetry
            return None
        return None

    def _phase(self, client, requests, deadline):
        pool = ThreadPoolExecutor(max_workers=16)
        try:
            futures = {}
            for target, frame in requests:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not self._slots.acquire(timeout=remaining):
                    break
                future = pool.submit(self._exchange, client, target, frame, deadline)
                future.add_done_callback(lambda _: self._slots.release())
                futures[future] = target
            done, _ = wait(futures, timeout=max(0, deadline - time.monotonic()))
            return {futures[f]: f.result() for f in done if f.result() is not None}
        finally:
            pool.shutdown(wait=False, cancel_futures=True)

    def collect(self, client, targets, spec):
        """Freeze the successful commit set. Late futures cannot mutate either snapshot."""
        if len(targets) > 256:
            raise ValueError("too many miner targets")
        uids = Counter(t.uid for t in targets)
        keys = Counter(t.hotkey for t in targets)
        peers = [t for t in targets if t.uid >= 0 and uids[t.uid] == keys[t.hotkey] == 1]
        start = time.monotonic()
        r = Round.fresh(spec, self.http_timeout_s)
        commits = self._phase(client, [(t, r) for t in peers], start + self.http_timeout_s)
        if commits and len(commits) < len(peers):
            # An absent commitment cannot shorten the common commit window.
            time.sleep(max(0, start + self.http_timeout_s - time.monotonic()))
        frozen = tuple(
            (t, Reveal(round=r, digest=commits[t][0].digest)) for t in peers if t in commits
        )
        opened = self._phase(
            client,
            frozen,
            min(time.monotonic() + self.http_timeout_s, start + 2 * self.http_timeout_s),
        )
        return {t: (opening.rtl, stamp) for t, (opening, stamp) in opened.items()}

    def run_epoch(
        self,
        *,
        epoch: int,
        seed: str,
        targets: list[MinerTarget],
        family: ChallengeFamily | None = None,
        client: httpx.Client | None = None,
    ) -> EpochTelemetry:
        """Execute a complete validator epoch: generate -> sign/query -> verify -> score -> EMA."""
        # Never leave a prior proposal ready to submit after an aborted epoch.
        old_weights = self.weight_tracker.weights
        self.weight_tracker.update([])
        challenge = validation_challenge(generate_challenge(seed=seed, epoch=epoch, family=family))
        baseline_ver = verify_rtl(challenge, challenge.baseline_rtl)
        if (
            not baseline_ver.passed
            or baseline_ver.stage_failed
            or not baseline_ver.structural_hash
            or baseline_ver.ppa_cost is None
            or not 0 < baseline_ver.ppa_cost < math.inf
        ):
            raise RuntimeError(
                f"Reference baseline failed verification for {challenge.public_spec.challenge_id}: "
                f"{baseline_ver.stage_failed} - {baseline_ver.error_message}"
            )

        own_client = client is None
        http_client = (
            client
            if client is not None
            else httpx.Client(timeout=self.http_timeout_s, trust_env=False)
        )
        raw_submissions: list[RawSubmission] = []
        try:
            opened = self.collect(http_client, targets, challenge.public_spec)
            uid_counts = Counter(t.uid for t in targets)
            for target in targets:
                if target.uid < 0 or uid_counts[target.uid] != 1:
                    continue  # a conflicting UID cannot invalidate unrelated miners
                rtl, submitted_at_ns = opened.get(target, (None, 0))
                check = (
                    verify_rtl(challenge, rtl)
                    if rtl is not None
                    else VerificationResult(
                        passed=False,
                        stage_failed="network",
                        error_message="No valid sealed opening",
                    )
                )
                raw_submissions.append(
                    RawSubmission(
                        uid=target.uid,
                        hotkey=target.hotkey,
                        solver_name=target.label or "miner",
                        submitted_at_ns=submitted_at_ns,
                        verification=check,
                        rtl_code=rtl,
                    )
                )
        finally:
            if own_client:
                http_client.close()

        scored = score_epoch_submissions(
            submissions=raw_submissions,
            baseline_ppa_cost=baseline_ver.ppa_cost,
            config=self.scoring_config,
        )
        telemetry = EpochTelemetry(
            validation_policy=POLICY,
            sampled_vectors=challenge.num_test_vectors,
            epoch=epoch,
            seed=seed,
            challenge_id=challenge.public_spec.challenge_id,
            family=challenge.public_spec.family,
            module_name=challenge.public_spec.module_name,
            baseline_gate_count=int(baseline_ver.gate_count or 0),
            baseline_logic_depth=int(baseline_ver.logic_depth or 0),
            baseline_ppa_cost=float(baseline_ver.ppa_cost),
            baseline_structural_hash=str(baseline_ver.structural_hash or ""),
            baseline_cell_counts=dict(baseline_ver.cell_counts),
            baseline_rtl=challenge.baseline_rtl,
            submissions=scored,
        )
        self.weight_tracker.weights = old_weights
        self.weight_tracker.update(scored)
        return telemetry


class _BackgroundMinerServer:
    """Lightweight background uvicorn server for real local TCP HTTP + btauth/1 validation."""

    def __init__(
        self,
        *,
        uid: int,
        solver: BaseSolver,
        allowed_validator_hotkeys: set[str],
        dev_uri: str | None = None,
        signer: Any | None = None,
    ) -> None:
        self.uid = uid
        self.keypair = signer if signer is not None else make_dev_keypair(dev_uri)
        self.hotkey = resolve_hotkey_ss58(self.keypair)
        self.solver = solver
        self.port = _find_free_port()
        self.url = f"http://127.0.0.1:{self.port}"
        self.app = create_miner_app(
            signer=self.keypair,
            solver=solver,
            allowed_validator_hotkeys=allowed_validator_hotkeys,
        )
        self._config = uvicorn.Config(
            self.app,
            host="127.0.0.1",
            port=self.port,
            log_level="error",
            timeout_graceful_shutdown=2,
        )
        self._server = uvicorn.Server(self._config)
        self._thread = threading.Thread(target=self._server.run, daemon=True)

    def start(self) -> MinerTarget:
        self._thread.start()
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline:
            try:
                r = httpx.get(f"{self.url}/health", timeout=0.5)
                if r.status_code == 200:
                    return MinerTarget(
                        uid=self.uid,
                        hotkey=self.hotkey,
                        url=self.url,
                        label=self.solver.name,
                    )
            except httpx.HTTPError:
                time.sleep(0.05)
        raise RuntimeError(f"Local miner {self.solver.name} failed to start on {self.url}")

    def stop(self) -> None:
        self._server.should_exit = True
        if self._thread.is_alive():
            self._thread.join(timeout=5.0)


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def run_local_multi_epoch(
    *,
    num_epochs: int = 4,
    seed_prefix: str = "0xrtlforge2026_epoch",
    telemetry_out: Path = Path("artifacts/demo_telemetry.json"),
) -> dict[str, Any]:
    """Spin up 4 live FastAPI miners (Evolutionary, Optimized, Baseline, Adversarial) and run signed epochs."""
    val_keypair = make_dev_keypair()
    validator = RTLForgeValidator(signer=val_keypair, http_timeout_s=25.0)
    allowed = {validator.hotkey_ss58}

    evol_solver = EvolutionarySolver(time_budget_s=3.5)
    opt_solver = OptimizedSolver()
    base_solver = BaselineSolver()
    adv_solver = AdversarialSolver(mode="cycle", copy_source=opt_solver)

    # Query order: Evolutionary (uid 0), Optimized (uid 1), Baseline (uid 2), Adversarial (uid 3).
    # Receipt order has no effect on sharing a hash.
    servers = [
        _BackgroundMinerServer(
            uid=0,
            solver=evol_solver,
            allowed_validator_hotkeys=allowed,
        ),
        _BackgroundMinerServer(
            uid=1,
            solver=opt_solver,
            allowed_validator_hotkeys=allowed,
        ),
        _BackgroundMinerServer(
            uid=2,
            solver=base_solver,
            allowed_validator_hotkeys=allowed,
        ),
        _BackgroundMinerServer(
            uid=3,
            solver=adv_solver,
            allowed_validator_hotkeys=allowed,
        ),
    ]

    targets: list[MinerTarget] = []
    epochs_data: list[EpochTelemetry] = []
    try:
        for srv in servers:
            targets.append(srv.start())

        for ep in range(num_epochs):
            family = ALL_FAMILIES[ep % len(ALL_FAMILIES)]
            seed = f"{seed_prefix}_{ep}"
            ep_tel = validator.run_epoch(epoch=ep, seed=seed, targets=targets, family=family)
            epochs_data.append(ep_tel)
    finally:
        for srv in servers:
            srv.stop()

    uids, final_weights = validator.weight_tracker.to_subtensor_payload()
    summary = {
        "mode": "local",
        "auth_protocol": bt.http_auth.VERSION,
        "bittensor_version": bt.__version__,
        "validator_hotkey": validator.hotkey_ss58,
        "miners": [
            {"uid": t.uid, "hotkey": t.hotkey, "solver": t.label, "url": t.url} for t in targets
        ],
        "final_ema_weights": {
            str(u): round(w, 6) for u, w in validator.weight_tracker.normalized_weights().items()
        },
        "set_weights_payload": {"uids": uids, "weights": final_weights},
        "epochs": [e.model_dump() for e in epochs_data],
    }

    telemetry_out.parent.mkdir(parents=True, exist_ok=True)
    telemetry_out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def _discover_subtensor_targets(
    network: str,
    netuid: int,
    validator_hotkey: str,
    axon_host_override: str | None = None,
) -> tuple[str, list[MinerTarget]]:
    """Fetch current block hash seed & active miner endpoints via Bittensor 11 metagraph."""

    async def _fetch() -> tuple[str, Any]:
        async with bt.Client(network) as client:
            meta = await bt.metagraph.fetch(client, netuid)
            if meta is None:
                raise RuntimeError(f"Subnet netuid={netuid} not found on network={network}")
            return f"block_{meta.block}_netuid_{netuid}", meta

    seed, meta = asyncio.run(_fetch())
    targets: list[MinerTarget] = []
    for neuron in meta.neurons:
        if neuron.hotkey == validator_hotkey:
            continue
        if not neuron.axon:
            continue
        axon_url = (
            neuron.axon
            if isinstance(neuron.axon, str)
            else bt.metagraph._axon_endpoint(neuron.axon)
        )
        if not axon_url:
            continue
        if axon_host_override:
            # Preserve exact on-chain port while routing localnet TEST-NET-2 IPs to localhost.
            port = int(getattr(neuron.axon, "port", 0) or axon_url.rsplit(":", 1)[-1])
            axon_url = f"http://{axon_host_override}:{port}"
        elif not axon_url.startswith(("http://", "https://")):
            axon_url = f"http://{axon_url}"
        targets.append(
            MinerTarget(uid=int(neuron.uid), hotkey=str(neuron.hotkey), url=axon_url, label="live")
        )
    return seed, targets


def run_subtensor_epoch(
    *,
    network: str,
    netuid: int,
    wallet_name: str,
    wallet_hotkey: str,
    wallet_path: str | None = None,
    dry_run: bool = True,
    axon_host_override: str | None = None,
    telemetry_out: Path = Path("artifacts/subtensor_telemetry.json"),
) -> dict[str, Any]:
    """Run one live Bittensor 11 subtensor validation epoch and optionally submit SetWeights."""
    wallet_kwargs: dict[str, Any] = {"name": wallet_name, "hotkey": wallet_hotkey}
    if wallet_path:
        wallet_kwargs["path"] = wallet_path
    wallet = bt.Wallet(**wallet_kwargs)
    validator = RTLForgeValidator(signer=wallet, http_timeout_s=25.0)

    seed, targets = _discover_subtensor_targets(
        network, netuid, validator.hotkey_ss58, axon_host_override=axon_host_override
    )
    ep_tel = validator.run_epoch(epoch=0, seed=seed, targets=targets)
    uids, weights = validator.weight_tracker.to_subtensor_payload()

    tx_result: str = "dry_run (not submitted)"
    tx_success: bool | None = None
    tx_block_hash: str | None = None
    tx_extrinsic_id: str | None = None
    # Check again at the transaction boundary, independently of tracker state.
    eligible = {
        r.uid: r.normalized_weight
        for r in ep_tel.submissions
        if r.verification.passed
        and r.verification.structural_hash
        and r.verification.ppa_cost is not None
        and 0 < r.verification.ppa_cost < ep_tel.baseline_ppa_cost < math.inf
        and r.raw_score > 0
        and r.normalized_weight > 0
    }
    if (
        not uids
        or len(uids) != len(weights)
        or sorted(eligible) != uids
        or not math.isclose(sum(weights), 1.0)
        or not all(w > 0 and math.isclose(w, eligible[u]) for u, w in zip(uids, weights))
    ):
        uids, weights = [], []
        tx_result = "skipped (no eligible weights)"
    elif not dry_run:
        with bt.Subtensor(network) as sub:
            res = sub.execute(
                bt.SetWeights(netuid=netuid, uids=uids, weights=weights),
                wallet=wallet,
            )
            if not res.success and "CommitReveal" in str(res.error or res.message):
                res = sub.execute(
                    bt.CommitWeights(netuid=netuid, uids=uids, weights=weights),
                    wallet=wallet,
                )
            tx_success = bool(res.success)
            tx_block_hash = res.block_hash
            tx_extrinsic_id = res.extrinsic_id
            tx_result = (
                f"success={res.success} block_hash={res.block_hash} "
                f"extrinsic_id={res.extrinsic_id} msg={res.message}"
            )

    payload = {
        "mode": "subtensor",
        "network": network,
        "netuid": netuid,
        "validator_hotkey": validator.hotkey_ss58,
        "dry_run": dry_run,
        "set_weights_success": tx_success,
        "set_weights_block_hash": tx_block_hash,
        "set_weights_extrinsic_id": tx_extrinsic_id,
        "set_weights_result": tx_result,
        "set_weights_payload": {"uids": uids, "weights": weights},
        "epoch": ep_tel.model_dump(),
    }
    telemetry_out.parent.mkdir(parents=True, exist_ok=True)
    telemetry_out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload


def print_summary_table(summary: dict[str, Any]) -> None:
    """Pretty-print epoch proxy results and EMA weight convergence with Rich."""
    table = Table(title="RTLForge Multi-Epoch Verification & Anti-Gaming Summary")
    table.add_column("Epoch", justify="right")
    table.add_column("Family")
    table.add_column("UID", justify="right")
    table.add_column("Solver")
    table.add_column("Pass")
    table.add_column("Gates", justify="right")
    table.add_column("Depth", justify="right")
    table.add_column("Proxy cost", justify="right")
    table.add_column("Dup?")
    table.add_column("Epoch Wt", justify="right")
    table.add_column("EMA Wt", justify="right")

    for ep in summary["epochs"]:
        for sub in ep["submissions"]:
            ver = sub["verification"]
            status = "PASS" if ver["passed"] else f"FAIL({ver['stage_failed']})"
            table.add_row(
                str(ep["epoch"]),
                ep["family"],
                str(sub["uid"]),
                sub["solver_name"],
                status,
                str(ver["gate_count"] if ver["gate_count"] is not None else "-"),
                str(ver["logic_depth"] if ver["logic_depth"] is not None else "-"),
                f"{ver['ppa_cost']:.1f}" if ver["ppa_cost"] is not None else "-",
                "shared" if sub["is_duplicate"] else "no",
                f"{sub['normalized_weight']:.4f}",
                f"{sub['ema_weight']:.4f}",
            )
    console.print(table)
    console.print("Final EMA weights:", summary["final_ema_weights"])


cli = typer.Typer(add_completion=False, help="Run the RTLForge Bittensor 11 validator.")


@cli.command()
def run(
    mode: str = typer.Option("local", help="Execution mode: 'local' or 'subtensor'."),
    network: str = typer.Option("test", help="Subtensor network (local/test/finney or ws:// URL)."),
    netuid: int = typer.Option(1, help="Target subnet netuid for subtensor mode."),
    epochs: int = typer.Option(4, help="Number of epochs to execute in local mode."),
    wallet_name: str = typer.Option("validator", help="Bittensor wallet name for subtensor mode."),
    wallet_hotkey: str = typer.Option(
        "default", help="Bittensor wallet hotkey for subtensor mode."
    ),
    wallet_path: str | None = typer.Option(None, help="Optional Bittensor wallet directory."),
    dry_run: bool = typer.Option(
        True, help="Skip on-chain SetWeights submission in subtensor mode."
    ),
    telemetry_out: Annotated[Path, typer.Option(help="Output JSON telemetry file.")] = Path(
        "artifacts/demo_telemetry.json"
    ),
) -> None:
    """Execute RTLForge validation in local or subtensor mode."""
    if mode == "local":
        summary = run_local_multi_epoch(num_epochs=epochs, telemetry_out=telemetry_out)
        print_summary_table(summary)
    elif mode == "subtensor":
        summary = run_subtensor_epoch(
            network=network,
            netuid=netuid,
            wallet_name=wallet_name,
            wallet_hotkey=wallet_hotkey,
            wallet_path=wallet_path,
            dry_run=dry_run,
            telemetry_out=telemetry_out,
        )
        console.print_json(data=summary)
    else:
        raise typer.BadParameter("mode must be 'local' or 'subtensor'")


def main() -> None:
    cli()


if __name__ == "__main__":
    main()
