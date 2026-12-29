from datetime import datetime, time
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.core.database import Database
from app.core.validation import Input
from app.search.models import SearchRun, Settings
from app.search.service import METRICS, SearchManager

router = APIRouter(prefix="/api/v1", tags=["discovery"])


class ScheduleUpdate(Input):
    schedule_enabled: bool | None = None
    daily_time: str | None = Field(default=None, pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
    run_timeout_seconds: int | None = Field(default=None, ge=30, le=3600)


class Schedule(BaseModel):
    schedule_enabled: bool
    daily_time: str
    timezone: str
    run_timeout_seconds: int
    next_run: datetime | None


def schedule(settings: Settings, manager: SearchManager) -> Schedule:
    job = manager.scheduler.get_job("daily")
    return Schedule(
        schedule_enabled=settings.schedule_enabled, daily_time=settings.daily_time.strftime("%H:%M"),
        timezone=settings.timezone, run_timeout_seconds=settings.run_timeout_seconds,
        next_run=job.next_run_time if job else None,
    )


@router.get("/settings")
def settings(request: Request, db: Database) -> Schedule:
    return schedule(db.get_one(Settings, 1), request.app.state.search)


@router.patch("/settings")
def configure(body: ScheduleUpdate, request: Request, db: Database) -> Schedule:
    manager: SearchManager = request.app.state.search
    with manager.lock:
        with db.begin():
            row = db.get_one(Settings, 1, with_for_update=True)
            if body.schedule_enabled is not None:
                row.schedule_enabled = body.schedule_enabled
            if body.daily_time is not None:
                row.daily_time = time.fromisoformat(body.daily_time)
            if body.run_timeout_seconds is not None:
                row.run_timeout_seconds = body.run_timeout_seconds
        manager.configure(row)
        return schedule(row, manager)


class Result(BaseModel):
    source_id: int
    employer: str
    board_token: str
    connector_type: str
    status: str
    counts: dict[str, int]
    error_code: str | None


class Run(BaseModel):
    id: UUID
    trigger: str
    status: str
    phase: str
    started_at: datetime
    finished_at: datetime | None
    cancel_requested: bool
    source_results: list[Result]
    counts: dict[str, int]
    error_code: str | None


class History(BaseModel):
    items: list[Run]
    total: int
    limit: int
    offset: int


def describe(run: SearchRun) -> Run:
    boards = {board["id"]: board for board in run.config_snapshot["boards"]}
    results = [
        Result(
            source_id=row.source_id, employer=boards[row.source_id]["employer"],
            connector_type=boards[row.source_id].get("connector_type", "greenhouse"),
            board_token=boards[row.source_id]["token"], status=row.status,
            counts=row.counts, error_code=row.error_code,
        ) for row in run.source_results
    ]
    totals = {key: sum(r.counts[key] for r in results) for key in METRICS}
    totals["sources_total"] = len(results)
    totals["sources_finished"] = sum(r.status not in ("pending", "running") for r in results)
    return Run(
        id=run.id, phase=run.phase, status=run.status, trigger=run.trigger, counts=totals,
        started_at=run.started_at, finished_at=run.finished_at, error_code=run.error_code,
        cancel_requested=run.cancel_requested_at is not None, source_results=results,
    )


@router.get("/search-runs")
def history(
    db: Database, limit: int = Query(25, ge=1, le=100), offset: int = Query(0, ge=0),
) -> History:
    query = select(SearchRun).options(selectinload(SearchRun.source_results)).order_by(
        SearchRun.started_at.desc(), SearchRun.id.desc(),
    ).offset(offset).limit(limit)
    return History(
        total=db.scalar(select(func.count(SearchRun.id))), limit=limit, offset=offset,
        items=[describe(run) for run in db.scalars(query)],
    )


@router.get("/search-runs/{run_id}")
def get_run(run_id: UUID, db: Database) -> Run:
    run = db.get(SearchRun, run_id)
    if not run:
        raise HTTPException(404, "Search not found.")
    return describe(run)


@router.post("/search-runs", status_code=202)
def start(request: Request, db: Database) -> Run:
    return get_run(request.app.state.search.submit(), db)


@router.post("/search-runs/{run_id}/cancel", status_code=202)
def cancel(run_id: UUID, request: Request, db: Database) -> Run:
    request.app.state.search.cancel(run_id)
    return get_run(run_id, db)
