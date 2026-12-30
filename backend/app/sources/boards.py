"""Read employer-scoped public postings only. No credentials or form endpoints."""

import re
from typing import Literal, get_args
from urllib.parse import urlencode, urlsplit
from uuid import UUID

from app.jobs.schemas import JobImport
from app.sources import greenhouse
from app.sources.public import MAX_JOBS, BoardError, BoardReader, location_match, plain_text

Connector = Literal["greenhouse", "lever", "ashby"]
CONNECTORS = get_args(Connector)
TOKEN = r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}$"
PAGE_SIZE = 100


def fetch(kind: Connector, token: str, location: str | None, *, check: bool) -> list[dict]:
    if not re.fullmatch(TOKEN, token):
        raise BoardError("invalid_board")
    if kind == "greenhouse":
        return greenhouse.fetch(token, content=not check)
    if kind == "ashby":
        data = BoardReader("api.ashbyhq.com").get("/posting-api/job-board/" + token)
        if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
            raise BoardError("invalid_response")
        if len(data["jobs"]) > MAX_JOBS:
            raise BoardError("response_too_large")
        return data["jobs"]
    if kind != "lever":
        raise BoardError("invalid_board")
    reader = BoardReader("api.lever.co")
    rows = []
    limit = 1 if check else PAGE_SIZE
    for _ in range(5):
        params = {"mode": "json", "limit": limit, "skip": len(rows)}
        if location:
            params["location"] = location
        page = reader.get(f"/v0/postings/{token}?" + urlencode(params))
        if not isinstance(page, list) or len(page) > limit:
            raise BoardError("invalid_response")
        if rows:
            # Offset pagination can drift when the employer updates a large board.
            previous = {row["id"] for row in rows if isinstance(row, dict) and isinstance(row.get("id"), str)}
            if any(isinstance(row, dict) and isinstance(row.get("id"), str) and row["id"] in previous
                   for row in page):
                raise BoardError("incomplete_response")
        rows.extend(page)
        if check or len(page) < limit:
            return rows
    raise BoardError("incomplete_response")


def lever_description(row: dict) -> str:
    parts = [row.get("descriptionPlain", "")]
    sections = row.get("lists", [])
    if not isinstance(sections, list):
        raise ValueError("Invalid lists")
    for section in sections:
        if not isinstance(section, dict) or not isinstance(section.get("content"), str):
            raise ValueError("Invalid section")
        parts.extend([section.get("text", ""), plain_text(section["content"])])
    parts.append(row.get("additionalPlain") or "")
    if any(not isinstance(part, str) for part in parts):
        raise ValueError("Invalid description")
    return "\n\n".join(part.strip() for part in parts if part.strip())


def ashby_place(item: dict) -> str:
    if not isinstance(item, dict):
        raise ValueError("Invalid location")
    name = item.get("location") or ""
    if not isinstance(name, str):
        raise ValueError("Invalid location")
    address = item.get("address")
    if isinstance(address, dict):
        postal = address.get("postalAddress", address)
        if isinstance(postal, dict) and postal.get("addressCountry") in ("CR", "Costa Rica"):
            if "costa rica" not in name.casefold():
                return (name + ", Costa Rica").lstrip(", ")
    return name


def matching_place(kind: Connector, row: dict) -> str | None:
    if kind == "lever":
        categories = row.get("categories")
        if not isinstance(categories, dict):
            raise ValueError("Invalid categories")
        primary = categories.get("location") or ""
        extra = categories.get("allLocations", [])
        if not isinstance(primary, str) or not isinstance(extra, list):
            raise ValueError("Invalid locations")
        if row.get("country") == "CR" and "costa rica" not in primary.casefold():
            primary = (primary + ", Costa Rica").lstrip(", ")
        places = [primary, *extra]
    else:
        secondary = row.get("secondaryLocations", [])
        if not isinstance(secondary, list):
            raise ValueError("Invalid locations")
        places = [ashby_place(row), *(ashby_place(item) for item in secondary)]
    worldwide = None
    for place in places:
        if not isinstance(place, str):
            raise ValueError("Invalid location")
        if location_match(place.strip()):
            if "costa rica" in place.casefold():
                return place.strip()
            worldwide = place.strip()
    return worldwide


def normalize(kind: Connector, token: str, row: dict, employer: str) -> tuple[str, JobImport] | None:
    if kind == "greenhouse":
        return greenhouse.normalize(row, employer)
    if kind not in ("lever", "ashby"):
        raise ValueError("Unexpected connector")
    if not isinstance(row, dict) or not isinstance(row.get("id"), str):
        raise ValueError("Invalid posting")
    identifier = row["id"]
    if str(UUID(identifier)) != identifier:
        raise ValueError("Invalid identifier")
    if kind == "ashby":
        if not isinstance(row.get("isListed"), bool):
            raise ValueError("Missing visibility")
        if not row["isListed"]:
            return None
    place = matching_place(kind, row)
    if not place:
        return None
    lever = kind == "lever"
    host = "jobs.lever.co" if lever else "jobs.ashbyhq.com"
    link = row.get("hostedUrl" if lever else "jobUrl")
    if not isinstance(link, str):
        raise ValueError("Missing posting link")
    url = urlsplit(link)
    if url.hostname != host or url.path.rstrip("/") != f"/{token}/{identifier}":
        raise ValueError("Unexpected posting link")
    mode = str(row.get("workplaceType", "")).casefold().replace("-", "")
    if kind == "ashby" and mode in ("", "none", "unspecified") and row.get("isRemote") is True:
        mode = "remote"
    modes = {"onsite": "on_site", "remote": "remote", "hybrid": "hybrid"}
    return identifier, JobImport(
        title=row.get("text" if lever else "title"), employer=employer, source_url=link,
        location=place, work_mode=modes.get(mode, "unknown"),
        description_text=lever_description(row) if lever else row.get("descriptionPlain"),
    )
