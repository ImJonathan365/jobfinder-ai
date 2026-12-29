from datetime import datetime
from uuid import UUID

from sqlalchemy import ForeignKey, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.ai.bridge import MODEL
from app.core.database import Base

PROMPT = "cv-v1"


class Resume(Base):
    __tablename__ = "resumes"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    parent_id: Mapped[UUID | None] = mapped_column(ForeignKey("resumes.id"))
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"))
    job_content_revision: Mapped[int]
    profile_revision_id: Mapped[int] = mapped_column(ForeignKey("profile_revisions.id"))
    evaluation_id: Mapped[UUID | None] = mapped_column(ForeignKey("evaluations.id"))
    template_id: Mapped[int | None] = mapped_column(ForeignKey("cv_templates.id"))
    language: Mapped[str]
    model: Mapped[str] = mapped_column(default=MODEL)
    prompt_version: Mapped[str] = mapped_column(default=PROMPT)
    input_hash: Mapped[str]
    status: Mapped[str]
    content: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    pdf_sha256: Mapped[str | None]
    tex_sha256: Mapped[str | None]
    error_code: Mapped[str | None]
    started_at: Mapped[datetime] = mapped_column(server_default=func.now())
    finished_at: Mapped[datetime | None]
    approved_at: Mapped[datetime | None]
