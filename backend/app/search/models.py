from datetime import datetime, time
from uuid import UUID

from sqlalchemy import ForeignKey, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

ACTIVE = ("queued", "running", "cancelling")


class Settings(Base):
    __tablename__ = "settings"

    id: Mapped[int] = mapped_column(primary_key=True)
    schedule_enabled: Mapped[bool]
    daily_time: Mapped[time]
    timezone: Mapped[str]
    run_timeout_seconds: Mapped[int]


class SearchRun(Base):
    __tablename__ = "search_runs"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    trigger: Mapped[str]
    profile_revision_id: Mapped[int] = mapped_column(ForeignKey("profile_revisions.id"))
    config_snapshot: Mapped[dict] = mapped_column(JSONB)
    status: Mapped[str]
    phase: Mapped[str]
    started_at: Mapped[datetime] = mapped_column(server_default=func.now())
    finished_at: Mapped[datetime | None]
    cancel_requested_at: Mapped[datetime | None]
    error_code: Mapped[str | None]
    source_results: Mapped[list["SourceResult"]] = relationship(order_by="SourceResult.source_id")


class SourceResult(Base):
    __tablename__ = "search_source_results"

    run_id: Mapped[UUID] = mapped_column(ForeignKey("search_runs.id"), primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id"), primary_key=True)
    status: Mapped[str]
    counts: Mapped[dict] = mapped_column(JSONB)
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
    error_code: Mapped[str | None]
