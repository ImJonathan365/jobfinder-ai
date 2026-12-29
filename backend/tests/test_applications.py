from concurrent.futures import ThreadPoolExecutor
from unittest import TestCase, skipUnless
from uuid import uuid4

from app.ai.bridge import FIXTURE
from tests.test_workspace import call, posting


@skipUnless(FIXTURE, "Requires the isolated Compose stack.")
class Applications(TestCase):
    def setUp(self):
        self.source = posting()
        self.job = "/jobs/" + str(call("POST", "/jobs/import", self.source)[1]["id"])
        self.path = self.job + "/application"
        self.record = dict(version=0, status="submitted", submitted_on="2025-01-05",
                           status_on="2025-01-05", notes="Synthetic note", resume_id=None)

    def save(self, **updates):
        return call("PUT", self.path, self.record | updates)

    def test_history_and_retry(self):
        self.assertEqual(call("GET", self.path), (200, None))
        code, first = self.save()
        self.assertEqual(code, 201, first)
        self.assertEqual(first["mode"], "manual")
        self.assertEqual(self.save(), (200, first))
        self.assertEqual(self.save(notes="Out of date")[0], 409)
        code, second = self.save(version=1, status="interview", status_on="2025-01-14")
        self.assertEqual((code, second["version"]), (200, 2))
        self.save(version=2, status="interview", status_on="2025-01-14", notes="Revised")
        path = f"/applications/{first['id']}/events"
        events = call("GET", path)[1]
        self.assertEqual([r["action"] for r in events], ["edited", "status_changed", "created"])
        self.assertEqual(events[2]["notes"], "Synthetic note")
        self.assertEqual(call("GET", path + "?limit=1&offset=1")[1], events[1:2])
        self.assertEqual(call("POST", path, {})[0], 405)
        self.assertEqual(call("POST", f"/applications/{first['id']}/submit", {})[0], 405)
        self.assertEqual(call("GET", path)[1], events)

    def test_job_state_and_listing(self):
        name = "Fixture " + str(uuid4())
        self.save()
        call("PATCH", self.job, {"tracking_status": "saved"})
        call("POST", "/jobs/import", dict(self.source, title=name))
        job = call("GET", self.job)[1]
        self.assertEqual((job["tracking_status"], job["application_status"]), ("saved", "submitted"))
        page = call("GET", "/applications?status=submitted&q=" + name[8:])[1]
        self.assertEqual(page["total"], 1)
        self.assertEqual(page["items"][0]["title"], name)
        self.assertNotIn("notes", page["items"][0])
        self.assertEqual(call("GET", "/applications?status=ready&q=" + name[8:])[1]["total"], 0)

    def test_strict_manual_input(self):
        for change in [dict(status="sending"), dict(mode="automatic"), dict(submitted_on=None),
                       dict(status_on="2025-02-29"), dict(status_on="2025-01-04"),
                       dict(status_on="2999-01-01"), dict(notes="x"*4001), dict(status="ready"),
                       dict(resume_id=str(uuid4())), dict(submitted_on=20250101)]:
            with self.subTest(change=list(change)):
                self.assertEqual(self.save(**change)[0], 422)
        self.assertIsNone(call("GET", self.path)[1])
        code, saved = self.save(status="pending_review", submitted_on=None, notes="x" * 4000)
        self.assertEqual(code, 201)
        self.assertEqual(len(saved["notes"]), 4000)
        self.assertEqual(call("GET", "/jobs/0/application")[0], 404)
        self.assertEqual(call("GET", "/applications/0/events")[0], 404)

    def test_concurrent_creation(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda text: self.save(notes=text)[0], ("First", "Second")))
        self.assertEqual(sorted(results), [201, 409])
        self.assertEqual(call("GET", self.path)[1]["version"], 1)
