import re
from datetime import datetime

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.core.database import Database
from app.core.validation import Input, Name
from app.jobs.models import Employer, Source
from app.search.models import SourceResult
from app.sources import boards, greenhouse
from app.sources.public import BoardError
from app.sources.service import board, read_board

router = APIRouter(prefix="/api/v1/sources", tags=["sources"])


class Register(Input):
    connector_type: boards.Connector
    board_token: str = Field(pattern=boards.TOKEN)
    employer: Name
    lever_location: str | None = Field(None, min_length=1, max_length=120, pattern=r"^[^\x00-\x1f]+$")

    @model_validator(mode="after")
    def validate_board(self):
        if self.connector_type == "greenhouse" and not re.fullmatch(greenhouse.TOKEN, self.board_token):
            raise ValueError("Use a lowercase Greenhouse token.")
        if self.lever_location and self.connector_type != "lever":
            raise ValueError("The location filter requires Lever.")
        return self


class Review(Input):
    reviewed: bool


class Toggle(Input):
    enabled: bool


class Board(BaseModel):
    id: int
    connector_type: str
    board_token: str
    employer: str
    lever_location: str | None
    enabled: bool
    access_status: str
    access_reviewed_at: datetime | None
    last_success_at: datetime | None
    last_search_at: datetime | None = None
    last_search_status: str | None = None
    found: int | None = None
    matched: int | None = None
    last_error: str | None
    retry_after: datetime | None


class BoardList(BaseModel):
    items: list[Board]
    total: int
    limit: int
    offset: int


def describe(source: Source, employer: str) -> Board:
    return Board(
        id=source.id, connector_type=source.connector_type, board_token=source.config_key,
        employer=employer, lever_location=source.lever_location, enabled=source.enabled, access_status=source.access_status,
        access_reviewed_at=source.access_reviewed_at, last_success_at=source.last_success_at,
        last_error=source.last_error, retry_after=source.retry_after,
    )


@router.get("")
def list_boards(
    db: Database, limit: int = Query(25, ge=1, le=100), offset: int = Query(0, ge=0),
) -> BoardList:
    query = select(Source, Employer.display_name).join(Employer).where(
        Source.connector_type.in_(boards.CONNECTORS),
    )
    rows = db.execute(query.order_by(Source.id.desc()).limit(limit).offset(offset)).all()
    items = {source.id: describe(source, name) for source, name in rows}
    latest = select(SourceResult).where(
        SourceResult.source_id.in_(items.keys()), SourceResult.started_at.is_not(None),
    ).distinct(SourceResult.source_id).order_by(
        SourceResult.source_id, SourceResult.started_at.desc(), SourceResult.run_id,
    )
    for result in db.scalars(latest):
        item = items[result.source_id]
        item.last_search_at = result.started_at
        item.last_search_status = result.status
        if result.status in ("succeeded", "partial"):
            item.found = result.counts.get("discovered")
            item.matched = sum(result.counts.get(key, 0) for key in ("new", "updated", "unchanged"))
    return BoardList(
        items=list(items.values()),
        total=db.scalar(select(func.count()).select_from(query.subquery())),
        limit=limit, offset=offset,
    )


@router.post("", status_code=201)
def register(body: Register, db: Database) -> Board:
    try:
        with db.begin():
            employer = Employer(
                display_name=body.employer,
                normalized_name=" ".join(body.employer.casefold().split()),
            )
            db.add(employer)
            db.flush()
            source = Source(
                connector_type=body.connector_type, config_key=body.board_token,
                lever_location=body.lever_location,
                employer_id=employer.id,
            )
            db.add(source)
            db.flush()
            return describe(source, employer.display_name)
    except IntegrityError:
        raise HTTPException(409, "This board is already registered.") from None


@router.patch("/{source_id}")
def toggle(source_id: int, body: Toggle, db: Database) -> Board:
    with db.begin():
        source = board(db, source_id)
        if body.enabled and (source.access_status != "verified" or not source.access_reviewed_at):
            raise HTTPException(409, "Review access and check the board first.")
        source.enabled = body.enabled
        return describe(source, db.get_one(Employer, source.employer_id).display_name)


@router.post("/{source_id}/check")
def check_board(source_id: int, body: Review, db: Database) -> Board:
    if not body.reviewed:
        raise HTTPException(400, "Confirm that this use of the board is permitted.")
    try:
        read_board(source_id, check=True)
    except BoardError as exc:
        status = 429 if exc.code in ("cooldown", "rate_limited") else 503
        raise HTTPException(status, "Board check failed. " + exc.code.replace("_", " ").capitalize()) from None
    source = board(db, source_id)
    return describe(source, db.get_one(Employer, source.employer_id).display_name)
