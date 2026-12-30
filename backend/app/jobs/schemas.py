import re
from datetime import datetime
from typing import Literal
from urllib.parse import unquote_plus, urlsplit, urlunsplit

from pydantic import BaseModel, computed_field, field_validator, model_validator

from app.core.validation import Input, Link, Name, SourceText
from app.sources.public import location_match

Tracking = Literal[
    "new", "saved", "in_review", "applied", "interview",
    "offer", "rejected", "not_interested", "archived",
]
Mode = Literal["unknown", "remote", "hybrid", "on_site"]
Availability = Literal["unknown", "open", "closed"]


def canonical_url(value: str) -> str:
    url = urlsplit(value)
    parts = []
    for pair in url.query.split("&"):
        key = unquote_plus(pair.partition("=")[0]).lower()
        if pair and not key.startswith("utm_") and key not in {"fbclid", "gclid", "msclkid"}:
            parts.append(pair)
    # Preserve path case, listing IDs, repeated parameters and fragment-based routes.
    return urlunsplit(("https", url.hostname, url.path or "/", "&".join(parts), url.fragment))


class JobImport(Input):
    title: Name
    employer: Name
    location: str = ""
    work_mode: Mode = "unknown"
    description_text: SourceText
    source_url: Link

    @field_validator("source_url")
    @classmethod
    def listing_link(cls, value: str) -> str:
        url = urlsplit(canonical_url(value))
        if (url.path.lower().strip("/") in {"", "jobs", "careers", "vacancies"}
                and not url.query and not url.fragment):
            raise ValueError("Provide a direct listing link.")
        return value


class ManualImport(JobImport):
    external_competition: bool = False

    @model_validator(mode="after")
    def check_access(self):
        url = urlsplit(self.source_url)
        if url.hostname != "piep.dgsc.go.cr":
            return self
        if url.path.strip("/").casefold() == "puestosvacantes" and not url.query and not url.fragment:
            raise ValueError("Use a direct link to a specific external competition.")
        text = " ".join((self.title + " " + self.description_text).casefold().split())
        if not self.external_competition or re.search(
            r"\b(concursos? internos?|ascensos? (directos?|en sustituci[oó]n)|promoci[oó]n interna|"
            r"nombramientos? en sustituci[oó]n|solo (para )?personal interno|internal only|internal competition)\b",
            text,
        ):
            raise ValueError("Only confirmed external PIEP competitions can be imported.")
        return self


class TrackingUpdate(Input):
    tracking_status: Tracking


class JobSummary(BaseModel):
    id: int
    application_status: str | None
    score: int | None
    title: str
    employer: str
    location: str
    work_mode: Mode
    tracking_status: Tracking
    availability: Availability
    availability_checked_at: datetime | None
    first_seen_at: datetime
    last_seen_at: datetime
    source_url: str
    source: str

    @computed_field
    @property
    def remote_scope(self) -> str | None:
        if self.work_mode != "remote":
            return None
        if not location_match(self.location):
            return "unconfirmed"
        return "costa_rica" if "costa rica" in self.location.casefold() else "worldwide"


class Provenance(BaseModel):
    source: str
    source_url: str


class JobDetail(JobSummary):
    listings: list[Provenance]
    description_text: str
    content_revision: int


class JobList(BaseModel):
    items: list[JobSummary]
    total: int
    limit: int
    offset: int
