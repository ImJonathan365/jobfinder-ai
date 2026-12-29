"""Only the isolated test stack may connect to the offline Codex runner."""

import json
import os
import secrets
import socket
from select import select
from threading import Event, Lock
from time import monotonic
from typing import Literal

from pydantic import BaseModel

from app.ai.assessment import Assessment, EvaluationInput, assess
from app.ai.bridge import ADDRESS, MAX_BYTES, verify_peer

_busy = Lock()


class ProviderStatus(BaseModel):
    provider: str
    enabled: bool
    auth: Literal["unchecked"]
    reason: str


class ProviderError(RuntimeError):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class UnsafeExecution(ProviderError):
    def __init__(self):
        super().__init__("unsafe_execution")


class CodexProvider:
    def health(self) -> ProviderStatus:
        return ProviderStatus(
            provider="codex", enabled=False, auth="unchecked", reason="offline_only",
        )

    def evaluate_job(self, data: EvaluationInput, cancel: Event) -> Assessment:
        if os.getenv("JOBFINDER_TEST_FIXTURES") != "1" or os.getenv("POSTGRES_DB") != "jobfinder_tests":
            raise UnsafeExecution()
        if cancel.is_set():
            raise ProviderError("cancelled")
        if not _busy.acquire(blocking=False):
            raise ProviderError("busy")
        try:
            return self._evaluate(data, cancel)
        except OSError:
            raise ProviderError("provider_unavailable") from None
        except (ValueError, RecursionError):
            raise ProviderError("invalid_output") from None
        finally:
            _busy.release()

    def _evaluate(self, data: EvaluationInput, cancel: Event) -> Assessment:
        operation = secrets.token_hex(16)
        request = {"id": operation, "evaluate_job": data.model_dump()}
        frame = json.dumps(request, ensure_ascii=False).encode() + b"\n"
        if len(frame) > MAX_BYTES:
            raise ProviderError("input_too_large")
        with socket.socket(socket.AF_UNIX) as conn:
            conn.settimeout(5)
            conn.connect(ADDRESS)
            verify_peer(conn)
            conn.sendall(frame)
            deadline = monotonic() + 130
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
        assess(data, reply["result"])
        return Assessment.model_validate(reply["result"])
