from datetime import datetime

from sqlalchemy import ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Employer(Base):
    __tablename__ = "employers"

    id: Mapped[int] = mapped_column(primary_key=True)
    display_name: Mapped[str]
    normalized_name: Mapped[str]


class Source(Base):
    __tablename__ = "sources"

    id: Mapped[int] = mapped_column(primary_key=True)
    connector_type: Mapped[str]
    config_key: Mapped[str]
    lever_location: Mapped[str | None]
    employer_id: Mapped[int | None] = mapped_column(ForeignKey("employers.id"))
    enabled: Mapped[bool] = mapped_column(default=False)
    access_status: Mapped[str] = mapped_column(default="unknown")
    access_reviewed_at: Mapped[datetime | None]
    last_success_at: Mapped[datetime | None]
    retry_after: Mapped[datetime | None]
    last_error: Mapped[str | None]


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    employer_id: Mapped[int] = mapped_column(ForeignKey("employers.id"))
    title: Mapped[str]
    location: Mapped[str]
    work_mode: Mapped[str]
    description_text: Mapped[str]
    availability: Mapped[str] = mapped_column(default="unknown")
    availability_checked_at: Mapped[datetime | None]
    tracking_status: Mapped[str] = mapped_column(default="new")
    first_seen_at: Mapped[datetime] = mapped_column(server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(server_default=func.now())
    content_revision: Mapped[int] = mapped_column(default=1)
    content_hash: Mapped[str]


class Listing(Base):
    __tablename__ = "job_listings"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id"))
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"))
    external_key: Mapped[str]
    source_url: Mapped[str]
    canonical_url: Mapped[str]
    last_seen_at: Mapped[datetime] = mapped_column(server_default=func.now())
