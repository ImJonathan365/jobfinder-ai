"""HTTP integration with the offline Podman fixture only."""

from io import BytesIO
from time import monotonic, sleep
from unittest import TestCase
from urllib.request import urlopen

from tests.evaluation_flow import setup_fixture, wait_for_result
from tests.test_workspace import ORIGIN, call, posting


def fixture():
    _, job, _ = setup_fixture()
    _, profile = call("GET", "/profile")
    contact = profile["data"]["contact"]
    contact.update(full_name="María Pérez", location="San José")
    code, _ = call("PUT", "/profile", dict(profile, confirm_ids=[contact["id"]]))
    if code != 200:
        raise RuntimeError("Contact confirmation failed.")
    return job


def wait(identifier):
    deadline = monotonic() + 25
    while monotonic() < deadline:
        code, row = call("GET", f"/resumes/{identifier}")
        if code == 200 and row["status"] not in ("queued", "running", "cancelling"):
            return row
        sleep(0.15)
    raise AssertionError("CV operation did not finish")


class ResumeFlow(TestCase):
    def test_versions(self):
        from pypdf import PdfReader

        job = fixture()
        preview = call("GET", job + "/evaluation-input")[1]
        run = call("POST", job + "/evaluations", {"input_hash": preview["input_hash"], "consent": True})[1]
        assessment = wait_for_result(run["id"])
        self.assertEqual(assessment["score"], 70)
        source = call("GET", "/resume-template")[1]["latex_template"].replace("11pt", "10pt")
        _, template = call("POST", "/profile/templates", {
            "name": "ATS test", "latex_template": source, "reviewed": True, "activate": True,
        })
        other = call("POST", "/jobs/import", posting())[1]["id"]
        for version, lang in enumerate(("es", "en")):
            request = call("GET", job + "/resume-input?language=" + lang)[1]
            self.assertEqual(request["evaluation_id"], assessment["id"])
            self.assertNotIn("excluded@example.org", str(request))
            self.assertNotIn("María", str(request))
            body = dict(input_hash=request["input_hash"], confirmed=True, language=lang)
            self.assertEqual(call("POST", job + "/resumes", dict(body, confirmed=False))[0], 422)
            self.assertEqual(call("POST", job + "/resumes", dict(body, input_hash="0"*64))[0], 409)
            code, queued = call("POST", job + "/resumes", body)
            self.assertEqual(code, 202, queued)
            row = wait(queued["id"])
            self.assertEqual(row["status"], "draft", row)
            self.assertEqual(row["template_id"], template["id"])
            self.assertEqual(call("POST", job + "/resumes", body)[1]["id"], row["id"])
            url = "/resumes/" + row["id"]
            self.assertEqual(call("GET", url + "/pdf")[0], 409)
            entry = row["content"]["entries"][0]
            self.assertIn("Desarrollé" if lang == "es" else "Built", entry["detail"])
            entry["detail"] = "Scripts de prueba" if lang == "es" else "Synthetic scripts"
            edit = dict(confirmed=True, content=row["content"])
            code, revision = call("POST", url + "/revisions", edit)
            self.assertEqual(code, 202, revision)
            rendered = wait(revision["id"])
            self.assertEqual(rendered["status"], "succeeded", rendered)
            self.assertTrue(rendered["files_available"])
            self.assertEqual(rendered["parent_id"], row["id"])
            path = "/resumes/" + rendered["id"]
            for suffix in ("/pdf", "/pdf?download=true", "/tex"):
                with urlopen(ORIGIN + "/api/v1" + path + suffix) as file:
                    self.assertEqual(file.headers["Cache-Control"], "no-store")
                    disposition = "inline" if suffix == "/pdf" else "attachment"
                    self.assertIn(disposition, file.headers["Content-Disposition"])
                    if suffix == "/tex":
                        self.assertIn("10pt", file.read().decode())
                    else:
                        text = PdfReader(BytesIO(file.read())).pages[0].extract_text()
                        for phrase in ("María Pérez", "San José", "excluded@example.org", entry["detail"]):
                            self.assertIn(phrase, text)
            self.assertTrue(call("POST", path + "/approve", {"confirmed": True})[1]["approved_at"])
            record = dict(version=version, status="ready", status_on="2025-12-01", submitted_on=None,
                          resume_id=rendered["id"], notes="Synthetic CV selected")
            application = job + "/application"
            self.assertEqual(call("PUT", application, dict(record, resume_id=row["id"]))[0], 422)
            self.assertEqual(call("PUT", f"/jobs/{other}/application", dict(record, version=0))[0], 422)
            result = call("PUT", application, record)[1]
            self.assertEqual(result["resume_id"], rendered["id"])
            choices = call("GET", job + "/resumes?rendered=true")[1]
            self.assertEqual(len(choices), version + 1)
            self.assertTrue(all(item["status"] == "succeeded" for item in choices))
            entry["detail"] = "X" * 200
            failure = call("POST", path + "/revisions", edit)[1]
            self.assertEqual(wait(failure["id"])["error_code"], "line_overflow")
            self.assertTrue(call("GET", path)[1]["files_available"])
            entry["detail"] = "999 fabricated years"
            self.assertEqual(call("POST", path + "/revisions", edit)[0], 422)
            self.assertEqual(call("GET", path)[1]["status"], "succeeded")
        self.assertEqual(call("GET", f"/profile/templates/{template['id']}")[1]["latex_template"], source)
        code, fresh = call("POST", path + "/regenerate", body)
        self.assertEqual(code, 202)
        self.assertEqual(wait(fresh["id"])["parent_id"], rendered["id"])
        code, cancelled = call("POST", path + "/regenerate", body)
        self.assertEqual(code, 202)
        self.assertEqual(call("POST", "/resumes/" + cancelled["id"] + "/cancel", {})[0], 200)
        self.assertEqual(wait(cancelled["id"])["status"], "cancelled")
        self.assertEqual(len(call("GET", job + "/resumes")[1]), 8)
        _, profile = call("GET", "/profile")
        profile["data"]["contact"]["location"] = "Changed"
        self.assertEqual(call("PUT", "/profile", profile)[0], 200)
        self.assertTrue(call("GET", path)[1]["stale"])
        self.assertEqual(call("POST", path + "/approve", {"confirmed": True})[0], 409)
