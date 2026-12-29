"""Read published jobs only. Never follow links supplied in a board response."""

import ipaddress
import json
import re
import socket
import ssl
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from http.client import HTTPException, HTTPSConnection
from time import monotonic

HOSTS = {"boards-api.greenhouse.io", "api.lever.co", "api.ashbyhq.com"}
MAX_BYTES = 8 * 1024 * 1024
MAX_JOBS = 5000


class BoardError(Exception):
    def __init__(self, code: str, retry_seconds: int = 60):
        super().__init__(code)
        self.code = code
        self.retry_seconds = retry_seconds


class BoardConnection(HTTPSConnection):
    def connect(self) -> None:
        # Connect to the exact validated IP. TLS and the Host header use the original hostname.
        addresses = socket.getaddrinfo(self.host, 443, type=socket.SOCK_STREAM)
        ips = [ipaddress.ip_address(item[4][0]) for item in addresses]
        if not ips or any(not ip.is_global or ip.is_multicast for ip in ips):
            raise BoardError("unsafe_address")
        address = min(ips, key=lambda ip: ip.version)
        with socket.create_connection((str(address), 443), timeout=self.timeout) as sock:
            self.sock = ssl.create_default_context().wrap_socket(sock, server_hostname=self.host)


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


class BoardReader:
    """Share a byte and time budget across the pages of one read."""

    def __init__(self, host: str):
        if host not in HOSTS:
            raise BoardError("invalid_board")
        self.host = host
        self.remaining = MAX_BYTES
        self.deadline = monotonic() + 12

    def get(self, path: str) -> dict | list:
        remaining = self.deadline - monotonic()
        if remaining <= 0:
            raise BoardError("timeout")
        connection = BoardConnection(self.host, timeout=min(6, remaining))
        try:
            connection.request("GET", path, headers={
                "Accept": "application/json", "User-Agent": "JobFinderAI/0.7 (personal search)",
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
                if monotonic() > self.deadline:
                    raise BoardError("timeout")
                raw.extend(chunk)
                if len(raw) > self.remaining:
                    raise BoardError("response_too_large")
            if isinstance(response.length, int) and response.length > 0:
                raise BoardError("incomplete_response")
            self.remaining -= len(raw)
            return json.loads(raw.decode("utf-8"))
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


def plain_text(content: str) -> str:
    parser = PlainText()
    parser.feed(content)
    parser.close()
    return "\n".join(line.strip() for line in "".join(parser.parts).splitlines() if line.strip())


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
