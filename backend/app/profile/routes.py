from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import Database
from app.profile.models import Profile, Revision, Template
from app.profile.schemas import (
    ProfileData, ProfileUpdate, ProfileView, TemplateInput, TemplateList, TemplateSummary, TemplateView,
)

router = APIRouter(prefix="/api/v1/profile", tags=["profile"])


def current(db: Session, profile: Profile) -> ProfileView:
    revision = db.get_one(Revision, profile.current_revision_id)
    return ProfileView(version=revision.version, data=ProfileData.model_validate(revision.data))


@router.get("")
def get_profile(db: Database) -> ProfileView:
    return current(db, db.get_one(Profile, 1))


@router.put("")
def save_profile(body: ProfileUpdate, db: Database) -> ProfileView:
    with db.begin():
        profile = db.get_one(Profile, 1, with_for_update=True)
        previous = current(db, profile)
        if previous.version != body.version:
            raise HTTPException(409, "This profile changed. Reload before saving again.")

        old = {fact.id: fact for fact in previous.data.facts()}
        now = datetime.now(UTC).isoformat()
        for fact in body.data.facts():
            saved = old.get(fact.id)
            # Only the server may issue or preserve a confirmation timestamp.
            fact.confirmed_at = saved.confirmed_at if saved else None
            if saved != fact:
                fact.confirmed_at = None
            if fact.id in body.confirm_ids and not fact.confirmed_at:
                fact.confirmed_at = now

        if previous.data == body.data:
            return previous
        revision = Revision(version=previous.version + 1, data=body.data.model_dump())
        db.add(revision)
        db.flush()
        profile.current_revision_id = revision.id
        return ProfileView(version=revision.version, data=body.data)


@router.get("/templates")
def templates(
    db: Database, limit: int = Query(25, ge=1, le=100), offset: int = Query(0, ge=0),
) -> TemplateList:
    rows = db.scalars(select(Template).order_by(Template.version.desc()).limit(limit).offset(offset))
    return TemplateList(
        items=[TemplateSummary.model_validate(row, from_attributes=True) for row in rows],
        active_id=db.get_one(Profile, 1).current_template_id,
        total=db.scalar(select(func.count(Template.id))), limit=limit, offset=offset,
    )


@router.post("/templates", status_code=201)
def create_template(body: TemplateInput, db: Database) -> TemplateView:
    if not body.reviewed:
        raise HTTPException(400, "Review the template before saving it.")
    with db.begin():
        profile = db.get_one(Profile, 1, with_for_update=True)
        latest = db.scalar(select(func.max(Template.version))) or 0
        template = Template(
            version=latest + 1, name=body.name, latex_template=body.latex_template,
            reviewed_at=datetime.now(UTC),
        )
        db.add(template)
        db.flush()
        if body.activate:
            profile.current_template_id = template.id
        return TemplateView.model_validate(template, from_attributes=True)


@router.get("/templates/{template_id}")
def get_template(template_id: int, db: Database) -> TemplateView:
    template = db.get(Template, template_id)
    if not template:
        raise HTTPException(404, "Template not found.")
    return TemplateView.model_validate(template, from_attributes=True)


@router.patch("/templates/{template_id}/activate")
def activate(template_id: int, db: Database) -> TemplateView:
    with db.begin():
        profile = db.get_one(Profile, 1, with_for_update=True)
        template = get_template(template_id, db)
        profile.current_template_id = template.id
        return template
