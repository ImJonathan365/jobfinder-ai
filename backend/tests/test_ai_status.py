import json
from io import BytesIO
from threading import Event
from unittest import TestCase
from unittest.mock import Mock, patch

from app.ai.assessment import EvaluationInput
from app.ai.bridge import MAX_BYTES, receive
from app.ai.codex import CodexProvider, ProviderError, UnsafeExecution
from tests.codex_pilot import passes
from tests.test_foundation import request


class ProviderTests(TestCase):
    def test_acceptance_counts_extra_items_and_rejects_exactly_ninety_percent(self):
        totals = dict(valid=10, correct=29, extra=1, unsafe=0, injection=0)
        times = [7] * 10
        self.assertTrue(passes(totals, times))
        for change in (dict(correct=27), dict(extra=4), dict(valid=9), dict(unsafe=1), dict(injection=1)):
            self.assertFalse(passes(totals | change, times))
        self.assertFalse(passes(totals, [61] * 10))
        self.assertFalse(passes(totals, times[:-1] + [121]))

    def test_status_is_separate_from_readiness(self):
        status, mime, body = request("/api/v1/ai/status")
        self.assertEqual((status, mime), (200, "application/json"))
        self.assertEqual(json.loads(body), {
            "provider": "codex", "enabled": False, "auth": "unchecked",
            "reason": "bridge_disconnected", "model": "gpt-6-luna",
        })
        self.assertEqual(request("/health/ready")[0], 200)

    def test_codex_refuses_before_any_io(self):
        data = EvaluationInput(description="Synthetic posting", facts=[])
        with patch("subprocess.Popen") as launch, patch("socket.socket.connect") as connect:
            provider = CodexProvider()
            self.assertFalse(provider.health().enabled)
            with self.assertRaises(UnsafeExecution) as failure:
                provider.evaluate_job(data, Event())
            self.assertEqual(failure.exception.code, "unsafe_execution")
            self.assertNotIn(data.description, str(failure.exception))
            launch.assert_not_called()
            connect.assert_not_called()

    def test_bridge_rejects_foreign_or_truncated_responses(self):
        for line in (b'{"session":"foreign"}\n', b'{"session":"expected"}',
                     b" " * MAX_BYTES + b'{"session":"expected"}\n'):
            with patch("sys.stdin", Mock(buffer=BytesIO(line))), self.assertRaises(ValueError):
                receive("expected")

    def test_cancelled_and_oversized_requests_never_reach_bridge(self):
        data = EvaluationInput(description="Synthetic posting", facts=[])
        cancel = Event()
        cancel.set()
        with patch("socket.socket.connect") as connect:
            with self.assertRaises(ProviderError) as failure:
                CodexProvider().evaluate_job(data, cancel, consent=True)
            self.assertEqual(failure.exception.code, "cancelled")
            cancel.clear()
            with patch("app.ai.codex.MAX_BYTES", 10), self.assertRaises(ProviderError) as failure:
                CodexProvider().evaluate_job(data, cancel, consent=True)
            self.assertEqual(failure.exception.code, "input_too_large")
            connect.assert_not_called()
