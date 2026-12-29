from datetime import datetime
from uuid import UUID

from sqlalchemy import ForeignKey, func, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.ai.assessment import RUBRIC
from app.ai.bridge import MODEL
from app.core.database import Base
from app.jobs.models import Job
from app.profile.models import Profile

ACTIVE = ("queued", "running", "cancelling")
PROMPT = "qualifications-v1"


class Evaluation(Base):
    __tablename__ = "evaluations"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"))
    job_content_revision: Mapped[int]
    profile_revision_id: Mapped[int] = mapped_column(ForeignKey("profile_revisions.id"))
    provider: Mapped[str] = mapped_column(default="codex")
    model: Mapped[str] = mapped_column(default=MODEL)
    prompt_version: Mapped[str] = mapped_column(default=PROMPT)
    rubric_version: Mapped[str] = mapped_column(default=RUBRIC)
    input_hash: Mapped[str]
    status: Mapped[str]
    score: Mapped[int | None]
    result: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    error_code: Mapped[str | None]
    started_at: Mapped[datetime] = mapped_column(server_default=func.now())
    finished_at: Mapped[datetime | None]


def current_score():
    return select(Evaluation.score).where(
        Evaluation.job_id == Job.id, Evaluation.job_content_revision == Job.content_revision,
        Evaluation.profile_revision_id == select(Profile.current_revision_id).where(Profile.id == 1).scalar_subquery(),
        Evaluation.status == "succeeded", Evaluation.model == MODEL,
        Evaluation.prompt_version == PROMPT, Evaluation.rubric_version == RUBRIC,
    ).order_by(Evaluation.finished_at.desc()).limit(1).correlate(Job).scalar_subquery()
