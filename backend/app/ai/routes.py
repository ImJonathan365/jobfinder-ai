from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select

from app.ai.assessment import RUBRIC, EvaluationInput
from app.ai.bridge import MODEL
from app.ai.models import PROMPT, Evaluation
from app.ai.service import cached_id, inputs
from app.core.database import Database
from app.core.validation import Input
from app.jobs.models import Job
from app.profile.models import Profile

router = APIRouter(prefix="/api/v1", tags=["assessments"])


class Preview(BaseModel):
    cached: bool
    input_hash: str
    data: EvaluationInput


class Start(Input):
    consent: bool
    input_hash: str = Field(pattern="^[0-9a-f]{64}$")
    refresh: bool = False

    @field_validator("consent")
    @classmethod
    def require_consent(cls, consent: bool) -> bool:
        if not consent:
            raise ValueError("Review and confirm the assessment input first.")
        return consent


class View(BaseModel):
    id: UUID
    job_id: int
    job_content_revision: int
    profile_revision_id: int
    provider: str
    model: str
    prompt_version: str
    rubric_version: str
    status: str
    score: int | None
    result: dict | None
    error_code: str | None
    started_at: datetime
    finished_at: datetime | None
    stale: bool = False
    cached: bool = False


def view(db: Database, row: Evaluation) -> View:
    item = View.model_validate(row, from_attributes=True)
    item.stale = (
        db.get_one(Job, row.job_id).content_revision != row.job_content_revision
        or db.get_one(Profile, 1).current_revision_id != row.profile_revision_id
        or (row.model, row.prompt_version, row.rubric_version) != (MODEL, PROMPT, RUBRIC)
    )
    return item


@router.get("/jobs/{job_id}/evaluation-input")
def preview(job_id: int, db: Database) -> Preview:
    data, digest, _, _ = inputs(db, job_id)
    return Preview(input_hash=digest, data=data, cached=cached_id(db, job_id, digest) is not None)


@router.get("/jobs/{job_id}/evaluations")
def history(job_id: int, db: Database, limit: int = Query(10, ge=1, le=25),
            offset: int = Query(0, ge=0)) -> list[View]:
    if db.get(Job, job_id) is None:
        raise HTTPException(404, "Job not found.")
    rows = db.scalars(select(Evaluation).where(Evaluation.job_id == job_id)
                      .order_by(Evaluation.started_at.desc()).offset(offset).limit(limit))
    return [view(db, row) for row in rows]


@router.get("/evaluations/{identifier}")
def get(identifier: UUID, db: Database) -> View:
    row = db.get(Evaluation, identifier)
    if not row:
        raise HTTPException(404, "Assessment not found.")
    return view(db, row)


@router.post("/jobs/{job_id}/evaluations", status_code=202, responses={200: {"model": View}})
def start(job_id: int, body: Start, request: Request, response: Response, db: Database) -> View:
    identifier, cached = request.app.state.evaluator.start(job_id, body.input_hash, body.refresh)
    if cached:
        response.status_code = 200
    item = get(identifier, db)
    item.cached = cached
    return item


@router.post("/evaluations/{identifier}/cancel")
def cancel(identifier: UUID, request: Request, db: Database) -> View:
    request.app.state.evaluator.cancel(identifier)
    return get(identifier, db)
