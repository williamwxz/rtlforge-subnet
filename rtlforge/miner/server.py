"""Bittensor 11 native FastAPI miner server authenticated with btauth/1."""

from __future__ import annotations

import asyncio
import secrets
import time
from contextlib import asynccontextmanager
from typing import Any

import bittensor as bt
import typer
import uvicorn
from bittensor import http_auth
from fastapi import FastAPI, HTTPException, Request, Response

from rtlforge.auth import (
    UnauthorizedHotkeyError,
    make_dev_keypair,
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
from rtlforge.sealed import (
    MAX_PHASE_S,
    MAX_REQUEST,
    MAX_RTL_BYTES,
    Opening,
    Reveal,
    Round,
    encode,
    seal,
    signed_reply,
)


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


class Nonces:
    """Single-event-loop btauth replay window. Reject overflow, never evict live entries."""

    def __init__(self, allowed=None):
        self.allowed = allowed
        self.seen = {}

    def check_and_store(self, hotkey_ss58, nonce_ns):
        if self.allowed is not None and hotkey_ss58 not in self.allowed:
            # Do not spend replay capacity on callers rejected by the allowlist.
            return True
        now = time.monotonic()
        while self.seen and next(iter(self.seen.values())) <= now:
            self.seen.pop(next(iter(self.seen)))
        k = hotkey_ss58, nonce_ns
        if k in self.seen or len(self.seen) >= 2048:
            return False
        self.seen[k] = now + 60
        return True


def create_miner_app(
    *, signer: Any, solver: BaseSolver, allowed_validator_hotkeys: set[str]
) -> FastAPI:
    """Serve one designated validator per miner process. No plaintext solve route."""
    key = bt.resolve_signer(signer, role="hotkey")
    miner = str(key.ss58_address)
    if len(allowed_validator_hotkeys) != 1:
        raise ValueError("configure one validator for this miner")
    allowed = set(allowed_validator_hotkeys)
    store = Nonces(allowed)
    pending = {}
    active = set()

    @asynccontextmanager
    async def lifespan(app):
        try:
            yield
        finally:
            pending.clear()
            for job in active:
                job.cancel()

    app = FastAPI(title="RTLForge Miner", lifespan=lifespan)

    @app.get("/health")
    async def health():
        return {
            "status": "ok",
            "hotkey": miner,
            "solver": solver.name,
            "auth_protocol": http_auth.VERSION,
        }

    async def read(request, model):
        if request.url.query:
            raise HTTPException(400)
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > MAX_REQUEST:
                raise HTTPException(413)
            body.extend(chunk)
        try:
            caller = verify_btauth_request(
                headers=request.headers,
                body=bytes(body),
                method="POST",
                path=request.url.path,
                self_hotkey_ss58=miner,
                nonce_store=store,
                allowed_hotkeys=allowed,
            )
        except http_auth.AuthError as exc:
            raise HTTPException(401, type(exc).__name__) from None
        except UnauthorizedHotkeyError:
            raise HTTPException(403) from None
        try:
            frame = model.model_validate_json(bytes(body))
            if body != encode(frame):
                raise ValueError
        except ValueError:
            raise HTTPException(422) from None
        return caller.hotkey_ss58, frame

    def reply(caller, frame, data):
        signature, body = signed_reply(key, caller, frame, data)
        return Response(
            body,
            media_type="application/json",
            headers={"X-RTLForge-Signature": signature, "Cache-Control": "no-store"},
        )

    @app.post("/commit")
    async def commit(request: Request):
        caller, r = await read(request, Round)
        now = time.time_ns()
        if not (now < r.commit_by < r.reveal_by <= now + (2 * MAX_PHASE_S + 2) * 10**9):
            raise HTTPException(408)
        if r.token in pending or active or len(pending) >= 128:
            raise HTTPException(409)
        # Reserve before yielding. Keep a tombstone after use or failure through expiry.
        pending[r.token] = None
        asyncio.get_running_loop().call_later((r.reveal_by - now) / 1e9, pending.pop, r.token, None)
        job = asyncio.create_task(
            asyncio.to_thread(solver.solve, r.challenge.model_copy(deep=True))
        )
        active.add(job)

        def finish(done):
            active.discard(done)
            if not done.cancelled():
                done.exception()

        job.add_done_callback(finish)
        try:
            rtl = await asyncio.wait_for(
                asyncio.shield(job), max(0, (r.commit_by - time.time_ns()) / 1e9)
            )
            if not rtl or len(rtl.encode()) > MAX_RTL_BYTES:
                raise ValueError
            opening = Opening(nonce=secrets.token_hex(32), rtl=rtl)
        except Exception:  # noqa: BLE001 - never propagate private solver errors
            raise HTTPException(503) from None
        if time.time_ns() >= r.commit_by or r.token not in pending:
            raise HTTPException(408)
        digest = seal(caller, miner, r, opening)
        pending[r.token] = (caller, r, digest.digest, opening)
        return reply(caller, r, digest)

    @app.post("/reveal")
    async def reveal(request: Request):
        caller, req = await read(request, Reveal)
        r = req.round
        record = pending.get(r.token)
        if not record or record[:3] != (caller, r, req.digest) or time.time_ns() >= r.reveal_by:
            raise HTTPException(409)
        pending[r.token] = None
        return reply(caller, req, record[3])

    return app


cli = typer.Typer(add_completion=False, help="Run an RTLForge Bittensor 11 FastAPI miner.")


@cli.command()
def serve(
    validator: str = typer.Option(..., help="Authorized validator SS58 address."),
    host: str = typer.Option("127.0.0.1", help="Bind host."),
    port: int = typer.Option(8091, help="Bind port."),
    solver: str = typer.Option(
        "optimized",
        help="Solver strategy: evolutionary | optimized | baseline | adversarial_plagiarism | adversarial_injection | adversarial_zero | adversarial_cycle | llm",
    ),
    wallet_name: str | None = typer.Option(
        None, help="Bittensor wallet name (omit to use --dev-uri)."
    ),
    wallet_hotkey: str = typer.Option("default", help="Bittensor wallet hotkey name."),
    wallet_path: str | None = typer.Option(None, help="Optional Bittensor wallet directory."),
    dev_uri: str | None = typer.Option(
        None, help="In-memory dev keypair URI when no wallet is set."
    ),
) -> None:
    """Start the FastAPI miner server."""
    if wallet_name:
        kwargs: dict[str, Any] = {"name": wallet_name, "hotkey": wallet_hotkey}
        if wallet_path:
            kwargs["path"] = wallet_path
        signer: Any = bt.Wallet(**kwargs)
    else:
        signer = make_dev_keypair(dev_uri)

    app = create_miner_app(
        signer=signer, solver=build_solver(solver), allowed_validator_hotkeys={validator}
    )
    uvicorn.run(app, host=host, port=port, log_level="warning")


def main() -> None:
    cli()


if __name__ == "__main__":
    main()
