"""Validate structured drafts and bind every entry to an immutable profile revision."""

import re
from typing import Literal

from pydantic import Field, model_validator

from app.ai.assessment import EvaluationInput
from app.core.validation import Input, Name
from app.profile.schemas import FactId, ProfileData

Language = Literal["en", "es"]
HEADINGS = {
    "experience": ("Professional experience", "Experiencia profesional"),
    "skills": ("Skills", "Habilidades"),
    "projects": ("Projects", "Proyectos"),
    "education": ("Education", "Educación"),
    "certifications": ("Certifications", "Certificaciones"),
    "languages": ("Languages", "Idiomas"),
}
EDUCATION = {
    "graduated": ("Graduated", "Graduado"),
    "in_progress": ("In progress", "En curso"),
    "incomplete": ("Incomplete", "Sin completar"),
    "unknown": ("Completion unverified", "Finalización sin verificar"),
}


class DraftInput(EvaluationInput):
    language: Language


class Entry(Input):
    fact_id: FactId
    title: Name
    detail: str = Field(max_length=900)


class Content(Input):
    entries: list[Entry] = Field(min_length=1, max_length=80)

    @model_validator(mode="after")
    def unique(self) -> "Content":
        if len({entry.fact_id for entry in self.entries}) != len(self.entries):
            raise ValueError("Each fact may be used once.")
        return self

    def check(self, data: EvaluationInput) -> None:
        facts = {fact.id: fact for fact in data.facts}
        for entry in self.entries:
            fact = facts.get(entry.fact_id)
            if not fact:
                raise ValueError("Unknown fact.")
            text = entry.title + " " + entry.detail
            if re.search(r"[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]|https?://|@", text, re.I):
                raise ValueError("Use plain text without links or contact details.")
            if not set(re.findall(r"\d+", text)) <= set(re.findall(r"\d+", fact.text)):
                raise ValueError("Unsupported number.")


def document(profile: ProfileData, language: Language, content: Content) -> dict:
    """Join protected fields locally and keep their source values out of model control."""
    contact = profile.contact
    if not contact.full_name or not contact.confirmed_at:
        raise ValueError("Confirm contact information first.")
    locale = int(language == "es")
    facts = {f.id: (section, f) for section in HEADINGS for f in getattr(profile, section)
             if f.confirmed_at and (section != "certifications" or f.status == "earned")}
    groups = {}
    for entry in content.entries:
        section, fact = facts[entry.fact_id]
        context = []
        if section == "experience":
            context = [fact.employer, fact.dates]
        elif section == "education":
            context = [fact.institution, EDUCATION[fact.status][locale], fact.dates]
        elif section == "certifications":
            context = [fact.issuer, fact.date]
        elif section == "projects":
            context = [fact.repository_url]
        heading = HEADINGS[section][locale]
        groups.setdefault(heading, []).append({
            **entry.model_dump(), "context": " · ".join(item for item in context if item),
        })
    return {
        "name": contact.full_name,
        "contact": " · ".join(v for v in (contact.location, contact.phone, contact.email, contact.website) if v),
        "sections": [{"heading": key, "entries": rows} for key, rows in groups.items()],
    }
