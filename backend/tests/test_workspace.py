import json
import os
from concurrent.futures import ThreadPoolExecutor
from unittest import TestCase, skipUnless
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

from sqlalchemy import select

from app.core.database import engine
from app.profile.models import Revision

ORIGIN = "http://127.0.0.1:8000"


def call(method, path, body=None, *, headers=True):
    req = Request(
        ORIGIN + "/api/v1" + path, method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Origin": ORIGIN, "Content-Type": "application/json",
                 "X-JobFinder-Request": "1"} if headers else {},
    )
    try:
        response = urlopen(req, timeout=8)
    except HTTPError as exc:
        response = exc
    with response:
        return response.status, json.load(response)


def posting():
    return dict(
        title="Synthetic test position", employer="Fixture employer",
        source_url=f"https://Jobs.example.org:443/jobs?id={uuid4()}&utm_source=test",
        location="San José", work_mode="hybrid",
        description_text="Synthetic text only. <script>example</script>",
    )


@skipUnless(
    os.environ.get("POSTGRES_DB") == "jobfinder_tests" and os.environ.get("JOBFINDER_TEST_FIXTURES") == "1",
    "Use compose.test.yaml",
)
class WorkspaceTests(TestCase):
    def test_profile_revisions_and_confirmations(self):
        _, original = call("GET", "/profile")
        data = original["data"]
        self.assertEqual(data["preferences"]["country"], "Costa Rica")
        data["summary"]["text"] = "Synthetic summary " + str(uuid4())
        data["contact"]["full_name"] = "Synthetic fixture"
        data.update(
            experience=[dict(employer="Test", role="Fixture", highlights="Sample")],
            education=[dict(institution="Test", program="Sample", status="in_progress")],
            certifications=[dict(name="Test", status="planned", issuer="Test", date="2030")],
            skills=[dict(name="Sample skill", evidence="Sample evidence")],
            projects=[dict(name="Sample", repository_url="https://example.org/example")],
            languages=[dict(name="Spanish", level="Native")],
        )
        data["preferences"].update(
            target_roles=["Test"], keywords=["API"], locations=["San José"],
            work_modes=["hybrid"], seniority=["Junior"], employers=["Test"],
            exclusions=["Fixture"], salary="1000 CRC monthly",
        )
        original["confirm_ids"] = [data["summary"]["id"], data["contact"]["id"]]
        status, saved = call("PUT", "/profile", original)
        self.assertEqual(status, 200, saved)
        self.assertEqual(saved["version"], original["version"] + 1)
        self.assertEqual(saved, call("GET", "/profile")[1])
        self.assertEqual(saved["data"]["preferences"], data["preferences"])
        for section in ("education", "experience", "certifications", "skills", "projects", "languages"):
            self.assertTrue(data[section][0].items() <= saved["data"][section][0].items())
        self.assertEqual(call("PUT", "/profile", original)[0], 409)
        self.assertEqual(call("PUT", "/profile", saved)[1], saved)
        self.assertTrue(saved["data"]["summary"]["confirmed_at"])
        saved["data"]["summary"].update(text="Changed", confirmed_at="forged")
        _, edited = call("PUT", "/profile", saved)
        self.assertIsNone(edited["data"]["summary"]["confirmed_at"])
        self.assertEqual(edited["data"]["contact"], saved["data"]["contact"])
        self.assertEqual(edited["data"]["skills"], saved["data"]["skills"])
        with engine.connect() as db:
            prior = db.scalar(select(Revision.data).where(Revision.version == saved["version"]))
            self.assertEqual(prior["summary"]["text"], data["summary"]["text"])

    def test_invalid_profile(self):
        _, profile = call("GET", "/profile")
        profile["data"]["certifications"] = [{"name": "Test"}]
        self.assertEqual(call("PUT", "/profile", profile)[0], 422)
        profile["data"]["certifications"] = []
        profile["data"]["summary"]["id"] = profile["data"]["contact"]["id"]
        self.assertEqual(call("PUT", "/profile", profile)[0], 422)

    def test_template_history(self):
        path = "/profile/templates"
        draft = dict(name="Fixture", latex_template="  \\documentclass{article}\n", reviewed=False)
        self.assertEqual(call("POST", path, draft)[0], 400)
        draft.update(reviewed=True, activate=True)
        status, first = call("POST", path, draft)
        self.assertEqual(status, 201)
        self.assertEqual(first["latex_template"], draft["latex_template"])
        draft.update(latex_template="Updated fixture", activate=False)
        _, second = call("POST", path, draft)
        self.assertEqual(second["version"], first["version"] + 1)
        self.assertEqual(call("GET", path)[1]["active_id"], first["id"])
        self.assertEqual(call("GET", f"{path}/{first['id']}")[1], first)
        self.assertEqual(call("PATCH", f"{path}/{second['id']}/activate", {})[0], 200)
        self.assertEqual(call("GET", path)[1]["active_id"], second["id"])

    def test_deduplication_and_tracking(self):
        body = posting()
        status, job = call("POST", "/jobs/import", body)
        self.assertEqual(status, 201, job)
        self.assertEqual(job["availability"], "unknown")
        self.assertEqual(job["tracking_status"], "new")
        path = f"/jobs/{job['id']}"
        self.assertEqual(call("PATCH", path, {"tracking_status": "saved"})[0], 200)
        body["source_url"] = body["source_url"].replace("Jobs.example.org:443", "jobs.example.org")
        body["source_url"] = body["source_url"].split("&")[0]
        self.assertEqual(call("POST", "/jobs/import", body)[1]["content_revision"], 1)
        body["description_text"] = str(uuid4())
        status, changed = call("POST", "/jobs/import", body)
        self.assertEqual(status, 200)
        self.assertEqual(changed["id"], job["id"])
        self.assertEqual(changed["source_url"], job["source_url"])
        self.assertEqual(changed["content_revision"], 2)
        self.assertEqual(changed["tracking_status"], "saved")
        self.assertEqual(changed, call("GET", path)[1])
        query = "/jobs?tracking_status=saved&location=Jos&employer=fixture&limit=1&q="
        result = call("GET", query + body["description_text"])[1]
        self.assertEqual(result["total"], 1)
        self.assertEqual(result["items"][0]["id"], job["id"])
        body["source_url"] += "2"
        self.assertEqual(call("POST", "/jobs/import", body)[0], 201)

    def test_concurrent_imports(self):
        body = posting()
        with ThreadPoolExecutor(max_workers=2) as workers:
            results = list(workers.map(lambda _: call("POST", "/jobs/import", body), range(2)))
        self.assertEqual(sorted(code for code, _ in results), [200, 201])
        self.assertEqual(len({job["id"] for _, job in results}), 1)

    def test_rejected_inputs(self):
        body = posting()
        self.assertEqual(call("POST", "/jobs/import", body, headers=False)[0], 403)
        for url in ["javascript:bad()", "https://127.0.0.1/test", "https://user@example.org/1",
                    "https://example.org/careers", "https://localhost/x", "http://example.org/1"]:
            with self.subTest(url=url):
                status, error = call("POST", "/jobs/import", dict(body, source_url=url))
                self.assertEqual(status, 422)
                self.assertNotIn(body["description_text"], str(error))
        self.assertEqual(call("GET", "/jobs?limit=101")[0], 422)
        self.assertEqual(call("PATCH", "/jobs/1", {"tracking_status": "invalid"})[0], 422)
        self.assertEqual(call("GET", "/jobs/0")[0], 404)

    def test_source_text_and_identity(self):
        body = posting()
        body["description_text"] = " \n" + ("Sample\n" * 200)
        body["source_url"] = "https://example.org/#/jobs/" + str(uuid4())
        status, job = call("POST", "/jobs/import", body)
        self.assertEqual(status, 201)
        self.assertEqual(job["description_text"], body["description_text"])
        body["source_url"] += "2"
        self.assertEqual(call("POST", "/jobs/import", body)[0], 201)
        for text in ["   ", "bad\x00text", "x" * 100001]:
            body["description_text"] = text
            self.assertEqual(call("POST", "/jobs/import", body)[0], 422)
