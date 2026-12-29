"""Short database transactions around one shared, cancellable background worker."""

from dataclasses import dataclass
from hashlib import sha256
from threading import Event
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.assessment import RUBRIC, prepare
from app.ai.bridge import MODEL
from app.ai.codex import CodexProvider, ProviderError
from app.ai.models import PROMPT as ASSESSMENT_PROMPT, Evaluation
from app.ai.service import Evaluator, finish
from app.core.database import engine
from app.jobs.models import Job
from app.profile.models import Profile, Revision, Template
from app.profile.schemas import ProfileData
from app.resumes import render
from app.resumes.content import Content, DraftInput, Language, document
from app.resumes.models import PROMPT, Resume


@dataclass
class Plan:
    row: Resume
    data: DraftInput
    cached: UUID | None


def find(db: Session, identifier: UUID) -> Resume:
    row = db.get(Resume, identifier)
    if row is None:
        raise HTTPException(404, "CV version not found.")
    return row


def stale(db: Session, row: Resume) -> bool:
    return (
        db.get_one(Profile, 1).current_revision_id != row.profile_revision_id
        or db.get_one(Job, row.job_id).content_revision != row.job_content_revision
        or (row.model, row.prompt_version) != (MODEL, PROMPT)
    )


def layout(db: Session, template_id: int | None) -> str:
    if not template_id:
        return render.DEFAULT
    template = db.get(Template, template_id)
    if not template or not template.reviewed_at:
        raise HTTPException(404, "Reviewed template not found.")
    try:
        render.validate_template(template.latex_template)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    return template.latex_template


def plan(db: Session, job_id: int, language: Language, template_id: int | None, lock=False) -> Plan:
    job = db.get(Job, job_id, with_for_update=lock)
    if not job:
        raise HTTPException(404, "Job not found.")
    profile = db.get_one(Profile, 1, with_for_update=lock)
    revision = db.get_one(Revision, profile.current_revision_id)
    data = ProfileData.model_validate(revision.data)
    if not data.contact.confirmed_at or not data.contact.full_name:
        raise HTTPException(409, "Save a name and confirm Contact in Profile first.")
    template_id = (profile.current_template_id if template_id is None else template_id) or None
    source = layout(db, template_id)
    evaluation = db.scalar(select(Evaluation).where(
        Evaluation.job_id == job_id, Evaluation.job_content_revision == job.content_revision,
        Evaluation.profile_revision_id == revision.id, Evaluation.status == "succeeded",
        Evaluation.model == MODEL, Evaluation.rubric_version == RUBRIC,
        Evaluation.prompt_version == ASSESSMENT_PROMPT,
    ).order_by(Evaluation.finished_at.desc()).limit(1))
    requirements = evaluation.result["requirements"] if evaluation else []
    description = "\n".join(f'{r["category"]}: {r["excerpt"]}' for r in requirements) or job.description_text
    try:
        reduced = prepare(data, job.title + "\n" + description)
        payload = DraftInput(language=language, **reduced.model_dump())
    except ValueError:
        raise HTTPException(422, "Job or evidence exceeds CV input limits. Try assessing the job first.") from None
    if not payload.facts:
        raise HTTPException(409, "Confirm at least one professional record in Profile first.")
    version = f"{job.id}:{job.content_revision}:{revision.id}:{template_id}:{MODEL}:{PROMPT}:"
    digest = sha256((version + source + payload.model_dump_json()).encode()).hexdigest()
    row = Resume(
        id=uuid4(), status="queued", language=language, input_hash=digest,
        job_id=job_id, job_content_revision=job.content_revision, profile_revision_id=revision.id,
        template_id=template_id, evaluation_id=evaluation.id if requirements else None,
    )
    cached = db.scalar(select(Resume.id).where(
        Resume.input_hash == digest, Resume.template_id == template_id, Resume.status.in_(("draft", "succeeded")),
    ).order_by(Resume.started_at.desc()).limit(1))
    return Plan(row, payload, cached)


def start(manager: Evaluator, job_id: int, language: Language, template_id: int | None,
          digest: str, parent: UUID | None = None) -> UUID:
    with manager.lock:
        with Session(engine, expire_on_commit=False) as db, db.begin():
            work = plan(db, job_id, language, template_id, lock=True)
            if digest != work.row.input_hash:
                raise HTTPException(409, "Inputs changed. Review the CV request again.")
            if parent:
                original = find(db, parent)
                if (original.job_id, original.language) != (job_id, language):
                    raise HTTPException(409, "Regenerate the same job and language.")
                work.row.parent_id = parent
            elif work.cached:
                return work.cached
            manager.check_available()
            if not CodexProvider().health().enabled:
                raise HTTPException(503, "Start the Codex bridge to generate a draft.")
            db.add(work.row)
        return submit(manager, work.row.id, work.data)


def revise(manager: Evaluator, parent: UUID, content: Content, template_id: int | None) -> UUID:
    with manager.lock:
        manager.check_available()
        with Session(engine) as db, db.begin():
            previous = find(db, parent)
            if not previous.content or stale(db, previous):
                raise HTTPException(409, "Use a draft based on the current profile and job.")
            profile = ProfileData.model_validate(db.get_one(Revision, previous.profile_revision_id).data)
            chosen = previous.template_id if template_id is None else template_id or None
            source = layout(db, chosen)
            try:
                content.check(prepare(profile, "Review"))
                tex = render.latex(source, document(profile, previous.language, content))
            except (ValueError, KeyError):
                raise HTTPException(422, "Check evidence references, numbers and plain text.") from None
            identifier = uuid4()
            db.add(Resume(
                id=identifier, parent_id=parent, job_id=previous.job_id, language=previous.language,
                profile_revision_id=previous.profile_revision_id, template_id=chosen,
                evaluation_id=previous.evaluation_id, job_content_revision=previous.job_content_revision,
                input_hash=previous.input_hash, status="queued", content=content.model_dump(),
            ))
        return submit(manager, identifier, tex)


def submit(manager: Evaluator, identifier: UUID, task: DraftInput | str) -> UUID:
    stop = manager.stops[identifier] = Event()
    manager.pool.submit(run, manager, identifier, task, stop)
    return identifier


def run(manager: Evaluator, identifier: UUID, task: DraftInput | str, stop: Event) -> None:
    try:
        with Session(engine) as db, db.begin():
            row = db.get_one(Resume, identifier, with_for_update=True)
            if stop.is_set() or row.status == "cancelling":
                finish(row, "cancelled")
                return
            row.status = "running"
        error = None
        try:
            if isinstance(task, DraftInput):
                draft = CodexProvider().draft_resume(task, stop, consent=True)
            else:
                pdf = render.compile_pdf(task, stop)
        except (ProviderError, render.RenderError) as exc:
            error = str(exc)
        except Exception:
            error = "operation_failed"
        with Session(engine) as db, db.begin():
            row = db.get_one(Resume, identifier, with_for_update=True)
            if stop.is_set() or row.status == "cancelling" or error == "cancelled":
                finish(row, "cancelled")
            elif error:
                finish(row, "failed", error)
            elif isinstance(task, DraftInput):
                row.content = draft.model_dump()
                finish(row, "draft")
            else:
                checksums = render.store(identifier, task, pdf)
                row.pdf_sha256 = checksums["pdf_sha256"]
                row.tex_sha256 = checksums["tex_sha256"]
                finish(row, "succeeded")
    except Exception:
        with Session(engine) as db, db.begin():
            finish(db.get_one(Resume, identifier), "failed", "storage_error")
    finally:
        with manager.lock:
            manager.stops.pop(identifier, None)
