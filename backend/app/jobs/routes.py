from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Response
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.ai.models import current_score
from app.applications.models import Application
from app.core.database import Database
from app.jobs.filters import AREAS, LEVELS, Area, Level, title_match
from app.jobs.models import Employer, Job, Listing, Source
from app.jobs.storage import store_listing
from app.jobs.schemas import (
    Availability, JobDetail, JobImport, JobList, JobSummary, ManualImport, Mode, Tracking, TrackingUpdate,
)

router = APIRouter(prefix="/api/v1/jobs", tags=["jobs"])

summaries = (
    select(
        Job.id, Job.title, Employer.display_name.label("employer"), Job.location,
        Job.work_mode, Job.tracking_status, Job.availability, Job.availability_checked_at, Job.first_seen_at,
        Job.last_seen_at, Listing.source_url, Source.connector_type.label("source"),
        current_score().label("score"),
        Application.status.label("application_status"),
    )
    .select_from(Job)
    .outerjoin(Application, Application.job_id == Job.id)
    .join(Employer, Job.employer_id == Employer.id)
    .join(Listing, Listing.id == select(func.min(Listing.id)).where(
        Listing.job_id == Job.id,
    ).correlate(Job).scalar_subquery())
    .join(Source, Listing.source_id == Source.id)
)


def detail(db: Session, job_id: int) -> JobDetail:
    query = summaries.add_columns(Job.description_text, Job.content_revision)
    row = db.execute(query.where(Job.id == job_id)).mappings().first()
    if not row:
        raise HTTPException(404, "Job not found.")
    links = db.execute(select(
        Source.connector_type.label("source"), Listing.source_url,
    ).join_from(Listing, Source).where(Listing.job_id == job_id).order_by(Listing.id))
    return JobDetail.model_validate({**row, "listings": list(links.mappings())})


@router.get("")
def list_jobs(
    db: Database, q: str = Query("", max_length=300),
    employer: str = Query("", max_length=300), location: str = Query("", max_length=300),
    work_mode: Mode | None = None, area: Area | None = None, level: Level | None = None,
    include_unknown: bool = True,
    tracking_status: Tracking | None = None, availability: Availability | None = None,
    source: Literal["manual", "greenhouse", "lever", "ashby"] | None = None,
    sort: Literal["newest", "oldest", "score"] = "newest",
    min_score: int | None = Query(None, ge=0, le=100),
    limit: int = Query(25, ge=1, le=100), offset: int = Query(0, ge=0),
) -> JobList:
    query = summaries
    if min_score is not None:
        query = query.where(current_score() >= min_score)
    if source:
        query = query.where(Job.id.in_(select(Listing.job_id).join(Source).where(
            Source.connector_type == source,
        )))
    if q.strip():
        query = query.where(or_(*(
            column.icontains(q.strip(), autoescape=True)
            for column in (Job.title, Job.description_text, Employer.display_name, Job.location)
        )))
    if employer:
        query = query.where(Employer.display_name.icontains(employer, autoescape=True))
    if location.strip():
        match = Job.location.icontains(location.strip(), autoescape=True)
        query = query.where(or_(match, Job.location.in_(["", "Unknown", "Remote"])) if include_unknown else match)
    if work_mode:
        modes = [work_mode, "unknown"] if include_unknown else [work_mode]
        query = query.where(Job.work_mode.in_(modes))
    if area:
        query = query.where(title_match(AREAS, area, include_unknown))
    if level:
        query = query.where(title_match(LEVELS, level, include_unknown))
    if tracking_status:
        query = query.where(Job.tracking_status == tracking_status)
    if availability:
        query = query.where(Job.availability == availability)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    ordering = (Job.last_seen_at.desc(), Job.id.desc()) if sort != "oldest" else (
        Job.last_seen_at, Job.id,
    )
    if sort == "score":
        ordering = (current_score().desc().nulls_last(), *ordering)
    rows = db.execute(query.order_by(*ordering).limit(limit).offset(offset)).mappings()
    return JobList(items=[JobSummary.model_validate(row) for row in rows],
                   total=total, limit=limit, offset=offset)


@router.post("/import", responses={201: {"model": JobDetail}})
def import_job(body: ManualImport, response: Response, db: Database) -> JobDetail:
    post = JobImport.model_validate(body.model_dump(exclude={"external_competition"}))
    with db.begin():
        job_id, action = store_listing(db, post)
        if action == "new":
            response.status_code = 201
        return detail(db, job_id)


@router.get("/{job_id}")
def get_job(job_id: int, db: Database) -> JobDetail:
    return detail(db, job_id)


@router.patch("/{job_id}")
def track_job(job_id: int, body: TrackingUpdate, db: Database) -> JobDetail:
    with db.begin():
        job = db.get(Job, job_id, with_for_update=True)
        if not job:
            raise HTTPException(404, "Job not found.")
        job.tracking_status = body.tracking_status
        return detail(db, job.id)
