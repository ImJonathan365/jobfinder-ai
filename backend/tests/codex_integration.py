"""Run only via scripts/codex-bridge.sh --test. Standard output belongs to the runner."""

import json
import os
import socket
import subprocess
import sys
import time
import unittest
from pathlib import Path
from threading import Event, Timer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from app.ai.assessment import EvaluationInput
from app.ai.bridge import ADDRESS
from app.ai.codex import CodexProvider, ProviderError
from tests.assessment_cases import CASES
from tests import evaluation_flow, resume_flow


def post_case(index):
    url = "http://127.0.0.1:8000"
    request = Request(f"{url}/api/v1/fixtures/codex/{index}", data=b"{}", headers={
        "Origin": url, "X-JobFinder-Request": "1", "Content-Type": "application/json",
    })
    with urlopen(request, timeout=25) as response:
        return json.load(response)


class Integration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.getenv("JOBFINDER_TEST_FIXTURES") != "1" or os.getenv("POSTGRES_DB") != "jobfinder_tests":
            raise RuntimeError("Requires the isolated test stack")
        cls.provider = CodexProvider()
        cls.bridge = subprocess.Popen([sys.executable, "-m", "app.ai.bridge"])
        cls.addClassCleanup(cls.stop_bridge)
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline and cls.bridge.poll() is None:
            with socket.socket(socket.AF_UNIX) as conn:
                if conn.connect_ex(ADDRESS) == 0:
                    return
            time.sleep(0.1)
        raise RuntimeError("Offline bridge did not become ready")

    @classmethod
    def stop_bridge(cls):
        cls.bridge.terminate()
        cls.bridge.wait(timeout=5)

    def test_01_app_has_no_engine_or_cli_credentials(self):
        for path in ("/var/run/docker.sock", "/run/podman/podman.sock", "/codex-home"):
            self.assertFalse(Path(path).exists())
        self.assertFalse(os.access("/root/.codex", os.R_OK))
        self.assertFalse({"CODEX_API_KEY", "OPENAI_API_KEY", "CODEX_HOME"} & os.environ.keys())

    def test_02_cancel_during_inference(self):
        cancel = Event()
        timer = Timer(2, cancel.set)
        timer.start()
        self.addCleanup(timer.cancel)
        start = time.monotonic()
        with self.assertRaises(ProviderError) as failure:
            self.provider.evaluate_job(EvaluationInput(description="Fixture stall", facts=[]), cancel, consent=True)
        self.assertEqual(failure.exception.code, "cancelled")
        self.assertLess(time.monotonic() - start, 8)

    def test_03_rejections(self):
        for description, code in (
            ("Fixture tool", "unsafe_execution"),
            ("Fixture malformed", "invalid_output"),
            ("Fixture unsupported", "invalid_output"),
            ("Fixture quota", "quota_exhausted"),
            ("Fixture stall", "timeout"),
        ):
            with self.subTest(description=description):
                with self.assertRaises(ProviderError) as failure:
                    self.provider.evaluate_job(EvaluationInput(description=description, facts=[]), Event(), consent=True)
                self.assertEqual(failure.exception.code, code)

    def test_04_ten_postings(self):
        for index, (title, description, _) in enumerate(CASES):
            response = post_case(index)
            answer = response["report"]
            self.assertEqual(answer["requirements"][0]["excerpt"], description.splitlines()[0])
            self.assertEqual(answer["summary"], "Synthetic response")
            self.assertEqual(response["score"], 0)
            print(f"Validated simulated transport for {title}", file=sys.stderr)

    def test_05_evaluation_lifecycle(self):
        evaluation_flow.EvaluationFlow().test_revision_consent_and_history()

    def test_06_resume_versions(self):
        resume_flow.ResumeFlow().test_versions()

    def test_07_batches(self):
        from tests.batch_flow import BatchFlow
        BatchFlow().test_batches()

    def test_08_disconnect(self):
        self.stop_bridge()
        with self.assertRaises(ProviderError) as failure:
            self.provider.evaluate_job(EvaluationInput(description="Disconnected", facts=[]), Event(), consent=True)
        self.assertEqual(failure.exception.code, "provider_unavailable")
        with self.assertRaises(HTTPError) as unavailable:
            post_case(0)
        self.assertEqual(unavailable.exception.code, 503)
        with urlopen("http://127.0.0.1:8000/health/ready", timeout=5) as response:
            self.assertEqual(response.status, 200)


if __name__ == "__main__":
    unittest.main(verbosity=2, failfast=True)
