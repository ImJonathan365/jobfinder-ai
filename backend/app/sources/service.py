from datetime import UTC, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.database import engine
from app.jobs.models import Source
from app.sources import greenhouse


def board(db: Session, source_id: int) -> Source:
    source = db.get(Source, source_id, with_for_update=True)
    if not source or source.connector_type != "greenhouse":
        raise HTTPException(404, "Board not found.")
    return source


def read_board(source_id: int, *, check: bool = False) -> list[dict]:
    """Reserve a bounded read without keeping a DB transaction open across HTTP."""
    with Session(engine) as db, db.begin():
        source = board(db, source_id)
        now = datetime.now(UTC)
        if not check and (not source.enabled or source.access_status != "verified"):
            raise greenhouse.BoardError("disabled")
        if source.retry_after and source.retry_after > now:
            raise greenhouse.BoardError("cooldown")
        if check:
            if source.access_reviewed_at and source.access_reviewed_at + timedelta(seconds=30) > now:
                raise greenhouse.BoardError("cooldown")
            source.access_reviewed_at = now
        token = source.config_key
        source.retry_after = now + timedelta(seconds=30)

    error = None
    try:
        rows = greenhouse.fetch(token, content=not check)
    except greenhouse.BoardError as exc:
        error = exc
    with Session(engine) as db, db.begin():
        source = board(db, source_id)
        now = datetime.now(UTC)
        source.last_error = error.code if error else None
        if error:
            if error.code in {"access_blocked", "unsafe_address", "unexpected_response"}:
                source.enabled = False
                source.access_status = "blocked"
            try:
                source.retry_after = now + timedelta(seconds=error.retry_seconds)
            except OverflowError:
                source.retry_after = datetime.max.replace(tzinfo=UTC)
        else:
            source.last_success_at = now
            if check:
                source.access_status = "verified"
                source.retry_after = None
    if error:
        raise error
    return rows
