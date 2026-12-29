"""Connection to a manually launched local runner. No engine access."""

import json
import secrets
import socket
from select import select
from threading import Event, Lock
from time import monotonic
from typing import Literal

from pydantic import BaseModel

from app.ai.assessment import Assessment, EvaluationInput, assess
from app.ai.bridge import ADDRESS, FIXTURE, MAX_BYTES, MODEL, verify_peer
from app.resumes.content import Content, DraftInput

_busy = Lock()


class ProviderStatus(BaseModel):
    provider: str
    enabled: bool
    auth: Literal["unchecked", "subscription", "fixture"]
    reason: str
    model: str = MODEL


class ProviderError(RuntimeError):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class UnsafeExecution(ProviderError):
    def __init__(self):
        super().__init__("unsafe_execution")


class CodexProvider:
    def health(self) -> ProviderStatus:
        with socket.socket(socket.AF_UNIX) as conn:
            conn.setblocking(False)
            if conn.connect_ex(ADDRESS) == 0:
                verify_peer(conn)
                return ProviderStatus(provider="codex", enabled=True, reason="ready",
                                      auth="fixture" if FIXTURE else "subscription")
        return ProviderStatus(
            provider="codex", enabled=False, auth="unchecked", reason="bridge_disconnected",
        )

    def evaluate_job(self, data: EvaluationInput, cancel: Event, *, consent: bool = False) -> Assessment:
        result = self._invoke("evaluate_job", data, cancel, consent)
        try:
            assess(data, result)
            return Assessment.model_validate(result)
        except ValueError:
            raise ProviderError("invalid_output") from None

    def draft_resume(self, data: DraftInput, cancel: Event, *, consent: bool = False) -> Content:
        result = self._invoke("draft_resume", data, cancel, consent)
        try:
            content = Content.model_validate(result)
            content.check(data)
            return content
        except ValueError:
            raise ProviderError("invalid_output") from None

    def _invoke(self, task: str, data: EvaluationInput, cancel: Event, consent: bool) -> dict:
        if consent is not True:
            raise UnsafeExecution()
        if cancel.is_set():
            raise ProviderError("cancelled")
        if not _busy.acquire(blocking=False):
            raise ProviderError("busy")
        try:
            return self._exchange(task, data, cancel)
        except OSError:
            raise ProviderError("provider_unavailable") from None
        except (ValueError, RecursionError):
            raise ProviderError("invalid_output") from None
        finally:
            _busy.release()

    def _exchange(self, task: str, data: EvaluationInput, cancel: Event) -> dict:
        operation = secrets.token_hex(16)
        request = {"id": operation, task: data.model_dump()}
        frame = json.dumps(request, ensure_ascii=False).encode() + b"\n"
        if len(frame) > MAX_BYTES:
            raise ProviderError("input_too_large")
        with socket.socket(socket.AF_UNIX) as conn:
            conn.settimeout(5)
            conn.connect(ADDRESS)
            verify_peer(conn)
            conn.sendall(frame)
            deadline = monotonic() + 180
            buffer = bytearray()
            stopping = False
            while not buffer.endswith(b"\n"):
                if cancel.is_set() and not stopping:
                    conn.shutdown(socket.SHUT_WR)
                    stopping = True
                    deadline = monotonic() + 10
                if monotonic() >= deadline:
                    raise ProviderError("timeout")
                if select([conn], [], [], 0.1)[0]:
                    chunk = conn.recv(65536)
                    if not chunk:
                        raise ProviderError("provider_unavailable")
                    buffer.extend(chunk)
                    if len(buffer) > MAX_BYTES:
                        raise ProviderError("invalid_output")
        reply = json.loads(buffer)
        if not isinstance(reply, dict) or reply.get("id") != operation:
            raise ProviderError("invalid_output")
        if reply.keys() == {"id", "error"}:
            code = reply["error"]
            if code == "unsafe_execution":
                raise UnsafeExecution()
            if code in ("cancelled", "timeout", "invalid_output", "quota_exhausted",
                        "auth_required", "rate_limited", "provider_unavailable"):
                raise ProviderError(code)
        if reply.keys() != {"id", "result"}:
            raise ProviderError("invalid_output")
        if cancel.is_set():
            raise ProviderError("cancelled")
        return reply["result"]
