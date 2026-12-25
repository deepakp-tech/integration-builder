"""REST API per docs/api.md (polling; no SSE in the MVP). Serve with
``uvicorn --factory app.api:app_factory``.

Long stages run as background tasks after the response, so ``POST /jobs`` answers ``INGESTING``
and ``POST /approvals/plan`` answers ``TESTING``; clients poll ``GET /jobs/{id}``.
"""

import json
import logging
import os
from pathlib import Path
from typing import Any, Literal

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from app.auth import COOKIE, SESSION_SECONDS, Account, Auth, TooManyAttempts
from app.orchestrator import (
    BACKUP_PROFILES,
    DEFAULT_TENANT,
    Deps,
    NotFound,
    Orchestrator,
    OrchestratorError,
    recording_vendor_client,
)
from app.states import IllegalTransition, JobState
from app.store import connect, init_db
from app.tokens import TokenStore
from app.ui import UI_DIR, mount_ui

log = logging.getLogger("app.api")


class CreateJob(BaseModel):
    app_name: str = Field(min_length=1)
    docs_url: str | None = None
    sample: bool = False


class SignIn(BaseModel):
    email: str = Field(max_length=200)
    password: str = Field(max_length=200)


class DemoSignIn(BaseModel):
    account: str


class TokenIn(BaseModel):
    token: str


class PlanDecision(BaseModel):
    decision: Literal["approve", "reject"]
    content_hash: str
    reason: str | None = None


class ResultsDecision(BaseModel):
    decision: Literal["approve", "reject"]
    content_hash: str
    expected_count: dict[str, Any] | None = None
    acknowledgment: str | None = None


def _error(status: int, code: str, message: str, details: dict[str, Any] | None = None):
    body = {"error": {"code": code, "message": message, "details": details or {}}}
    return JSONResponse(status_code=status, content=body)


class _SignedOut(Exception):
    pass


class _AdminsOnly(Exception):
    pass


def create_app(orch: Orchestrator, ui_dir: Path | None = None, auth: Auth | None = None) -> FastAPI:
    """``auth=None`` turns sign-in off, for tests of a single customer. ``app_factory`` always
    passes it."""
    app = FastAPI(title="AI Integration Builder")

    def tenant(request: Request) -> str | None:
        """Runs before every job route: the caller must be signed in as an admin, and a job in the
        path must belong to the caller's customer. Another customer's job looks like one that never
        was."""
        if auth is None:
            return None
        account = auth.account(request.cookies.get(COOKIE))
        if account is None:
            raise _SignedOut
        if account.role != "admin":
            raise _AdminsOnly
        job_id = request.path_params.get("job_id")
        if job_id is not None and orch.tenant_of(job_id) != account.tenant_id:
            raise NotFound("We couldn't find that build.")
        return account.tenant_id

    api = APIRouter(prefix="/api", dependencies=[Depends(tenant)])
    public = APIRouter(prefix="/api")

    @app.exception_handler(_SignedOut)
    async def _signed_out(_: Request, e: _SignedOut):
        return _error(401, "signed_out", "Sign in to continue.")

    @app.exception_handler(_AdminsOnly)
    async def _admins_only(_: Request, e: _AdminsOnly):
        return _error(403, "admins_only", "Only an IT admin can see or change app connections.")

    @public.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    def _public(account: Account) -> dict[str, Any]:
        return {**account.public(), "demo_access": auth is not None and auth.demo}

    @public.get("/session")
    def session(request: Request) -> Response:
        account = auth.account(request.cookies.get(COOKIE)) if auth else None
        if account is None:
            demo = {"demo_access": auth is not None and auth.demo}
            return _error(401, "signed_out", "Sign in to continue.", demo)
        return JSONResponse(_public(account))

    @public.post("/session")
    def sign_in(body: SignIn, request: Request) -> Response:
        try:
            found: tuple[str, Account] | None = (
                auth.sign_in(body.email, body.password) if auth else None
            )
        except TooManyAttempts:
            return _error(429, "too_many_attempts", "Too many attempts. Try again in 5 minutes.")
        if found is None:
            return _error(401, "wrong_details", "That email and password don't match.")
        return _start_session(request, *found)

    @public.post("/session/demo")
    def demo_sign_in(body: DemoSignIn, request: Request) -> Response:
        found = auth.demo_sign_in(body.account) if auth else None
        if found is None:
            raise NotFound("That demo isn't available.")
        return _start_session(request, *found)

    def _start_session(request: Request, value: str, account: Account) -> Response:
        https = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
        response = JSONResponse(_public(account))
        response.set_cookie(
            COOKIE, value, max_age=SESSION_SECONDS, httponly=True, samesite="lax", secure=https
        )
        return response

    @public.post("/session/end")
    def sign_out(request: Request) -> Response:
        if auth:
            auth.sign_out(request.cookies.get(COOKIE))
        response = JSONResponse({"status": "signed_out"})
        response.delete_cookie(COOKIE)
        return response

    @app.exception_handler(OrchestratorError)
    async def _orch_error(_: Request, e: OrchestratorError):
        return _error(e.status, e.code, e.message, e.details)

    @app.exception_handler(IllegalTransition)
    async def _transition_error(_: Request, e: IllegalTransition):
        return _error(
            409,
            "invalid_transition",
            "That action isn't possible at this point.",
            {"from": e.current.value, "to": e.target.value},
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, e: RequestValidationError):
        # Field locations and messages only: never echo the submitted input (it may be a token).
        fields = [{"loc": list(err["loc"]), "msg": err["msg"]} for err in e.errors()]
        return _error(
            422, "validation_error", "Some details are missing or invalid.", {"fields": fields}
        )

    @app.exception_handler(Exception)
    async def _internal(_: Request, e: Exception):
        log.error(json.dumps({"event": "internal_error", "error": type(e).__name__}))
        return _error(500, "internal", "Something went wrong on our side.")

    @api.post("/jobs", status_code=201)
    def create_job(
        body: CreateJob, tasks: BackgroundTasks, owner: str | None = Depends(tenant)
    ) -> dict[str, Any]:
        if body.sample and not (auth and auth.demo):
            raise NotFound("The sample run isn't available.")
        job_id = orch.create_job(
            body.app_name, body.docs_url, owner or DEFAULT_TENANT, sample=body.sample
        )
        tasks.add_task(orch.build, job_id)
        return orch.get_job(job_id)

    @api.get("/jobs")
    def list_jobs(limit: int = 50, owner: str | None = Depends(tenant)) -> dict[str, Any]:
        return {"jobs": orch.list_jobs(limit, owner)}

    @api.get("/jobs/{job_id}")
    def get_job(job_id: str) -> dict[str, Any]:
        return orch.get_job(job_id)

    @api.post("/jobs/{job_id}/token")
    def submit_token(job_id: str, body: TokenIn, tasks: BackgroundTasks) -> dict[str, Any]:
        return {"token_status": orch.submit_token(job_id, body.token, spawn=tasks.add_task)}

    @api.post("/jobs/{job_id}/connection-test")
    def connection_test(job_id: str) -> dict[str, Any]:
        return orch.connection_test(job_id)

    @api.post("/jobs/{job_id}/safety-demo")
    def safety_demo(job_id: str) -> dict[str, Any]:
        return orch.safety_demo(job_id)

    @api.get("/jobs/{job_id}/plan")
    def plan(job_id: str) -> dict[str, Any]:
        return orch.plan(job_id)

    @api.post("/jobs/{job_id}/approvals/plan")
    def approve_plan(job_id: str, body: PlanDecision, tasks: BackgroundTasks) -> dict[str, Any]:
        out = orch.approve_plan(job_id, body.decision, body.content_hash, body.reason)
        if out["job_state"] == JobState.TESTING:
            tasks.add_task(orch.run_test, job_id)
        return out

    @api.get("/jobs/{job_id}/results")
    def results(job_id: str) -> dict[str, Any]:
        return orch.results(job_id)

    @api.post("/jobs/{job_id}/approvals/results")
    def approve_results(job_id: str, body: ResultsDecision) -> dict[str, Any]:
        return orch.approve_results(
            job_id, body.decision, body.content_hash, body.expected_count, body.acknowledgment
        )

    @api.get("/jobs/{job_id}/detail")
    def detail(job_id: str) -> dict[str, Any]:
        return orch.detail(job_id)

    @api.get("/jobs/{job_id}/trace")
    def trace(job_id: str) -> Response:
        body = orch.trace(job_id)
        return Response(
            content=json.dumps(body, indent=2),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="trace-{job_id}.json"'},
        )

    app.include_router(public)
    app.include_router(api)
    if ui_dir is not None:
        mount_ui(app, ui_dir)
    return app


def app_factory() -> FastAPI:
    """Production wiring from the environment: SQLite at DATABASE_URL, live recorded test runs."""
    data_dir = Path(os.environ.get("DATA_DIR", "./data"))
    conn = connect(os.environ.get("DATABASE_URL") or f"sqlite:///{data_dir / 'app.db'}")
    init_db(conn)
    deps = Deps(
        docs_client=httpx.Client(timeout=20.0),
        vendor_client=recording_vendor_client,
        data_dir=data_dir,
        backup_profiles=BACKUP_PROFILES,
        model_retries=1,
    )
    return create_app(Orchestrator(conn, deps, TokenStore()), ui_dir=UI_DIR, auth=Auth.from_env())
