"""Codex stays offline until the runner passes the isolation gate."""

from threading import Event
from typing import Literal

from pydantic import BaseModel

from app.ai.assessment import Assessment, EvaluationInput


class ProviderStatus(BaseModel):
    provider: str
    enabled: bool
    auth: Literal["unchecked"]
    reason: str


class UnsafeExecution(RuntimeError):
    code = "unsafe_execution"


class CodexProvider:
    def health(self) -> ProviderStatus:
        return ProviderStatus(
            provider="codex", enabled=False, auth="unchecked", reason="sandbox_unavailable",
        )

    def evaluate_job(self, data: EvaluationInput, cancel: Event) -> Assessment:
        raise UnsafeExecution("Codex is disabled pending isolation verification.")
