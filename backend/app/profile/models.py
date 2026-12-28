from datetime import datetime

from sqlalchemy import ForeignKey, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Profile(Base):
    __tablename__ = "profile"

    id: Mapped[int] = mapped_column(primary_key=True)
    current_revision_id: Mapped[int] = mapped_column(ForeignKey("profile_revisions.id"))
    current_template_id: Mapped[int | None] = mapped_column(ForeignKey("cv_templates.id"))


class Revision(Base):
    __tablename__ = "profile_revisions"

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(ForeignKey("profile.id"), default=1)
    version: Mapped[int]
    data: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Template(Base):
    __tablename__ = "cv_templates"

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(ForeignKey("profile.id"), default=1)
    version: Mapped[int]
    name: Mapped[str]
    latex_template: Mapped[str]
    reviewed_at: Mapped[datetime]
