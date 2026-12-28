"""The model classifies evidence. Only the local application assigns a score."""

import re
from collections import Counter
from fractions import Fraction
from typing import Annotated, Literal

from pydantic import Field

from app.core.validation import Input
from app.profile.schemas import FactId, ProfileData

RUBRIC = "requirements-70-30-v1"
Text = Annotated[str, Field(min_length=1, max_length=1200)]
FIELDS = {
    "skills": ("name", "evidence"),
    "experience": ("employer", "role", "dates", "highlights"),
    "education": ("institution", "program", "status", "dates"),
    "certifications": ("name", "issuer", "date", "status"),
    "languages": ("name", "level"),
    "projects": ("name", "evidence"),
}


class Requirement(Input):
    excerpt: Text
    category: Literal["mandatory", "desirable", "unclear"]
    status: Literal["met", "missing", "unknown"]
    fact_ids: list[FactId] = Field(max_length=10)
    rationale: Text


class Assessment(Input):
    summary: Text
    requirements: list[Requirement] = Field(max_length=50)
    uncertainties: list[Text] = Field(max_length=20)


class Evidence(Input):
    id: FactId
    section: str
    text: str = Field(min_length=1, max_length=2000)


class EvaluationInput(Input):
    description: str = Field(min_length=1, max_length=24000)
    facts: list[Evidence] = Field(max_length=80)


def redact(text: str) -> str:
    return re.sub(
        r"https?://\S+|(?<![\w.+-])[\w.+-]+@[\w.-]+|(?<!\w)\+?\d(?:[(). -]{0,3}\d){7,}(?!\w)",
        "[redacted]", text, flags=re.IGNORECASE,
    )


def prepare(profile: ProfileData, description: str) -> EvaluationInput:
    facts = []
    for section, allowed in FIELDS.items():
        for record in getattr(profile, section):
            if not record.confirmed_at:
                continue
            if section == "certifications" and record.status != "earned":
                continue
            fields = record.model_dump(include=set(allowed))
            text = redact("\n".join(f"{key}: {value}" for key, value in fields.items() if value))
            facts.append(Evidence(id=record.id, section=section, text=text))
    # Reject an oversized input instead of silently dropping requirements or facts.
    return EvaluationInput(description=redact(description), facts=facts)


def assess(data: EvaluationInput, raw: object) -> tuple[int, dict]:
    output = Assessment.model_validate(raw)
    known = {fact.id for fact in data.facts}
    seen = set()
    for req in output.requirements:
        if req.excerpt not in data.description or req.excerpt in seen:
            raise ValueError("Invalid requirement excerpt.")
        seen.add(req.excerpt)
        if not known.issuperset(req.fact_ids) or len(set(req.fact_ids)) != len(req.fact_ids):
            raise ValueError("Invalid evidence reference.")
        if req.status != "unknown" and not req.fact_ids:
            raise ValueError("A conclusion requires explicit evidence.")
    groups = Counter(r.category for r in output.requirements)
    met = Counter(r.category for r in output.requirements if r.status == "met")
    weights = {"mandatory": 70, "desirable": 30}
    total = sum(weight for group, weight in weights.items() if groups[group])
    points = sum(
        Fraction(weight * met[group], groups[group])
        for group, weight in weights.items() if groups[group]
    )
    score = round(points * 100 / total) if total else 0
    result = output.model_dump()
    result["insufficient_evidence"] = not total
    result["counts"] = dict(Counter(r.status for r in output.requirements))
    for index, req in enumerate(result["requirements"], start=1):
        req["id"] = f"R{index}"
    return score, result
