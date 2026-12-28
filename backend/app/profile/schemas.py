from datetime import datetime
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import BaseModel, Field, model_validator

from app.core.validation import Input, Link, Name, Notes, SourceText

FactId = Annotated[str, Field(pattern=r"^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$")]
Terms = Annotated[list[Name], Field(max_length=100)]


class Fact(Input):
    id: FactId = Field(default_factory=lambda: str(uuid4()))
    confirmed_at: str | None = None


class Contact(Fact):
    full_name: str = ""
    email: str = Field(default="", pattern=r"^$|^[^\s@]+@[^\s@]+\.[^\s@]+$")
    phone: str = ""
    location: str = ""
    website: Link | Literal[""] = ""


class Summary(Fact):
    text: Notes = ""


class Education(Fact):
    institution: Name
    program: Name
    status: Literal["graduated", "in_progress", "incomplete", "unknown"]
    dates: str = ""


class Experience(Fact):
    employer: Name
    role: Name
    dates: str = ""
    highlights: Notes = ""


class Certification(Fact):
    name: Name
    issuer: str = ""
    date: str = ""
    status: Literal["earned", "planned", "unknown"]


class Skill(Fact):
    name: Name
    evidence: Notes = ""


class Project(Skill):
    repository_url: Link | Literal[""] = ""


class Language(Fact):
    name: Name
    level: Name


class Preferences(Fact):
    country: Name = "Costa Rica"
    target_roles: Terms = []
    keywords: Terms = []
    locations: Terms = []
    work_modes: list[Literal["remote", "hybrid", "on_site"]] = Field(default=[], max_length=3)
    seniority: Terms = []
    employers: Terms = []
    exclusions: Terms = []
    salary: str = ""


class ProfileData(Input):
    contact: Contact
    summary: Summary
    education: list[Education] = Field(max_length=100)
    experience: list[Experience] = Field(max_length=100)
    certifications: list[Certification] = Field(max_length=100)
    skills: list[Skill] = Field(max_length=300)
    projects: list[Project] = Field(max_length=100)
    languages: list[Language] = Field(max_length=100)
    preferences: Preferences

    def facts(self) -> list[Fact]:
        return [
            self.contact, self.summary, self.preferences, *self.education,
            *self.experience, *self.certifications, *self.skills, *self.projects,
            *self.languages,
        ]


class ProfileView(Input):
    version: int = Field(ge=1)
    data: ProfileData


class ProfileUpdate(ProfileView):
    confirm_ids: list[FactId] = Field(default=[], max_length=1000)

    @model_validator(mode="after")
    def check_ids(self) -> "ProfileUpdate":
        facts = self.data.facts()
        ids = {fact.id for fact in facts}
        if len(ids) != len(facts) or not ids.issuperset(self.confirm_ids):
            raise ValueError("Record IDs must be unique and confirmations must reference records.")
        return self


class TemplateInput(Input):
    name: Name
    latex_template: SourceText
    reviewed: bool
    activate: bool = False


class TemplateSummary(BaseModel):
    id: int
    version: int
    name: str
    reviewed_at: datetime


class TemplateView(TemplateSummary):
    latex_template: str


class TemplateList(BaseModel):
    active_id: int | None
    items: list[TemplateSummary]
    total: int
    limit: int
    offset: int
