"""Local review and a fail-closed submission gate. HTTP has no sending adapter."""

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from typing import Callable, Literal, Protocol
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException
from pydantic import Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.ai.models import Evaluation
from app.ai.service import cached_id, inputs
from app.applications.models import Application, Event, Policy, Review
from app.applications.routes import record
from app.core.database import Database, engine
from app.core.validation import Input
from app.jobs.models import Employer, Job, Listing
from app.resumes import render
from app.resumes.content import Content
from app.resumes.models import Resume
from app.resumes.service import stale
from app.search.models import Settings

router = APIRouter(prefix="/api/v1/jobs/{job_id}/submission-review", tags=["applications"])
PRE_SUBMISSION = ("pending_review", "ready")


class Preference(Input):
    target: Literal["global", "employer"]
    employer_id: int
    version: int = Field(ge=0)
    enabled: bool
    threshold: int = Field(ge=1, le=100)


class Confirmation(Input):
    scope: str = Field(pattern="^[a-f0-9]{64}$")
    confirmed: list[str] = Field(max_length=100)


@dataclass(frozen=True)
class Channel:
    """Only a trusted adapter can verify a live, open external form and its permissions."""

    job_id: int
    employer_id: int
    version: str
    declarations: tuple[str, ...]
    authorized: bool
    open_external: bool
    intervention: bool


@dataclass(frozen=True)
class Receipt:
    job_id: int
    accepted: bool
    reference: str


class Adapter(Protocol):
    def inspect(self, job_id: int) -> Channel | None: ...
    def send(self, channel: Channel, pdf: bytes) -> Receipt | None: ...


def recover():
    with Session(engine) as db, db.begin():
        db.execute(update(Review).where(Review.status == "sending").values(
            status="unknown", reasons=["Interrupted. Check the employer portal before taking action."]))


def locked(db: Session, job_id: int) -> Job:
    job = db.get(Job, job_id, with_for_update=True, populate_existing=True)
    if not job:
        raise HTTPException(404, "Job not found.")
    # The singleton serializes policy revocations and final authorization.
    db.get_one(Settings, 1, with_for_update=True)
    return job


def latest(db: Session, employer_id: int | None) -> dict:
    policy = db.scalar(select(Policy).where(Policy.employer_id == employer_id)
                       .order_by(Policy.id.desc()).limit(1))
    if not policy:
        return dict(version=0, enabled=False, threshold=85)
    return dict(version=policy.id, enabled=policy.enabled, threshold=policy.threshold)


@router.patch("")
def preference(job_id: int, body: Preference, db: Database):
    with db.begin():
        job = locked(db, job_id)
        key = job.employer_id if body.target == "employer" else None
        if job.employer_id != body.employer_id or latest(db, key)["version"] != body.version:
            raise HTTPException(409, "Employer or policy changed. Refresh before continuing.")
        db.add(Policy(employer_id=key, enabled=body.enabled, threshold=body.threshold))
    return preview(job_id, db)


def qualifications(db: Session, job: Job, resume: Resume | None, threshold: int,
                   reasons: list[str], checks: dict[str, str]):
    try:
        data, digest, _, _ = inputs(db, job.id, lock=True)
    except HTTPException:
        reasons.append("Confirm your current profile and review the job text.")
        return None, None
    identifier = cached_id(db, job.id, digest)
    evaluation = db.get(Evaluation, identifier) if identifier else None
    if not evaluation:
        reasons.append("A current assessment is required.")
    else:
        result = evaluation.result
        if evaluation.score < threshold:
            reasons.append("The assessment is below the employer threshold.")
        mandatory = [r for r in result["requirements"] if r["category"] == "mandatory"]
        if (not mandatory or result["insufficient_evidence"] or result["uncertainties"]
                or any(r["category"] == "unclear" for r in result["requirements"])):
            reasons.append("Resolve missing or ambiguous requirements.")
        facts = {f.id: f.text for f in data.facts}
        for req in mandatory:
            ids = req["fact_ids"]
            if req["status"] != "met" or not ids or not facts.keys() >= set(ids):
                reasons.append(f'{req["id"]} lacks confirmed evidence.')
            else:
                checks[req["id"]] = req["excerpt"] + "\nEvidence · " + " / ".join(facts[i] for i in ids)
    pdf = None
    if not resume:
        return (digest, identifier), None
    if (resume.job_id != job.id or resume.status != "succeeded"
            or not resume.approved_at or stale(db, resume)):
        reasons.append("Link a current approved CV with a successful PDF.")
    else:
        try:
            Content.model_validate(resume.content).check(data)
            pdf = render.read(resume.id, "pdf", resume.pdf_sha256)
            if not pdf.startswith(b"%PDF-"):
                raise ValueError
        except (OSError, ValueError):
            pdf = None
            reasons.append("Review the CV evidence and regenerate the PDF.")
    return (digest, identifier), pdf


def check(db: Session, job: Job, channel: Channel | None, reservation: int = 0):
    global_policy = latest(db, None)
    employer = latest(db, job.employer_id)
    application = db.scalar(select(Application).where(Application.job_id == job.id))
    resume = db.get(Resume, application.resume_id) if application and application.resume_id else None
    reasons = []
    checks = {
        "eligibility": "I meet the location, work authorization and external eligibility rules.",
        "complete": "I checked the original posting and every mandatory requirement is included.",
    }
    if not resume:
        reasons.append("Select a CV in the manual application and save it.")
    if not global_policy["enabled"]:
        reasons.append("Global automatic submission is off.")
    if not employer["enabled"]:
        reasons.append("This employer is not opted in.")
    if (not channel or channel.authorized is not True or channel.job_id != job.id
            or channel.employer_id != job.employer_id):
        reasons.append("No authorized submission connector. Apply on the official site.")
    elif (channel.intervention is not False or channel.open_external is not True or not channel.version
          or any(not text.strip() for text in channel.declarations)):
        reasons.append("The application channel needs personal review.")
    else:
        checks.update({f"D{n}": text for n, text in enumerate(channel.declarations, 1)})
    if job.availability != "open" or not job.availability_checked_at:
        reasons.append("Open availability has not been verified.")
    urls = select(Listing.canonical_url).where(Listing.job_id == job.id)
    ambiguous = db.scalar(select(Listing.id).where(Listing.job_id != job.id, Listing.canonical_url.in_(urls)))
    prior = application and db.scalar(select(Event.id).where(
        Event.application_id == application.id, Event.status.not_in(PRE_SUBMISSION)))
    reserved = db.scalar(select(Review.id).where(
        Review.job_id == job.id, Review.status != "pending_review", Review.id != reservation))
    if ambiguous or prior or reserved or job.tracking_status not in ("new", "saved", "in_review"):
        reasons.append("Check for a previous application, duplicate, withdrawal or uncertain outcome.")
    revision, pdf = qualifications(db, job, resume, employer["threshold"], reasons, checks)
    if pdf:
        checks["cv"] = "I reviewed the linked PDF and confirm its contents and supporting facts."
    scope = [
        job.id, job.content_revision, job.employer_id, job.availability_checked_at, revision,
        application.version if application else 0, resume.id if resume else None,
        resume.pdf_sha256 if resume else None, global_policy, employer, checks,
        channel.version if channel else None,
    ]
    view = dict(scope=sha256(json.dumps(scope, default=str, sort_keys=True).encode()).hexdigest(),
                employer_id=job.employer_id, employer_name=db.get_one(Employer, job.employer_id).display_name,
                global_policy=global_policy, employer_policy=employer, checks=checks, reasons=reasons)
    return view, application, pdf


@router.get("")
def preview(job_id: int, db: Database):
    with db.begin():
        view, _, _ = check(db, locked(db, job_id), None)
        reviews = db.scalars(select(Review).where(Review.job_id == job_id).order_by(Review.id.desc()).limit(20))
        view["history"] = [dict(id=r.id, status=r.status, reasons=r.reasons, created_at=r.created_at,
                                receipt=r.receipt) for r in reviews]
        return view


def pending(db: Session, job_id: int, application: Application | None):
    if not application or application.status == "ready":
        record(db, job_id, application, dict(
            status="pending_review", status_on=datetime.now(ZoneInfo("America/Costa_Rica")).date(),
            submitted_on=None, notes=application.notes if application else "",
            resume_id=application.resume_id if application else None))


def reserve(db: Session, job_id: int, body: Confirmation, channel: Channel | None) -> int | None:
    with db.begin():
        view, application, _ = check(db, locked(db, job_id), channel)
        if view["scope"] != body.scope:
            raise HTTPException(409, "Review details changed. Refresh and check them again.")
        reasons = view["reasons"]
        if set(body.confirmed) - view["checks"].keys():
            raise HTTPException(422, "Unknown confirmation.")
        if sorted(body.confirmed) != sorted(view["checks"]):
            reasons.append("Confirm each requirement, answer, declaration and attachment.")
        row = Review(job_id=job_id, scope=body.scope, confirmations=body.confirmed,
                     reasons=reasons, status="pending_review" if reasons else "sending")
        db.add(row)
        if reasons:
            if not db.scalar(select(Review.id).where(Review.job_id == job_id, Review.status != "pending_review")):
                pending(db, job_id, application)
            return None
        db.flush()
        return row.id


def dispatch(db: Session, job_id: int, reservation: int, adapter: Adapter,
             cancelled: Callable[[], bool]) -> None:
    """A committed reservation survives a process crash. Never replay an uncertain send."""
    with db.begin():
        job = locked(db, job_id)
        row = db.get_one(Review, reservation, with_for_update=True, populate_existing=True)
        if row.job_id != job_id or row.status != "sending":
            return
        try:
            channel = adapter.inspect(job_id)
        except Exception:
            channel = None
        view, application, pdf = check(db, job, channel, reservation)
        if (view["reasons"] or view["scope"] != row.scope
                or sorted(row.confirmations) != sorted(view["checks"]) or cancelled()):
            row.status = "pending_review"
            row.reasons = view["reasons"] or ["Cancelled or review details changed."]
            pending(db, job_id, application)
            return
        try:
            receipt = adapter.send(channel, pdf)
        except Exception:
            receipt = None
        if (isinstance(receipt, Receipt) and receipt.accepted is True and receipt.job_id == job_id
                and isinstance(receipt.reference, str) and receipt.reference.strip()
                and len(receipt.reference) <= 200 and receipt.reference.isprintable()):
            row.status, row.receipt = "submitted", receipt.reference
        else:
            row.status = "unknown"
            row.reasons = ["Unconfirmed receipt. Reconcile manually. Do not retry."]


@router.post("")
def review(job_id: int, body: Confirmation, db: Database):
    # No authorized adapter is installed. Neither the client nor AI can supply one.
    reserve(db, job_id, body, None)
    return preview(job_id, db)
