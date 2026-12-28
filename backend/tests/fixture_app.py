"""Offline Compose integration server. Never call a real board from the test stack."""

import os
import time

from app.main import app
from app.sources import greenhouse

if os.environ.get("POSTGRES_DB") != "jobfinder_tests" or os.environ.get("JOBFINDER_TEST_FIXTURES") != "1":
    raise RuntimeError("Fixture server requires the isolated test database.")


def fixture(token: str, *, content: bool = True) -> list[dict]:
    if token.startswith("denied"):
        raise greenhouse.BoardError("access_blocked")
    if not content:
        return []
    if token.startswith("slow"):
        time.sleep(2)
    if token.startswith("limited"):
        raise greenhouse.BoardError("rate_limited", 120)
    posting = {
        "id": 101, "title": "Synthetic job " + token, "location": {"name": "San José, Costa Rica"},
        "absolute_url": f"https://example.org/{token}/jobs/101",
        "content": "&lt;p&gt;Synthetic fixture&lt;/p&gt;&lt;script&gt;ignored&lt;/script&gt;",
    }
    return [
        posting,
        dict(posting, id=102, location={"name": "Remote - Worldwide"},
             absolute_url=f"https://example.org/{token}/jobs/102"),
        dict(posting, id=103, location={"name": "Remote - US"}),
        dict(posting, id=104, location={"name": "Remote"}),
        dict(posting, id=105, internal_job_id=None),
    ]


greenhouse.fetch = fixture
