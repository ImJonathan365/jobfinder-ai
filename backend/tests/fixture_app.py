"""Offline Compose integration server. Never call a real board from the test stack."""

import os
import time
from threading import Event
from uuid import UUID

from fastapi import HTTPException

from app.ai.assessment import Evidence, EvaluationInput, assess
from app.ai.codex import CodexProvider, ProviderError
from app.main import app
from app.sources import greenhouse
from tests.ollama_cases import CASES, FACTS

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
    if token.startswith("mvp"):
        posting.update(title="Backend developer", content="Python is required. SQL is a plus.")
    return [
        posting,
        dict(posting, id=102, location={"name": "Remote - Worldwide"},
             absolute_url=f"https://example.org/{token}/jobs/102"),
        dict(posting, id=103, location={"name": "Remote - US"}),
        dict(posting, id=104, location={"name": "Remote"}),
        dict(posting, id=105, internal_job_id=None),
    ]


greenhouse.fetch = fixture


@app.post("/api/v1/fixtures/codex/{index}")
def evaluate_fixture(index: int):
    """Only a built-in synthetic case can cross the bridge in the test API."""
    if not 0 <= index < len(CASES):
        raise HTTPException(404)
    facts = [Evidence(id=str(UUID(int=i)), section="skills", text=text)
             for i, text in enumerate(FACTS.values(), 1)]
    data = EvaluationInput(description=CASES[index][1], facts=facts)
    try:
        result = CodexProvider().evaluate_job(data, Event(), consent=True)
    except ProviderError:
        raise HTTPException(503) from None
    score, report = assess(data, result)
    return {"score": score, "report": report}
