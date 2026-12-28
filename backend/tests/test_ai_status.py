import json
from threading import Event
from unittest import TestCase
from unittest.mock import patch

from app.ai.assessment import EvaluationInput
from app.ai.codex import CodexProvider, UnsafeExecution
from tests.test_foundation import request


class ProviderTests(TestCase):
    def test_status_is_separate_from_readiness(self):
        status, mime, body = request("/api/v1/ai/status")
        self.assertEqual((status, mime), (200, "application/json"))
        self.assertEqual(json.loads(body), {
            "provider": "codex", "enabled": False, "auth": "unchecked",
            "reason": "sandbox_unavailable",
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
