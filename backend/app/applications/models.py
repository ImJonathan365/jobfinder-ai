from datetime import date, datetime
from uuid import UUID

from sqlalchemy import ForeignKey, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Record:
    version: Mapped[int]
    status: Mapped[str]
    status_on: Mapped[date]
    submitted_on: Mapped[date | None]
    notes: Mapped[str]
    resume_id: Mapped[UUID | None] = mapped_column(ForeignKey("resumes.id"))


class Application(Record, Base):
    __tablename__ = "applications"

    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"), unique=True)
    mode: Mapped[str] = mapped_column(server_default=text("'manual'"))
    updated_at: Mapped[datetime]


class Event(Record, Base):
    __tablename__ = "application_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id"))
    actor: Mapped[str] = mapped_column(server_default=text("'user'"))
    action: Mapped[str]
    created_at: Mapped[datetime]


class Policy(Base):
    __tablename__ = "submission_policies"

    id: Mapped[int] = mapped_column(primary_key=True)
    employer_id: Mapped[int | None] = mapped_column(ForeignKey("employers.id"))
    enabled: Mapped[bool]
    threshold: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Review(Base):
    __tablename__ = "submission_reviews"

    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"))
    scope: Mapped[str]
    confirmations: Mapped[list] = mapped_column(JSONB)
    reasons: Mapped[list] = mapped_column(JSONB)
    status: Mapped[str]
    receipt: Mapped[str | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
