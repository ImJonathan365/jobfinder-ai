import os
import time
from datetime import datetime, timedelta
from unittest import TestCase, skipUnless
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import engine
from app.jobs.models import Source
from app.search.service import ZONE, daily_trigger, queue_run, recover
from app.sources import greenhouse, public
from tests.test_workspace import call


class ConnectorTests(TestCase):
    def test_scope(self):
        for place in ("Costa Rica", "Remote - Costa Rica", "Remote (Worldwide)", "Global Remote"):
            self.assertTrue(greenhouse.location_match(place), place)
        for place in ("Remote", "Remote - LATAM", "San Jose", "Remote - US only",
                      "Worldwide except Costa Rica", "Costa Rican office abroad"):
            self.assertFalse(greenhouse.location_match(place), place)

    def test_invalid_tokens_and_private_dns(self):
        with patch("socket.getaddrinfo", return_value=[(None, None, None, None, ("127.0.0.1", 443))]):
            with self.assertRaisesRegex(greenhouse.BoardError, "unsafe_address"):
                greenhouse.fetch("test")
            with self.assertRaisesRegex(greenhouse.BoardError, "invalid_board"):
                greenhouse.fetch("test/../../other")

    def test_redirects_limits_and_malformed_payloads(self):
        with patch.object(public, "BoardConnection") as connection:
            response = connection.return_value.getresponse.return_value
            for status, code in [(302, "access_blocked"), (403, "access_blocked"),
                                 (429, "rate_limited"), (503, "provider_unavailable")]:
                response.status = status
                response.getheader.return_value = "600"
                with self.assertRaisesRegex(greenhouse.BoardError, code) as error:
                    greenhouse.fetch("fixture")
                if status == 429:
                    self.assertEqual(error.exception.retry_seconds, 600)
            response.status = 200
            response.headers.get_content_type.return_value = "application/json"
            for payload, code in [(b'{"jobs":[],"meta":{"total":4}}', "incomplete_response"),
                                  (b'bad', "invalid_response"),
                                  (b'a' * (public.MAX_BYTES + 1), "response_too_large")]:
                response.read1.side_effect = [payload, b""]
                with self.assertRaisesRegex(greenhouse.BoardError, code):
                    greenhouse.fetch("fixture")
            response.length = 1
            response.read1.side_effect = [b'{"jobs":[]}', b""]
            with self.assertRaisesRegex(public.BoardError, "incomplete_response"):
                greenhouse.fetch("fixture")
            connection.return_value.request.assert_called_with(
                "GET", "/v1/boards/fixture/jobs?content=true",
                headers={"Accept": "application/json", "User-Agent": "JobFinderAI/0.7 (personal search)"},
            )

    def test_no_schedule_replay(self):
        now = datetime(2026, 8, 20, 8, 45, tzinfo=ZONE)
        trigger = daily_trigger(now.time(), now)
        self.assertEqual(trigger.get_next_fire_time(None, now), now + timedelta(days=1))
        restart = now + timedelta(days=4, minutes=1)
        future = daily_trigger(now.time(), restart)
        self.assertEqual(future.get_next_fire_time(None, restart), now + timedelta(days=5))


def wait_for(run_id: str, states: set[str]) -> dict:
    for _ in range(100):
        _, run = call("GET", "/search-runs/" + run_id)
        if run["status"] in states:
            return run
        time.sleep(0.05)
    raise AssertionError(run)


@skipUnless(
    os.environ.get("POSTGRES_DB") == "jobfinder_tests" and os.environ.get("JOBFINDER_TEST_FIXTURES") == "1",
    "Use compose.test.yaml",
)
class SearchTests(TestCase):
    def setUp(self):
        self.prefix = uuid4().hex[:10]

    def register(self, kind="good", enable=True):
        token = kind + self.prefix
        status, source = call("POST", "/sources", {
            "connector_type": "greenhouse", "board_token": token, "employer": "Fixture " + token,
        })
        self.assertEqual(status, 201, source)
        path = "/sources/" + str(source["id"])
        self.addCleanup(call, "PATCH", path, {"enabled": False})
        if enable:
            self.assertEqual(call("POST", path + "/check", {"reviewed": True})[0], 200)
            self.assertEqual(call("PATCH", path, {"enabled": True})[0], 200)
        return path, token

    def test_review_gate(self):
        path, _ = self.register("denied", False)
        self.assertEqual(call("PATCH", path, {"enabled": True})[0], 409)
        self.assertEqual(call("POST", path + "/check", {"reviewed": False})[0], 400)
        self.assertEqual(call("POST", path + "/check", {"reviewed": True})[0], 503)
        self.assertEqual(call("PATCH", path, {"enabled": True})[0], 409)
        self.assertEqual(call("POST", "/search-runs", {})[0], 409)

    def test_partial_results_and_repeat_import(self):
        path, token = self.register()
        bad, _ = self.register("limited")
        status, run = call("POST", "/search-runs", {})
        self.assertEqual(status, 202, run)
        result = wait_for(run["id"], {"partial"})
        self.assertEqual(result["counts"]["new"], 2)
        self.assertEqual(result["counts"]["filtered"], 3)
        self.assertEqual(result["source_results"][1]["error_code"], "rate_limited")
        directory = {item["id"]: item for item in call("GET", "/sources")[1]["items"]}
        ok, failed = [directory[row["source_id"]] for row in result["source_results"]]
        self.assertEqual(ok["found"], result["source_results"][0]["counts"]["discovered"])
        self.assertEqual(ok["matched"], 2)
        self.assertTrue(ok["last_search_at"])
        self.assertEqual(failed["last_search_status"], "failed")
        self.assertIsNone(failed["found"])
        self.assertEqual(call("POST", bad + "/check", {"reviewed": True})[0], 429)
        call("PATCH", bad, {"enabled": False})
        with Session(engine) as db, db.begin():
            db.scalar(select(Source).where(Source.config_key == token)).retry_after = None
        _, run = call("POST", "/search-runs", {})
        repeated = wait_for(run["id"], {"succeeded"})
        self.assertEqual(repeated["counts"]["unchanged"], 2)
        jobs = call("GET", "/jobs?source=greenhouse&q=" + token)[1]
        self.assertEqual(jobs["total"], 2)
        job = call("GET", "/jobs/" + str(jobs["items"][0]["id"]))[1]
        self.assertEqual(job["description_text"], "Synthetic fixture")
        self.assertEqual(call("GET", "/search-runs/" + result["id"])[1], result)

    def test_cancel_and_reject_overlap(self):
        self.register()
        self.register("slow")
        _, run = call("POST", "/search-runs", {})
        path = "/search-runs/" + run["id"]
        for _ in range(50):
            if call("GET", path)[1]["counts"]["new"] == 2:
                break
            time.sleep(0.05)
        self.assertEqual(call("POST", "/search-runs", {})[0], 409)
        self.assertEqual(call("POST", path + "/cancel", {})[0], 202)
        result = wait_for(run["id"], {"cancelled"})
        self.assertEqual(result["counts"]["new"], 2)
        self.assertEqual(call("POST", path + "/cancel", {})[1], result)

    def test_cross_source_tracking(self):
        _, token = self.register()
        original = {
            "source_url": f"https://example.org/{token}/jobs/101",
            "title": "Manual fixture", "description_text": "Sample", "employer": "Sample",
        }
        _, manual = call("POST", "/jobs/import", original)
        path = "/jobs/" + str(manual["id"])
        call("PATCH", path, {"tracking_status": "saved"})
        _, run = call("POST", "/search-runs", {})
        result = wait_for(run["id"], {"succeeded"})
        self.assertEqual(result["counts"]["updated"], 1)
        detail = call("GET", path)[1]
        self.assertEqual(detail["tracking_status"], "saved")
        self.assertEqual(len(detail["listings"]), 2)
        self.assertEqual(call("GET", "/jobs?q=" + token)[1]["total"], 2)

    def test_schedule_settings_and_recovery(self):
        self.register()
        self.addCleanup(call, "PATCH", "/settings", {"schedule_enabled": False})
        self.assertEqual(call("PATCH", "/settings", {"daily_time": "24:00"})[0], 422)
        at = (datetime.now(ZONE) + timedelta(hours=2)).strftime("%H:%M")
        _, settings = call("PATCH", "/settings", {"daily_time": at, "schedule_enabled": True})
        self.assertEqual(settings["timezone"], "America/Costa_Rica")
        self.assertGreater(datetime.fromisoformat(settings["next_run"]), datetime.now(ZONE))
        run_id, _ = queue_run("scheduled")
        recover()
        self.assertEqual(call("GET", "/search-runs/" + str(run_id))[1]["status"], "interrupted")
