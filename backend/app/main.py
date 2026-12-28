from collections.abc import Awaitable, Callable
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

from app.core.database import ROOT, database_ready, schema_heads

app = FastAPI(title="JobFinder AI", docs_url=None, redoc_url=None)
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
    if request.method not in {"GET", "HEAD"}:
        content_type = request.headers.get("content-type", "").split(";")[0]
        if (
            not origins
            or request.headers.get("x-jobfinder-request") != "1"
            or content_type != "application/json"
        ):
            return error(403, "invalid_request", "Expected a same-origin JSON request.")
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.exception_handler(HTTPException)
async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
    return error(exc.status_code, "http_error", str(exc.detail))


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
