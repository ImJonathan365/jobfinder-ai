from datetime import UTC, date, datetime
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import func, or_, select

from app.applications.models import Application, Event
from app.core.database import Database
from app.core.validation import Input
from app.jobs.models import Employer, Job
from app.resumes.models import Resume

router = APIRouter(prefix="/api/v1", tags=["applications"])

Status = Literal[
    "pending_review", "ready", "submitted", "interview", "offer",
    "rejected", "withdrawn", "unknown", "failed",
]


class Update(Input):
    version: int = Field(ge=0)
    status: Status
    status_on: date
    submitted_on: date | None
    notes: str = Field(max_length=4000)
    resume_id: UUID | None

    @field_validator("status_on", "submitted_on", mode="before")
    @classmethod
    def calendar_date(cls, value: object):
        if value is None:
            return None
        if isinstance(value, str) and len(value) == 10:
            try:
                parsed = date.fromisoformat(value)
                if parsed.isoformat() == value:
                    return parsed
            except ValueError:
                pass
        raise ValueError("Use a valid date in YYYY-MM-DD format.")

    @field_validator("resume_id", mode="before")
    @classmethod
    def resume_uuid(cls, value: object):
        if isinstance(value, str):
            return UUID(value)
        return value

    @model_validator(mode="after")
    def chronology(self) -> "Update":
        if self.status_on > datetime.now(ZoneInfo("America/Costa_Rica")).date():
            raise ValueError("The status date cannot be in the future.")
        if self.submitted_on and self.submitted_on > self.status_on:
            raise ValueError("The status date cannot precede submission.")
        if self.status == "submitted" and not self.submitted_on:
            raise ValueError("Provide the date you submitted this application.")
        if self.status in ("pending_review", "ready") and self.submitted_on:
            raise ValueError("Clear the submission date for a pre-submission status.")
        return self


class Record(BaseModel):
    id: int
    version: int
    status: Status
    status_on: date
    submitted_on: date | None
    notes: str
    resume_id: UUID | None


class Current(Record):
    job_id: int
    mode: Literal["manual"]
    updated_at: datetime


class Activity(Record):
    application_id: int
    action: str
    actor: Literal["user"]
    created_at: datetime


class Summary(BaseModel):
    id: int
    job_id: int
    title: str
    employer: str
    version: int
    status: Status
    status_on: date
    submitted_on: date | None
    updated_at: datetime


class Page(BaseModel):
    items: list[Summary]
    total: int
    offset: int
    limit: int


@router.get("/applications")
def applications(db: Database, status: Status | None = None, q: str = Query("", max_length=300),
                 limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)) -> Page:
    query = select(
        Application.id, Application.job_id, Job.title, Employer.display_name.label("employer"),
        Application.version, Application.status, Application.status_on,
        Application.submitted_on, Application.updated_at,
    ).select_from(Application).join(Job).join(Employer)
    if status:
        query = query.where(Application.status == status)
    if q.strip():
        query = query.where(or_(Job.title.icontains(q.strip(), autoescape=True),
                                Employer.display_name.icontains(q.strip(), autoescape=True)))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.execute(query.order_by(Application.updated_at.desc(), Application.id.desc())
                      .offset(offset).limit(limit)).mappings()
    return Page(items=list(rows), total=total, offset=offset, limit=limit)


@router.get("/jobs/{job_id}/application")
def current(job_id: int, db: Database) -> Current | None:
    if db.get(Job, job_id) is None:
        raise HTTPException(404, "Job not found.")
    row = db.scalar(select(Application).where(Application.job_id == job_id))
    return Current.model_validate(row, from_attributes=True) if row else None


def record(db: Database, job_id: int, row: Application | None, values: dict) -> Application:
    now = datetime.now(UTC)
    if not row:
        row = Application(job_id=job_id)
        db.add(row)
        action = "created"
    else:
        action = "status_changed" if row.status != values["status"] else "edited"
    for key, value in values.items():
        setattr(row, key, value)
    row.version = (row.version or 0) + 1
    row.updated_at = now
    db.flush()
    db.add(Event(application_id=row.id, version=row.version, action=action, created_at=now, **values))
    return row


@router.put("/jobs/{job_id}/application", responses={201: {"model": Current}})
def save(job_id: int, body: Update, db: Database, response: Response) -> Current:
    with db.begin():
        # Lock the job even on first use, when there is no application to lock.
        if not db.get(Job, job_id, with_for_update=True):
            raise HTTPException(404, "Job not found.")
        row = db.scalar(select(Application).where(Application.job_id == job_id))
        values = body.model_dump(exclude={"version"})
        if row and all(getattr(row, key) == value for key, value in values.items()):
            return Current.model_validate(row, from_attributes=True)
        if body.version != (row.version if row else 0):
            raise HTTPException(409, "The application changed. Reload it before editing again.")
        if body.resume_id:
            resume = db.get(Resume, body.resume_id)
            if not resume or resume.job_id != job_id or resume.status != "succeeded":
                raise HTTPException(422, "Choose a rendered CV for this job.")
        if not row:
            response.status_code = 201
        row = record(db, job_id, row, values)
        return Current.model_validate(row, from_attributes=True)


@router.get("/applications/{identifier}/events")
def history(identifier: int, db: Database, limit: int = Query(20, ge=1, le=100),
            offset: int = Query(0, ge=0)) -> list[Activity]:
    if not db.get(Application, identifier):
        raise HTTPException(404, "Application not found.")
    events = db.scalars(select(Event).where(Event.application_id == identifier)
                        .order_by(Event.version.desc()).offset(offset).limit(limit))
    return [Activity.model_validate(row, from_attributes=True) for row in events]
