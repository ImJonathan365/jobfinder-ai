import re
from html import unescape

from app.jobs.schemas import JobImport
from app.sources.public import MAX_JOBS, BoardError, BoardReader, location_match, plain_text

TOKEN = r"^[a-z0-9][a-z0-9_-]{0,79}$"


def fetch(token: str, *, content: bool = True) -> list[dict]:
    if not re.fullmatch(TOKEN, token):
        raise BoardError("invalid_board")
    path = f"/v1/boards/{token}/jobs"
    payload = BoardReader("boards-api.greenhouse.io").get(path + ("?content=true" if content else ""))
    if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
        raise BoardError("invalid_response")
    jobs = payload["jobs"]
    meta = payload.get("meta", {})
    if not isinstance(meta, dict) or meta.get("total", len(jobs)) != len(jobs):
        raise BoardError("incomplete_response")
    if len(jobs) > MAX_JOBS:
        raise BoardError("response_too_large")
    return jobs


def normalize(raw: dict, employer: str) -> tuple[str, JobImport] | None:
    if not isinstance(raw, dict) or type(raw.get("id")) is not int or raw["id"] <= 0:
        raise ValueError("Invalid posting")
    # Greenhouse prospect forms are not vacancies.
    if "internal_job_id" in raw and raw["internal_job_id"] is None:
        return None
    location = raw.get("location")
    place = location.get("name") if isinstance(location, dict) else None
    if not isinstance(place, str) or not place.strip():
        return None
    place = place.strip()
    if not location_match(place):
        return None
    content = raw.get("content")
    if not isinstance(content, str) or len(content) > 500000:
        raise ValueError("Missing or oversized description")
    description = plain_text(unescape(content))
    mode = "unknown"
    if re.search(r"\bhybrid\b", place, re.I):
        mode = "hybrid"
    elif re.search(r"\b(remote|remoto)\b", place, re.I):
        mode = "remote"
    elif re.search(r"\bon[- ]site\b", place, re.I):
        mode = "on_site"
    return str(raw["id"]), JobImport(
        title=raw.get("title"), location=place, employer=employer, work_mode=mode,
        description_text=description, source_url=raw.get("absolute_url"),
    )
