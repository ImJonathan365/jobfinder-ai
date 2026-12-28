from datetime import UTC, datetime
from hashlib import sha256
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Response
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.database import Database
from app.jobs.models import Employer, Job, Listing, Source
from app.jobs.schemas import (
    Availability, JobDetail, JobImport, JobList, JobSummary, Tracking, TrackingUpdate,
    canonical_url,
)

router = APIRouter(prefix="/api/v1/jobs", tags=["jobs"])

summaries = (
    select(
        Job.id, Job.title, Employer.display_name.label("employer"), Job.location,
        Job.work_mode, Job.tracking_status, Job.availability, Job.first_seen_at,
        Job.last_seen_at, Listing.source_url, Source.connector_type.label("source"),
    )
    .select_from(Job)
    .join(Employer, Job.employer_id == Employer.id)
    .join(Listing, Listing.job_id == Job.id)
    .join(Source, Listing.source_id == Source.id)
)


def detail(db: Session, job_id: int) -> JobDetail:
    query = summaries.add_columns(Job.description_text, Job.content_revision)
    row = db.execute(query.where(Job.id == job_id)).mappings().first()
    if not row:
        raise HTTPException(404, "Job not found.")
    return JobDetail.model_validate(row)


@router.get("")
def list_jobs(
    db: Database, q: str = Query("", max_length=300),
    employer: str = Query("", max_length=300), location: str = Query("", max_length=300),
    tracking_status: Tracking | None = None, availability: Availability | None = None,
    sort: Literal["newest", "oldest"] = "newest",
    limit: int = Query(25, ge=1, le=100), offset: int = Query(0, ge=0),
) -> JobList:
    query = summaries
    if q.strip():
        query = query.where(or_(*(
            column.icontains(q.strip(), autoescape=True)
            for column in (Job.title, Job.description_text, Employer.display_name, Job.location)
        )))
    if employer:
        query = query.where(Employer.display_name.icontains(employer, autoescape=True))
    if location:
        query = query.where(Job.location.icontains(location, autoescape=True))
    if tracking_status:
        query = query.where(Job.tracking_status == tracking_status)
    if availability:
        query = query.where(Job.availability == availability)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    ordering = (Job.last_seen_at.desc(), Job.id.desc()) if sort == "newest" else (
        Job.last_seen_at, Job.id,
    )
    rows = db.execute(query.order_by(*ordering).limit(limit).offset(offset)).mappings()
    return JobList(items=[JobSummary.model_validate(row) for row in rows],
                   total=total, limit=limit, offset=offset)


@router.post("/import", responses={201: {"model": JobDetail}})
def import_job(body: JobImport, response: Response, db: Database) -> JobDetail:
    key = canonical_url(body.source_url)
    digest = sha256(body.model_dump_json(exclude={"source_url"}).encode()).hexdigest()
    with db.begin():
        # Serialize manual imports before checking for a previously unseen URL.
        source = db.scalars(select(Source).where(
            Source.connector_type == "manual", Source.config_key == "manual",
        ).with_for_update()).one()
        listing = db.scalar(select(Listing).where(
            Listing.source_id == source.id, Listing.external_key == key,
        ))
        if listing:
            job = db.get_one(Job, listing.job_id, with_for_update=True)
            job.last_seen_at = listing.last_seen_at = datetime.now(UTC)
            if job.content_hash == digest:
                return detail(db, job.id)
            job.content_revision += 1
            employer = db.get_one(Employer, job.employer_id)
        else:
            # An unverified name is scoped to this listing until identity is verified.
            employer = Employer()
            job = Job()
            response.status_code = 201
        employer.display_name = body.employer
        employer.normalized_name = " ".join(body.employer.casefold().split())
        db.add(employer)
        db.flush()
        job.employer_id = employer.id
        job.title = body.title
        job.location = body.location
        job.work_mode = body.work_mode
        job.description_text = body.description_text
        job.content_hash = digest
        db.add(job)
        db.flush()
        if not listing:
            db.add(Listing(
                source_id=source.id, job_id=job.id, external_key=key,
                canonical_url=key, source_url=body.source_url,
            ))
        return detail(db, job.id)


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
