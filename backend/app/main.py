from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException
from starlette.concurrency import run_in_threadpool

from app.ai.batches import Batches, router as batches
from app.ai.codex import CodexProvider, ProviderStatus
from app.ai.routes import router as assessments
from app.ai.service import Evaluator
from app.applications.routes import router as applications
from app.applications.submissions import recover, router as submissions
from app.core.database import ROOT, database_ready, schema_heads
from app.jobs.routes import router as jobs
from app.profile.routes import router as profile
from app.resumes.routes import router as resumes
from app.search.routes import router as search
from app.search.service import SearchManager
from app.sources.routes import router as sources


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    manager = SearchManager()
    app.state.search = manager
    app.state.evaluator = Evaluator()
    app.state.batches = Batches(app.state.evaluator)
    await run_in_threadpool(app.state.evaluator.recover)
    await run_in_threadpool(recover)
    await run_in_threadpool(manager.start)
    try:
        yield
    finally:
        await run_in_threadpool(manager.close)
        await run_in_threadpool(app.state.evaluator.close)


app = FastAPI(title="JobFinder AI", docs_url=None, redoc_url=None, lifespan=lifespan)
app.include_router(profile)
app.include_router(jobs)
app.include_router(assessments)
app.include_router(batches)
app.include_router(resumes)
app.include_router(applications)
app.include_router(submissions)
app.include_router(sources)
app.include_router(search)
expected_heads = schema_heads()
static = ROOT / "static"


def error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        {"error": {"code": code, "message": message, "details": {}}},
        status_code=status,
    )


@app.middleware("http")
async def local_requests(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    host = request.headers.get("host")
    if host not in {"127.0.0.1:8000", "localhost:8000"}:
        return error(400, "invalid_host", "Use the local application address.")
    origins = request.headers.getlist("origin")
    if origins and origins != [f"http://{host}"]:
        return error(403, "invalid_origin", "Cross-origin requests are disabled.")
    if "\x00" in request.url.query or "%00" in request.url.query:
        return error(422, "invalid_query", "Invalid query text.")
    if request.method not in {"GET", "HEAD"}:
        content_type = request.headers.get("content-type", "").split(";")[0]
        if (
            not origins
            or request.headers.get("x-jobfinder-request") != "1"
            or content_type != "application/json"
        ):
            return error(403, "invalid_request", "Expected a same-origin JSON request.")
        size = request.headers.get("content-length", "")
        if not size.isdecimal() or len(size) > 7 or int(size) > 2_000_000:
            return error(413, "invalid_size", "Provide a JSON body up to 2 MB.")
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    ancestors = "'self'" if response.headers.get("content-type") == "application/pdf" else "'none'"
    response.headers["Content-Security-Policy"] = (
        f"default-src 'self'; frame-ancestors {ancestors}; base-uri 'none'; object-src 'none'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.exception_handler(HTTPException)
async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
    codes = {400: "invalid_choice", 404: "not_found", 409: "conflict",
             429: "rate_limited", 503: "unavailable"}
    if exc.status_code == 409 and request.url.path == "/api/v1/profile":
        return error(409, "version_conflict", str(exc.detail))
    return error(exc.status_code, codes.get(exc.status_code, "http_error"), str(exc.detail))


@app.exception_handler(RequestValidationError)
async def invalid_input(request: Request, exc: RequestValidationError) -> JSONResponse:
    issue = exc.errors()[0]
    path = ".".join(map(str, issue["loc"][1:])) or "request"
    reason = issue["msg"] if issue["type"] != "json_invalid" else "Invalid JSON"
    return error(422, "validation_error", f"{path} — {reason}")


@app.exception_handler(SQLAlchemyError)
async def database_error(request: Request, exc: SQLAlchemyError) -> JSONResponse:
    return error(503, "database_error", "Database operation failed. Check system status.")


@app.get("/api/v1/ai/status", tags=["ai"])
async def ai_status() -> ProviderStatus:
    return CodexProvider().health()


@app.get("/health/live")
async def live() -> dict[str, Literal["ok"]]:
    return {"status": "ok"}


@app.get(
    "/health/ready",
    response_model=dict[str, Literal["ready"]],
    responses={503: {"description": "Database or schema unavailable"}},
)
def ready() -> dict[str, Literal["ready"]] | JSONResponse:
    if not database_ready(expected_heads):
        return error(503, "not_ready", "Database or schema unavailable.")
    return {"status": "ready"}


app.mount("/assets", StaticFiles(directory=static / "assets"), name="assets")


@app.get("/{path:path}", include_in_schema=False)
async def spa(path: str) -> Response:
    if path.split("/", 1)[0] in {"api", "health", "artifacts", "assets"} or "." in path:
        return error(404, "not_found", "Resource not found.")
    return FileResponse(static / "index.html")
