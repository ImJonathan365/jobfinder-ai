"""Live worker and database with the isolated loopback provider only."""

import time
from unittest import TestCase

from tests.evaluation_flow import setup_fixture
from tests.test_workspace import call, posting

BASE = "/evaluation-batches"


def item(path):
    preview = call("GET", path + "/evaluation-input")[1]
    return {"job_id": int(path.split("/")[-1]), "input_hash": preview["input_hash"]}


def extra(description):
    code, job = call("POST", "/jobs/import", dict(posting(), description_text=description))
    assert code == 201
    return item(f"/jobs/{job['id']}")


def wait_for(predicate):
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        batch = call("GET", BASE + "/latest")[1]
        if predicate(batch):
            return batch
        time.sleep(0.1)
    raise AssertionError(batch)


class BatchFlow(TestCase):
    def test_batches(self):
        _, path, _ = setup_fixture()
        first = item(path)
        stall = extra("Fixture stall")
        quota = extra("Fixture quota")
        last = extra("Python is required. SQL is a plus.")
        body = dict(items=[first, stall, last], consent=True, max_calls=3)
        self.assertEqual(call("POST", BASE, body)[0], 202)
        active = wait_for(lambda b: b["items"][1]["status"] == "running")
        self.assertEqual(call("POST", BASE, body)[0], 409)
        self.assertEqual(call("POST", BASE + "/" + active["id"] + "/cancel", {})[0], 200)
        batch = wait_for(lambda b: b["status"] == "cancelled")
        self.assertEqual([i["status"] for i in batch["items"]], ["succeeded", "cancelled", "skipped"])
        self.assertEqual(call("GET", path)[1]["score"], 70)
        self.assertTrue(call("GET", path + "/evaluation-input")[1]["cached"])
        self.assertEqual(call("POST", BASE, dict(body, items=[first, quota, last]))[0], 202)
        batch = wait_for(lambda b: b["status"] == "failed")
        self.assertEqual(batch["attempted"], 1)
        self.assertEqual(batch["items"][0]["status"], "reused")
        self.assertEqual(batch["items"][1]["reason"], "quota_exhausted")
        self.assertEqual(call("GET", f"/jobs/{last['job_id']}/evaluations")[1], [])
        changed = dict(stall, input_hash="0" * 64)
        self.assertEqual(call("POST", BASE, dict(body, items=[changed, first, last], max_calls=0))[0], 202)
        batch = wait_for(lambda b: b["status"] == "completed")
        self.assertEqual([i["reason"] for i in batch["items"]], ["review_required", None, "call_limit"])
        self.assertEqual(batch["attempted"], 0)
        next_job = extra("Python is required. SQL is a plus.")
        self.assertEqual(call("POST", BASE, dict(body, items=[first, last, next_job], max_calls=2))[0], 202)
        batch = wait_for(lambda b: b["status"] == "completed")
        self.assertEqual([i["status"] for i in batch["items"]], ["reused", "succeeded", "succeeded"])
        self.assertEqual(batch["attempted"], 2)
