import re
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, field_validator


class Input(BaseModel):
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, str_max_length=300,
        hide_input_in_errors=True, strict=True,
    )

    @field_validator("*", mode="before")
    @classmethod
    def valid_text(cls, value: object) -> object:
        for item in value if isinstance(value, list) else [value]:
            if isinstance(item, str) and "\x00" in item:
                raise ValueError("Invalid text.")
        return value


def public_link(value: str) -> str:
    """Validate the link locally without DNS, requests or redirects."""
    if re.search(r"[\s\x00-\x1f\x7f\\]", value) or len(value.encode()) > 2048:
        raise ValueError("Use a valid HTTPS link.")
    url = urlsplit(value)
    host = url.hostname or ""
    if (
        url.scheme != "https" or url.username is not None or url.port not in (None, 443)
        or len(host) > 253
        or not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", host)
        or host.endswith((".localhost", ".local", ".internal", ".home.arpa"))
    ):
        raise ValueError("Use a public HTTPS link without credentials.")
    return value


def non_blank(value: str) -> str:
    if not value.strip():
        raise ValueError("Provide non-empty text.")
    return value


SourceText = Annotated[
    str, StringConstraints(strip_whitespace=False, max_length=100000), AfterValidator(non_blank),
]
Link = Annotated[str, Field(max_length=2048), AfterValidator(public_link)]
Name = Annotated[str, Field(min_length=1, max_length=300)]
Notes = Annotated[str, Field(max_length=10000)]
