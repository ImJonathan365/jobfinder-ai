from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select

from app.ai.assessment import prepare
from app.core.database import Database
from app.core.validation import Input
from app.jobs.models import Job
from app.profile.models import Revision
from app.profile.schemas import ProfileData
from app.resumes import render, service
from app.resumes.content import Content, Language, document
from app.resumes.models import Resume

router = APIRouter(prefix="/api/v1", tags=["resumes"])


class Confirmation(Input):
    confirmed: bool

    @field_validator("confirmed")
    @classmethod
    def explicit(cls, value: bool) -> bool:
        if not value:
            raise ValueError("Review and confirm before continuing.")
        return value


class Generate(Confirmation):
    language: Language
    input_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    template_id: int | None = Field(default=None, ge=0)


class Edit(Confirmation):
    content: Content
    template_id: int | None = Field(default=None, ge=0)


class Summary(BaseModel):
    id: UUID
    job_id: int
    language: Language
    status: str
    started_at: datetime
    approved_at: datetime | None
    stale: bool = False


class Version(Summary):
    parent_id: UUID | None
    template_id: int | None
    profile_revision_id: int
    job_content_revision: int
    evaluation_id: UUID | None
    model: str
    prompt_version: str
    error_code: str | None
    content: Content | None
    files_available: bool = False
    preview: dict | None = None
    evidence: list[dict] = []


@router.get("/resume-template")
def default_template():
    return {"latex_template": render.DEFAULT}


@router.get("/jobs/{job_id}/resume-input")
def preview(job_id: int, language: Language, db: Database, template_id: int | None = Query(None, ge=0)):
    plan = service.plan(db, job_id, language, template_id)
    return {
        "data": plan.data, "input_hash": plan.row.input_hash, "template_id": plan.row.template_id,
        "evaluation_id": plan.row.evaluation_id, "cached": plan.cached,
    }


@router.get("/jobs/{job_id}/resumes")
def history(job_id: int, db: Database, limit: int = Query(20, ge=1, le=50),
            offset: int = Query(0, ge=0), rendered: bool = False) -> list[Summary]:
    if not db.get(Job, job_id):
        raise HTTPException(404, "Job not found.")
    query = select(Resume).where(Resume.job_id == job_id)
    if rendered:
        query = query.where(Resume.status == "succeeded")
    rows = db.scalars(query.order_by(Resume.started_at.desc()).offset(offset).limit(limit))
    return [Summary.model_validate(row, from_attributes=True).model_copy(
        update={"stale": service.stale(db, row)}) for row in rows]


@router.get("/resumes/{identifier}")
def get(identifier: UUID, db: Database) -> Version:
    row = service.find(db, identifier)
    view = Version.model_validate(row, from_attributes=True)
    view.stale = service.stale(db, row)
    if row.status == "succeeded":
        try:
            artifact(row, "pdf")
            artifact(row, "tex")
            view.files_available = True
        except HTTPException:
            pass
    if view.content:
        data = ProfileData.model_validate(db.get_one(Revision, row.profile_revision_id).data)
        view.preview = document(data, row.language, view.content)
        view.evidence = [item.model_dump() for item in prepare(data, "Review").facts]
    return view


@router.post("/jobs/{job_id}/resumes", status_code=202)
def start(job_id: int, body: Generate, request: Request, db: Database, response: Response) -> Version:
    identifier = service.start(request.app.state.evaluator, job_id, body.language, body.template_id, body.input_hash)
    view = get(identifier, db)
    if view.status in ("draft", "succeeded"):
        response.status_code = 200
    return view


@router.post("/resumes/{identifier}/regenerate", status_code=202)
def regenerate(identifier: UUID, body: Generate, request: Request, db: Database) -> Version:
    job_id = service.find(db, identifier).job_id
    new = service.start(request.app.state.evaluator, job_id, body.language, body.template_id,
                        body.input_hash, identifier)
    return get(new, db)


@router.post("/resumes/{identifier}/revisions", status_code=202)
def revise(identifier: UUID, body: Edit, request: Request, db: Database) -> Version:
    new = service.revise(request.app.state.evaluator, identifier, body.content, body.template_id)
    return get(new, db)


@router.post("/resumes/{identifier}/cancel")
def cancel(identifier: UUID, request: Request, db: Database) -> Version:
    request.app.state.evaluator.cancel(identifier, Resume)
    return get(identifier, db)


def artifact(row: Resume, ext: str) -> bytes:
    if row.status != "succeeded":
        raise HTTPException(409, "Render and review this revision first.")
    try:
        return render.read(row.id, ext, row.pdf_sha256 if ext == "pdf" else row.tex_sha256)
    except (ValueError, OSError):
        raise HTTPException(409, "File missing or changed. Render a new copy from the saved content.") from None


@router.post("/resumes/{identifier}/approve")
def approve(identifier: UUID, body: Confirmation, db: Database) -> Version:
    with db.begin():
        row = service.find(db, identifier)
        if service.stale(db, row):
            raise HTTPException(409, "This CV is outdated.")
        artifact(row, "pdf")
        artifact(row, "tex")
        row.approved_at = row.approved_at or datetime.now(UTC)
    return get(identifier, db)


@router.get("/resumes/{identifier}/pdf")
def pdf(identifier: UUID, db: Database, download: bool = False) -> Response:
    row = service.find(db, identifier)
    disposition = "attachment" if download else "inline"
    return Response(artifact(row, "pdf"), media_type="application/pdf", headers={
        "Content-Disposition": f'{disposition}; filename="cv-{row.language}-{identifier.hex[:8]}.pdf"',
    })


@router.get("/resumes/{identifier}/tex")
def tex(identifier: UUID, db: Database) -> Response:
    row = service.find(db, identifier)
    return Response(artifact(row, "tex"), media_type="application/x-tex", headers={
        "Content-Disposition": f'attachment; filename="cv-{row.language}-{identifier.hex[:8]}.tex"',
    })
