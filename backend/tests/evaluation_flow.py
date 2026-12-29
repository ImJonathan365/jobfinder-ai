"""Exercise persisted evaluations only with the offline Podman bridge attached."""

import time
from unittest import TestCase
from uuid import uuid4

from app.ai.bridge import FIXTURE
from tests.test_workspace import call, posting


def wait_for_result(identifier):
    deadline = time.monotonic() + 25
    while time.monotonic() < deadline:
        code, row = call("GET", f"/evaluations/{identifier}")
        if code == 200 and row["status"] not in ("queued", "running", "cancelling"):
            return row
        time.sleep(0.15)
    raise AssertionError("Assessment did not finish")


def setup_fixture():
    if not FIXTURE or call("GET", "/ai/status")[1]["auth"] != "fixture":
        raise RuntimeError("Offline test bridge required")
    _, profile = call("GET", "/profile")
    data = profile["data"]
    for section in ("education", "experience", "certifications", "languages", "projects"):
        data[section] = []
    key = str(uuid4())
    data["skills"] = [{"id": key, "name": "Python", "evidence": "Built synthetic scripts."}]
    data["contact"]["email"] = "excluded@example.org"
    code, _ = call("PUT", "/profile", dict(profile, confirm_ids=[key]))
    if code != 200:
        raise RuntimeError("Could not save test profile")
    body = dict(posting(), title="Synthetic fit check", description_text="Python is required. SQL is a plus.")
    code, job = call("POST", "/jobs/import", body)
    if code != 201:
        raise RuntimeError("Could not create fixture job")
    return body, f"/jobs/{job['id']}", key


class EvaluationFlow(TestCase):
    def test_revision_consent_and_history(self):
        body, job, key = setup_fixture()
        url = job + "/evaluations"
        code, preview = call("GET", job + "/evaluation-input")
        self.assertEqual(code, 200, preview)
        self.assertNotIn("excluded@example.org", str(preview))
        start = {"input_hash": preview["input_hash"], "consent": True}
        self.assertEqual(call("POST", url, dict(start, consent=False))[0], 422)
        self.assertEqual(call("POST", url, dict(start, consent=1))[0], 422)
        self.assertEqual(call("POST", url, dict(start, input_hash="0" * 64))[0], 409)
        code, queued = call("POST", url, start)
        self.assertEqual(code, 202, queued)
        self.assertEqual(call("POST", url, start)[0], 409)
        row = wait_for_result(queued["id"])
        self.assertEqual(row["status"], "succeeded", row)
        self.assertEqual(row["score"], 70)
        self.assertEqual([f["id"] for f in row["result"]["evidence"]], [key])
        code, cached = call("POST", url, start)
        self.assertEqual((code, cached["cached"], cached["id"]), (200, True, row["id"]))
        board = call("GET", "/jobs?sort=score&min_score=70&q=Synthetic%20fit")[1]
        self.assertIn(row["job_id"], [item["id"] for item in board["items"]])
        self.assertEqual(call("GET", job)[1]["score"], 70)

        _, profile = call("GET", "/profile")
        profile["data"]["summary"]["text"] = str(uuid4())
        self.assertEqual(call("PUT", "/profile", profile)[0], 200)
        self.assertTrue(call("GET", url)[1][0]["stale"])
        self.assertIsNone(call("GET", job)[1]["score"])
        self.assertEqual(call("POST", url, start)[0], 409)

        for description, expected in [("Fixture stall", "cancelled"), ("Fixture quota", "failed")]:
            self.assertEqual(call("POST", "/jobs/import", dict(body, description_text=description))[0], 200)
            start["input_hash"] = call("GET", job + "/evaluation-input")[1]["input_hash"]
            code, row = call("POST", url, start)
            self.assertEqual(code, 202)
            if expected == "cancelled":
                time.sleep(0.5)
                self.assertEqual(call("POST", f"/evaluations/{row['id']}/cancel", {})[0], 200)
            done = wait_for_result(row["id"])
            self.assertEqual(done["status"], expected)
            self.assertIsNone(done["score"])
        self.assertEqual(done["error_code"], "quota_exhausted")
        self.assertEqual(len(call("GET", url)[1]), 3)
