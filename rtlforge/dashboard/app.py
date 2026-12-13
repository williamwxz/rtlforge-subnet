"""FastAPI server for the Live Interactive RTLForge Explorer Dashboard."""

from __future__ import annotations

import json
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any

import bittensor as bt
import typer
import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from rtlforge.auth import make_dev_keypair
from rtlforge.challenges import ALL_FAMILIES
from rtlforge.incentive import MovingAverageWeightTracker, ScoringConfig
from rtlforge.miner.solvers import (
    AdversarialSolver,
    BaselineSolver,
    EvolutionarySolver,
    OptimizedSolver,
)
from rtlforge.protocol import ChallengeFamily
from rtlforge.validator.validator import (
    MinerTarget,
    RTLForgeValidator,
    _BackgroundMinerServer,
)

STATIC_INDEX = Path(__file__).parent / "static" / "index.html"


class RunEpochRequest(BaseModel):
    family: ChallengeFamily | None = None
    seed: str | None = None


class DashboardState:
    """Thread-safe telemetry store + lazy live 4-miner btauth/1 cluster for live epochs."""

    def __init__(self, telemetry_path: Path) -> None:
        self.telemetry_path = telemetry_path
        self._lock = threading.Lock()
        self._servers: list[_BackgroundMinerServer] = []
        self._targets: list[MinerTarget] = []
        self._validator: RTLForgeValidator | None = None
        self.data: dict[str, Any] = self._load_initial()

    def _load_initial(self) -> dict[str, Any]:
        if self.telemetry_path.exists():
            return json.loads(self.telemetry_path.read_text(encoding="utf-8"))
        val_kp = make_dev_keypair("//RTLForgeValidator")
        val = RTLForgeValidator(signer=val_kp)
        return {
            "mode": "local",
            "auth_protocol": bt.http_auth.VERSION,
            "bittensor_version": bt.__version__,
            "validator_hotkey": val.hotkey_ss58,
            "miners": [],
            "final_ema_weights": {},
            "set_weights_payload": {"uids": [], "weights": []},
            "epochs": [],
        }

    def _ensure_cluster(self) -> tuple[RTLForgeValidator, list[MinerTarget]]:
        if self._validator is not None and self._targets:
            return self._validator, self._targets

        val_kp = make_dev_keypair("//RTLForgeValidator")
        validator = RTLForgeValidator(
            signer=val_kp,
            scoring_config=ScoringConfig(),
            http_timeout_s=25.0,
        )
        # Rehydrate EMA tracker from existing epochs so live epochs continue smoothly.
        tracker = MovingAverageWeightTracker(alpha=validator.scoring_config.ema_alpha)
        for ep in self.data.get("epochs", []):
            for sub in ep.get("submissions", []):
                uid = int(sub["uid"])
                prev = tracker.weights.get(uid, 0.0)
                tracker.weights[uid] = (
                    (1.0 - tracker.alpha) * prev + tracker.alpha * float(sub["normalized_weight"])
                )
        validator.weight_tracker = tracker

        allowed = {validator.hotkey_ss58}
        evol_solver = EvolutionarySolver(time_budget_s=3.0)
        opt_solver = OptimizedSolver()
        base_solver = BaselineSolver()
        adv_solver = AdversarialSolver(mode="cycle", copy_source=opt_solver)

        servers = [
            _BackgroundMinerServer(
                uid=0,
                dev_uri="//RTLForgeMinerEvol",
                solver=evol_solver,
                allowed_validator_hotkeys=allowed,
            ),
            _BackgroundMinerServer(
                uid=1,
                dev_uri="//RTLForgeMinerOpt",
                solver=opt_solver,
                allowed_validator_hotkeys=allowed,
            ),
            _BackgroundMinerServer(
                uid=2,
                dev_uri="//RTLForgeMinerBase",
                solver=base_solver,
                allowed_validator_hotkeys=allowed,
            ),
            _BackgroundMinerServer(
                uid=3,
                dev_uri="//RTLForgeMinerAdv",
                solver=adv_solver,
                allowed_validator_hotkeys=allowed,
            ),
        ]
        targets = [srv.start() for srv in servers]
        self._servers = servers
        self._targets = targets
        self._validator = validator
        self.data["validator_hotkey"] = validator.hotkey_ss58
        self.data["miners"] = [
            {"uid": t.uid, "hotkey": t.hotkey, "solver": t.label, "url": t.url} for t in targets
        ]
        return validator, targets

    def run_live_epoch(
        self,
        *,
        family: ChallengeFamily | None = None,
        seed: str | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            validator, targets = self._ensure_cluster()
            epochs = self.data.setdefault("epochs", [])
            next_epoch = (max(int(e["epoch"]) for e in epochs) + 1) if epochs else 0
            chosen_family = family or ALL_FAMILIES[next_epoch % len(ALL_FAMILIES)]
            chosen_seed = seed or f"0xrtlforge_live_{next_epoch}_{int(time.time())}"

            t0 = time.perf_counter()
            ep_tel = validator.run_epoch(
                epoch=next_epoch,
                seed=chosen_seed,
                targets=targets,
                family=chosen_family,
            )
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)

            ep_dict = ep_tel.model_dump()
            epochs.append(ep_dict)

            uids, final_weights = validator.weight_tracker.to_subtensor_payload()
            self.data["final_ema_weights"] = {
                str(u): round(w, 6) for u, w in zip(uids, final_weights)
            }
            self.data["set_weights_payload"] = {
                "uids": uids,
                "weights": [round(w, 6) for w in final_weights],
            }

            self.telemetry_path.parent.mkdir(parents=True, exist_ok=True)
            self.telemetry_path.write_text(json.dumps(self.data, indent=2) + "\n", encoding="utf-8")

            return {
                "epoch": ep_dict,
                "elapsed_ms": elapsed_ms,
                "final_ema_weights": self.data["final_ema_weights"],
                "set_weights_payload": self.data["set_weights_payload"],
                "total_epochs": len(epochs),
            }

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return self.data

    def close(self) -> None:
        with self._lock:
            for srv in self._servers:
                srv.stop()
            self._servers.clear()
            self._targets.clear()
            self._validator = None


def create_dashboard_app(
    telemetry_path: Path = Path("artifacts/demo_telemetry.json"),
) -> FastAPI:
    """Create the interactive RTLForge Explorer FastAPI app."""
    state = DashboardState(telemetry_path=telemetry_path)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        try:
            yield
        finally:
            state.close()

    app = FastAPI(title="RTLForge Explorer Dashboard", version="0.1.0", lifespan=lifespan)
    app.state.dashboard = state

    @app.get("/", response_class=HTMLResponse)
    async def index() -> HTMLResponse:
        if not STATIC_INDEX.exists():
            raise HTTPException(status_code=500, detail="Dashboard UI asset missing")
        return HTMLResponse(STATIC_INDEX.read_text(encoding="utf-8"))

    @app.get("/api/health")
    async def health() -> dict[str, Any]:
        snap = state.snapshot()
        return {
            "status": "ok",
            "epochs_loaded": len(snap.get("epochs", [])),
            "auth_protocol": snap.get("auth_protocol", bt.http_auth.VERSION),
            "bittensor_version": snap.get("bittensor_version", bt.__version__),
        }

    @app.get("/api/telemetry")
    async def get_telemetry() -> dict[str, Any]:
        return state.snapshot()

    @app.post("/api/run-epoch")
    async def post_run_epoch(req: RunEpochRequest | None = None) -> dict[str, Any]:
        payload = req or RunEpochRequest()
        return state.run_live_epoch(family=payload.family, seed=payload.seed)

    return app


cli = typer.Typer(add_completion=False, help="Launch the Live RTLForge Explorer Dashboard.")


@cli.command()
def serve(
    host: str = typer.Option("127.0.0.1", help="Bind host."),
    port: int = typer.Option(8080, help="Bind port."),
    telemetry: Annotated[
        Path, typer.Option(help="Path to telemetry JSON file.")
    ] = Path("artifacts/demo_telemetry.json"),
) -> None:
    """Start the interactive RTLForge Explorer UI."""
    app = create_dashboard_app(telemetry_path=telemetry)
    uvicorn.run(app, host=host, port=port, log_level="info")


def main() -> None:
    cli()


if __name__ == "__main__":
    main()
