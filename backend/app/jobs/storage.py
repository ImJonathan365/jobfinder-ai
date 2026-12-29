from datetime import UTC, datetime
from hashlib import sha256
from urllib.parse import parse_qs, urlsplit

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.jobs.models import Employer, Job, Listing, Source
from app.jobs.schemas import JobImport, canonical_url


def identifies_post(url: str, native_id: str) -> bool:
    parsed = urlsplit(url)
    return (
        (parsed.hostname in {"jobs.lever.co", "jobs.ashbyhq.com"}
         and parsed.path.rstrip("/").endswith("/" + native_id))
        or parsed.path.rstrip("/").endswith("/jobs/" + native_id)
        or parse_qs(parsed.query).get("gh_jid") == [native_id]
    )


def store_listing(
    db: Session, body: JobImport, *, source: Source | None = None, native_id: str | None = None,
) -> tuple[int, str]:
    """Serialize manual imports and discovery writes through the manual source row."""
    manual = db.scalars(select(Source).where(
        Source.connector_type == "manual", Source.config_key == "manual",
    ).with_for_update()).one()
    source = source or manual
    url = canonical_url(body.source_url)
    key = native_id or url
    digest = sha256(body.model_dump_json(exclude={"source_url"}).encode()).hexdigest()
    listing = db.scalar(select(Listing).where(
        Listing.source_id == source.id, Listing.external_key == key,
    ))
    existing = listing
    if not existing:
        # Match across manual and board imports only for post-specific URLs.
        for candidate in db.scalars(select(Listing).where(Listing.canonical_url == url)):
            if (candidate.source_id == manual.id) != (source.id == manual.id):
                if identifies_post(url, native_id or candidate.external_key):
                    existing = candidate
                    break
    if existing:
        job = db.get_one(Job, existing.job_id, with_for_update=True)
        job.last_seen_at = datetime.now(UTC)
        action = "unchanged" if job.content_hash == digest else "updated"
        if action == "updated":
            job.content_revision += 1
    else:
        job = Job()
        action = "new"
    if action != "unchanged":
        if source.employer_id:
            job.employer_id = source.employer_id
        else:
            # A manual edit must never change a board-wide employer record.
            employer = db.get(Employer, job.employer_id) if existing else None
            if not employer or employer.display_name != body.employer:
                employer = Employer(display_name=body.employer,
                                    normalized_name=" ".join(body.employer.casefold().split()))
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
    if listing:
        listing.last_seen_at = job.last_seen_at
    else:
        db.add(Listing(
            source_id=source.id, job_id=job.id, external_key=key,
            canonical_url=url, source_url=body.source_url,
        ))
    return job.id, action
