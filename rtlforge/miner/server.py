"""Bittensor 11 native FastAPI miner server authenticated with btauth/1."""

from __future__ import annotations

import time
from typing import Any

import bittensor as bt
import typer
import uvicorn
from bittensor import http_auth
from fastapi import FastAPI, HTTPException, Request

from rtlforge.auth import (
    UnauthorizedHotkeyError,
    make_dev_keypair,
    resolve_hotkey_ss58,
    verify_btauth_request,
)
from rtlforge.miner.solvers import (
    AdversarialSolver,
    BaselineSolver,
    BaseSolver,
    EvolutionarySolver,
    LLMSolver,
    OptimizedSolver,
)
from rtlforge.protocol import SolveRequest, SolveResponse


def build_solver(solver_kind: str) -> BaseSolver:
    """Instantiate a named RTLForge miner solver."""
    kind = solver_kind.strip().lower()
    if kind == "baseline":
        return BaselineSolver()
    if kind == "optimized":
        return OptimizedSolver()
    if kind == "evolutionary":
        return EvolutionarySolver()
    if kind == "adversarial_plagiarism":
        return AdversarialSolver(mode="plagiarism", copy_source=OptimizedSolver())
    if kind == "adversarial_plagiarism_baseline":
        return AdversarialSolver(mode="plagiarism", copy_source=BaselineSolver())
    if kind == "adversarial_injection":
        return AdversarialSolver(mode="system_injection")
    if kind == "adversarial_zero":
        return AdversarialSolver(mode="hardcoded_zero")
    if kind == "adversarial_cycle":
        return AdversarialSolver(mode="cycle", copy_source=OptimizedSolver())
    if kind == "llm":
        return LLMSolver()
    raise ValueError(f"Unknown solver kind: {solver_kind!r}")


def create_miner_app(
    *,
    miner_hotkey_ss58: str,
    solver: BaseSolver,
    allowed_validator_hotkeys: set[str] | None = None,
    nonce_store: http_auth.InMemoryNonceStore | None = None,
    expected_crypto_type: int = bt.CRYPTO_SR25519,
) -> FastAPI:
    """Create a Bittensor 11 FastAPI miner service enforcing btauth/1 on /solve."""
    store = nonce_store if nonce_store is not None else http_auth.InMemoryNonceStore()
    app = FastAPI(title="RTLForge Miner", version="0.1.0")
    app.state.miner_hotkey_ss58 = miner_hotkey_ss58
    app.state.solver = solver
    app.state.nonce_store = store

    @app.get("/health")
    async def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "hotkey": miner_hotkey_ss58,
            "solver": solver.name,
            "auth_protocol": http_auth.VERSION,
        }

    @app.post("/solve", response_model=SolveResponse)
    async def solve(request: Request) -> SolveResponse:
        raw_body = await request.body()
        req_target = request.url.path
        if request.url.query:
            req_target = f"{req_target}?{request.url.query}"

        try:
            verify_btauth_request(
                headers=request.headers,
                body=raw_body,
                method=request.method,
                path=req_target,
                self_hotkey_ss58=miner_hotkey_ss58,
                nonce_store=store,
                allowed_hotkeys=allowed_validator_hotkeys,
                expected_crypto_type=expected_crypto_type,
            )
        except http_auth.AuthError as exc:
            raise HTTPException(
                status_code=401,
                detail=f"btauth/1 authentication failed ({type(exc).__name__}): {exc}",
            ) from exc
        except UnauthorizedHotkeyError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

        try:
            payload = SolveRequest.model_validate_json(raw_body)
        except Exception as exc:
            raise HTTPException(status_code=422, detail=f"Invalid SolveRequest payload: {exc}") from exc

        t0 = time.perf_counter()
        rtl_code = solver.solve(payload.challenge)
        gen_ms = (time.perf_counter() - t0) * 1000.0

        return SolveResponse(
            challenge_id=payload.challenge.challenge_id,
            miner_hotkey=miner_hotkey_ss58,
            solver_name=solver.name,
            rtl_code=rtl_code,
            generation_time_ms=round(gen_ms, 3),
        )

    return app


cli = typer.Typer(add_completion=False, help="Run an RTLForge Bittensor 11 FastAPI miner.")


@cli.command()
def serve(
    host: str = typer.Option("127.0.0.1", help="Bind host."),
    port: int = typer.Option(8091, help="Bind port."),
    solver: str = typer.Option(
        "optimized",
        help="Solver strategy: evolutionary | optimized | baseline | adversarial_plagiarism | adversarial_injection | adversarial_zero | adversarial_cycle | llm",
    ),
    wallet_name: str | None = typer.Option(None, help="Bittensor wallet name (omit to use --dev-uri)."),
    wallet_hotkey: str = typer.Option("default", help="Bittensor wallet hotkey name."),
    wallet_path: str | None = typer.Option(None, help="Optional Bittensor wallet directory."),
    dev_uri: str = typer.Option("//RTLForgeMiner", help="In-memory dev keypair URI when no wallet is set."),
) -> None:
    """Start the FastAPI miner server."""
    if wallet_name:
        kwargs: dict[str, Any] = {"name": wallet_name, "hotkey": wallet_hotkey}
        if wallet_path:
            kwargs["path"] = wallet_path
        signer: Any = bt.Wallet(**kwargs)
    else:
        signer = make_dev_keypair(dev_uri)

    hotkey_ss58 = resolve_hotkey_ss58(signer)
    app = create_miner_app(miner_hotkey_ss58=hotkey_ss58, solver=build_solver(solver))
    uvicorn.run(app, host=host, port=port, log_level="warning")


def main() -> None:
    cli()


if __name__ == "__main__":
    main()
