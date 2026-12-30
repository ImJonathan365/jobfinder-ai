from unittest import TestCase, skipUnless
from uuid import uuid4

from app.ai.bridge import FIXTURE
from tests.test_workspace import call, posting


@skipUnless(FIXTURE, "Use the isolated test stack")
class Matching(TestCase):
    def test_batch_contract(self):
        item = {"job_id": 1, "input_hash": "a" * 64}
        items = [dict(item, job_id=i + 1) for i in range(6)]
        valid = {"items": items[:5], "consent": True, "max_calls": 5}
        for change in (dict(consent=False), dict(consent=1), dict(max_calls=6), dict(items=items),
                       dict(items=[]), dict(items=[item, item], max_calls=2), dict(max_calls=-1),
                       dict(items=[dict(item, input_hash="unknown")], max_calls=1)):
            self.assertEqual(call("POST", "/evaluation-batches", valid | change)[0], 422)

    def test_filters(self):
        employer = uuid4().hex
        for title, place, mode, scope in (
            ("Senior Cloud Engineer", "Costa Rica", "remote", "costa_rica"),
            ("Junior Network Analyst", "Cartago", "hybrid", None),
            ("Specialist", "", "unknown", None),
            ("Lead Software Developer", "Worldwide Remote", "remote", "worldwide"),
            ("Technical Support", "LATAM", "remote", "unconfirmed"),
            ("Sénior de Seguridad Informática", "Heredia", "on_site", None),
        ):
            body = dict(posting(), employer=employer, title=title, location=place, work_mode=mode)
            code, job = call("POST", "/jobs/import", body)
            self.assertEqual(code, 201, job)
            self.assertEqual(job["remote_scope"], scope)

        def count(query):
            code, jobs = call("GET", "/jobs?employer=" + employer + "&" + query)
            self.assertEqual(code, 200, jobs)
            return jobs["total"]

        self.assertEqual(count(""), 6)
        self.assertEqual(count("area=cloud_devops&level=senior&work_mode=remote&location=Rica"), 2)
        self.assertEqual(count("area=cloud_devops&level=senior&include_unknown=false"), 1)
        self.assertEqual(count("area=security&level=senior&include_unknown=false"), 1)
        self.assertEqual(count("area=networks&level=entry&include_unknown=false"), 1)
        self.assertEqual(count("work_mode=remote"), 4)
        self.assertEqual(count("location=Cartago"), 2)
        self.assertEqual(count("area=software&level=lead&include_unknown=false"), 1)
        self.assertEqual(call("GET", "/jobs?level=bogus")[0], 422)
