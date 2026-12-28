"""Read published jobs only. Never follow links supplied in a board response."""

import ipaddress
import json
import re
import socket
import ssl
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from html import unescape
from html.parser import HTMLParser
from http.client import HTTPException, HTTPSConnection
from time import monotonic

from app.jobs.schemas import JobImport

HOST = "boards-api.greenhouse.io"
TOKEN = r"^[a-z0-9][a-z0-9_-]{0,79}$"
MAX_BYTES = 8 * 1024 * 1024
MAX_JOBS = 5000


class BoardError(Exception):
    def __init__(self, code: str, retry_seconds: int = 60):
        super().__init__(code)
        self.code = code
        self.retry_seconds = retry_seconds


class BoardConnection(HTTPSConnection):
    def connect(self) -> None:
        # Connect to the exact validated IP. TLS and the Host header use HOST.
        addresses = socket.getaddrinfo(HOST, 443, type=socket.SOCK_STREAM)
        ips = [ipaddress.ip_address(item[4][0]) for item in addresses]
        if not ips or any(not ip.is_global or ip.is_multicast for ip in ips):
            raise BoardError("unsafe_address")
        address = min(ips, key=lambda ip: ip.version)
        with socket.create_connection((str(address), 443), timeout=self.timeout) as sock:
            self.sock = ssl.create_default_context().wrap_socket(sock, server_hostname=HOST)


def retry_seconds(value: str | None) -> int:
    if value:
        try:
            if value.isascii() and value.isdecimal():
                return max(60, int(value))
            delta = parsedate_to_datetime(value) - datetime.now(UTC)
            return max(60, int(delta.total_seconds()) + 1)
        except (TypeError, ValueError, OverflowError):
            pass
    return 900


def fetch(token: str, *, content: bool = True) -> list[dict]:
    if not re.fullmatch(TOKEN, token):
        raise BoardError("invalid_board")
    path = f"/v1/boards/{token}/jobs"
    connection = BoardConnection(HOST, timeout=6)
    deadline = monotonic() + 12
    try:
        connection.request("GET", path + ("?content=true" if content else ""), headers={
            "Accept": "application/json", "User-Agent": "JobFinderAI/0.3 (personal search)",
        })
        response = connection.getresponse()
        if response.status == 429:
            raise BoardError("rate_limited", retry_seconds(response.getheader("Retry-After")))
        if response.status in (401, 403, 404) or 300 <= response.status < 400:
            raise BoardError("access_blocked")
        if response.status != 200:
            raise BoardError("provider_unavailable")
        if response.headers.get_content_type() != "application/json":
            raise BoardError("unexpected_response")
        raw = bytearray()
        while chunk := response.read1(65536):
            if monotonic() > deadline:
                raise BoardError("timeout")
            raw.extend(chunk)
            if len(raw) > MAX_BYTES:
                raise BoardError("response_too_large")
        payload = json.loads(raw.decode("utf-8"))
        if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
            raise BoardError("invalid_response")
        jobs = payload["jobs"]
        meta = payload.get("meta", {})
        if not isinstance(meta, dict) or meta.get("total", len(jobs)) != len(jobs):
            raise BoardError("incomplete_response")
        if len(jobs) > MAX_JOBS:
            raise BoardError("response_too_large")
        return jobs
    except TimeoutError:
        raise BoardError("timeout") from None
    except (OSError, HTTPException):
        raise BoardError("connection_failed") from None
    except (RecursionError, ValueError):
        raise BoardError("invalid_response") from None
    finally:
        connection.close()


class PlainText(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.hidden = False

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag in ("script", "style"):
            self.hidden = True
        if tag in ("p", "li", "br", "div", "h1", "h2", "h3", "h4"):
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style"):
            self.hidden = False

    def handle_data(self, data: str) -> None:
        if not self.hidden:
            self.parts.append(data)


def location_match(location: str) -> bool:
    text = location.casefold()
    if re.search(r"\b(except|excluding|excluded|excludes|outside|not in|excepto|excluye)\b", text):
        return False
    if re.search(r"\bcosta rica\b", text):
        return True
    return bool(re.fullmatch(
        r"(?:remote[\s,()/–-]+(?:worldwide|global|anywhere)|"
        r"(?:worldwide|global|anywhere)[\s,()/–-]+remote)[)]?", text,
    ))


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
    parser = PlainText()
    parser.feed(unescape(content))
    parser.close()
    description = "\n".join(line.strip() for line in "".join(parser.parts).splitlines() if line.strip())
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
