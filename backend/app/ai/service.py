"""Keep evaluation transactions short and send only the exact user-reviewed revision."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from hashlib import sha256
from threading import Event, Lock
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.ai.assessment import RUBRIC, EvaluationInput, assess, prepare
from app.ai.bridge import MODEL
from app.ai.codex import CodexProvider, ProviderError
from app.ai.models import ACTIVE, PROMPT, Evaluation
from app.core.database import engine
from app.jobs.models import Job
from app.profile.models import Profile, Revision
from app.profile.schemas import ProfileData
from app.resumes.models import Resume


def inputs(db: Session, job_id: int, *, lock=False):
    job = db.get(Job, job_id, with_for_update=lock)
    if not job:
        raise HTTPException(404, "Job not found.")
    profile = db.get_one(Profile, 1, with_for_update=lock)
    revision = db.get_one(Revision, profile.current_revision_id)
    try:
        data = prepare(ProfileData.model_validate(revision.data), job.description_text)
    except ValidationError:
        raise HTTPException(422, "Job or confirmed evidence exceeds assessment limits.") from None
    if not data.facts:
        raise HTTPException(409, "Confirm at least one professional fact in Profile first.")
    version = f"{job.id}:{job.content_revision}:{revision.id}:{MODEL}:{PROMPT}:{RUBRIC}:"
    digest = sha256((version + data.model_dump_json()).encode()).hexdigest()
    return data, digest, job.content_revision, revision.id


def cached_id(db: Session, job_id: int, digest: str) -> UUID | None:
    return db.scalar(select(Evaluation.id).where(
        Evaluation.job_id == job_id, Evaluation.input_hash == digest,
        Evaluation.status == "succeeded",
    ).order_by(Evaluation.finished_at.desc()).limit(1))


def finish(row: Evaluation | Resume, status: str, error: str | None = None):
    row.status = status
    row.error_code = error
    row.finished_at = datetime.now(UTC)


class Evaluator:
    def __init__(self):
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="assessment")
        self.lock = Lock()
        self.stops: dict[UUID, Event] = {}
        self.closed = False

    def recover(self) -> None:
        with Session(engine) as db, db.begin():
            for model in (Evaluation, Resume):
                for row in db.scalars(select(model).where(model.status.in_(ACTIVE))):
                    finish(row, "interrupted", "process_restarted")

    def check_available(self) -> None:
        if self.closed:
            raise HTTPException(503, "Application is shutting down.")
        if self.stops:
            raise HTTPException(409, "Another assessment or CV operation is active.")

    def start(self, job_id: int, digest: str, refresh: bool) -> tuple[UUID, bool]:
        with self.lock:
            if self.closed:
                raise HTTPException(503, "Application is shutting down.")
            try:
                with Session(engine) as db, db.begin():
                    data, current, version, revision = inputs(db, job_id, lock=True)
                    if digest != current:
                        raise HTTPException(409, "Job or profile changed. Review the new input.")
                    if not refresh:
                        cached = cached_id(db, job_id, current)
                        if cached:
                            return cached, True
                    self.check_available()
                    if not CodexProvider().health().enabled:
                        raise HTTPException(503, "Start the Codex bridge before requesting an assessment.")
                    identifier = uuid4()
                    db.add(Evaluation(
                        id=identifier, job_id=job_id, job_content_revision=version,
                        profile_revision_id=revision, status="queued", input_hash=current,
                    ))
            except IntegrityError:
                raise HTTPException(409, "Another assessment is active.") from None
            stop = self.stops[identifier] = Event()
            self.pool.submit(self.run_one, identifier, data, stop)
            return identifier, False

    def run_one(self, identifier: UUID, data: EvaluationInput, stop: Event) -> None:
        try:
            with Session(engine) as db, db.begin():
                row = db.get_one(Evaluation, identifier, with_for_update=True)
                if stop.is_set() or row.status == "cancelling":
                    finish(row, "cancelled")
                    return
                row.status = "running"
            error = None
            try:
                answer = CodexProvider().evaluate_job(data, stop, consent=True)
                score, report = assess(data, answer)
                used = {key for item in answer.requirements for key in item.fact_ids}
                report["evidence"] = [fact.model_dump() for fact in data.facts if fact.id in used]
            except ProviderError as exc:
                error = exc.code
            except ValueError:
                error = "invalid_output"
            except Exception:
                # Never propagate upstream payloads into logs or user-visible errors.
                error = "provider_unavailable"
            with Session(engine) as db, db.begin():
                row = db.get_one(Evaluation, identifier, with_for_update=True)
                if stop.is_set() or row.status == "cancelling" or error == "cancelled":
                    finish(row, "cancelled")
                elif error:
                    finish(row, "failed", error)
                else:
                    row.result, row.score = report, score
                    finish(row, "succeeded")
        except SQLAlchemyError:
            with Session(engine) as db, db.begin():
                row = db.get_one(Evaluation, identifier, with_for_update=True)
                if row.status in ACTIVE:
                    finish(row, "failed", "database_error")
        finally:
            with self.lock:
                self.stops.pop(identifier, None)

    def cancel(self, identifier: UUID, model=Evaluation) -> None:
        with self.lock, Session(engine) as db, db.begin():
            row = db.get(model, identifier, with_for_update=True)
            if not row:
                raise HTTPException(404, "Operation not found.")
            if row.status in ACTIVE:
                row.status = "cancelling"
                if identifier in self.stops:
                    self.stops[identifier].set()

    def close(self) -> None:
        with self.lock:
            self.closed = True
            for stop in self.stops.values():
                stop.set()
        self.pool.shutdown(wait=True)
