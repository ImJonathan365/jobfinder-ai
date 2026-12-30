"""Use only the isolated database and an in-process adapter with no HTTP client."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime
from unittest import TestCase, skipUnless
from unittest.mock import Mock
from uuid import uuid4

from sqlalchemy.orm import Session

from app.ai.assessment import assess
from app.ai.bridge import FIXTURE
from app.ai.models import Evaluation
from app.ai.service import inputs
from app.applications.models import Review
from app.applications.submissions import Channel, Confirmation, Receipt, check, dispatch, locked, recover, reserve
from app.core.database import engine
from app.resumes.models import Resume
from app.resumes.render import store
from tests.test_workspace import call, posting


@skipUnless(FIXTURE, "Requires the isolated Compose stack.")
class Submissions(TestCase):
    def setUp(self):
        self.new_job()
        self.addCleanup(self.disable)

    def new_job(self):
        self.post = dict(posting(), description_text="Python required.")
        self.id = call("POST", "/jobs/import", self.post)[1]["id"]
        self.job = f"/jobs/{self.id}"
        self.path = self.job + "/submission-review"
        self.view = call("GET", self.path)[1]

    def disable(self):
        if call("GET", self.path)[1]["global_policy"]["enabled"]:
            self.toggle("global", False)

    def toggle(self, target, enabled):
        view = call("GET", self.path)[1]
        body = dict(target=target, employer_id=view["employer_id"],
                    version=view[target + "_policy"]["version"], enabled=enabled, threshold=85)
        code, self.view = call("PATCH", self.path, body)
        self.assertEqual(code, 200, self.view)
        return body

    def test_no_channel_or_forged_approval(self):
        old = self.view
        self.assertNotIn("cv", old["checks"])
        self.assertFalse(old["global_policy"]["enabled"] or old["employer_policy"]["enabled"])
        request = self.toggle("global", True)
        self.assertEqual(call("PATCH", self.path, request)[0], 409)
        self.assertEqual(call("PATCH", self.path, dict(request, threshold=101))[0], 422)
        self.toggle("employer", True)
        other = call("POST", "/jobs/import", posting())[1]["id"]
        self.assertFalse(call("GET", f"/jobs/{other}/submission-review")[1]["employer_policy"]["enabled"])
        body = dict(scope=self.view["scope"], confirmed=list(self.view["checks"]))
        self.assertEqual(call("POST", self.path, dict(body, authorized=True))[0], 422)
        self.assertEqual(call("POST", self.path, dict(body, scope=old["scope"]))[0], 409)
        self.assertEqual(call("POST", self.path, dict(body, confirmed=["fiction"]))[0], 422)
        code, result = call("POST", self.path, body)
        self.assertEqual(code, 200)
        self.assertIn("No authorized", str(result["history"]))
        self.assertEqual(call("GET", self.job + "/application")[1]["status"], "pending_review")
        self.assertEqual(call("POST", self.path, body)[0], 409)

    def prepare(self):
        self.toggle("global", True)
        self.toggle("employer", True)
        profile = call("GET", "/profile")[1]
        fact = str(uuid4())
        profile["data"]["skills"] = [dict(id=fact, name="Python", evidence="Synthetic script")]
        contact = profile["data"]["contact"]
        contact["full_name"] = "Synthetic Person"
        self.assertEqual(call("PUT", "/profile", dict(profile, confirm_ids=[fact, contact["id"]]))[0], 200)
        now = datetime.now(UTC)
        self.cv, self.evaluation = uuid4(), uuid4()
        with Session(engine) as db, db.begin():
            job = locked(db, self.id)
            job.availability, job.availability_checked_at = "open", now
            data, digest, revision, profile_id = inputs(db, self.id)
            score, result = assess(data, dict(summary="Test", uncertainties=[], requirements=[
                dict(excerpt="Python required.", category="mandatory", status="met",
                     fact_ids=[fact], rationale="Synthetic evidence")]))
            shared = dict(job_id=self.id, job_content_revision=revision, profile_revision_id=profile_id,
                          input_hash=digest, status="succeeded", finished_at=now)
            db.add(Evaluation(id=self.evaluation, **shared, score=score, result=result))
            db.flush()
            db.add(Resume(id=self.cv, **shared, language="en", approved_at=now,
                          content=dict(entries=[dict(fact_id=fact, title="Python", detail="Script")]),
                          **store(self.cv, "Synthetic", b"%PDF-synthetic")))
        self.record = dict(version=0, status="ready", submitted_on=None, status_on="2025-01-05",
                           notes="Keep", resume_id=str(self.cv))
        self.assertEqual(call("PUT", self.job + "/application", self.record)[0], 201)
        self.channel = Channel(self.id, self.view["employer_id"], "v1", ("I confirm this answer",),
                               authorized=True, open_external=True, intervention=False)
        self.adapter = Mock()
        self.adapter.inspect.return_value = self.channel
        self.adapter.send.return_value = Receipt(self.id, True, "fixture-receipt")
        with Session(engine) as db, db.begin():
            view, _, _ = check(db, locked(db, self.id), self.channel)
            self.assertEqual(view["reasons"], [])
            self.assertIn("cv", view["checks"])
            self.body = Confirmation(scope=view["scope"], confirmed=list(view["checks"]))

    def reserve(self):
        with Session(engine) as db:
            return reserve(db, self.id, self.body, self.channel)

    def send(self, key, cancelled=False):
        self.assertIsNotNone(key)
        with Session(engine) as db:
            dispatch(db, self.id, key, self.adapter, lambda: cancelled)
            return db.get_one(Review, key).status

    def test_concurrent_reservation_and_receipt(self):
        self.prepare()
        with ThreadPoolExecutor(max_workers=2) as pool:
            keys = list(pool.map(lambda _: self.reserve(), range(2)))
        self.assertEqual(keys.count(None), 1)
        key = next(filter(None, keys))
        self.assertEqual(self.send(key), "submitted")
        self.assertEqual(self.send(key), "submitted")
        self.adapter.send.assert_called_once()

    def test_no_replay_after_crash(self):
        self.prepare()
        key = self.reserve()
        recover()
        self.assertEqual(self.send(key), "unknown")
        self.assertIsNone(self.reserve())
        self.adapter.send.assert_not_called()

    def test_no_replay_without_a_receipt(self):
        self.prepare()
        self.adapter.send.side_effect = TimeoutError
        key = self.reserve()
        self.assertEqual(self.send(key), "unknown")
        self.assertIsNone(self.reserve())
        self.adapter.send.assert_called_once()

    def test_mismatched_receipt(self):
        self.prepare()
        self.adapter.send.return_value = Receipt(self.id + 1, True, "wrong-job")
        self.assertEqual(self.send(self.reserve()), "unknown")
        self.assertIsNone(self.reserve())

    def test_score_uncertainty_and_stale_profile(self):
        self.prepare()
        with Session(engine) as db, db.begin():
            evaluation = db.get_one(Evaluation, self.evaluation)
            evaluation.score = 84
            evaluation.result = dict(evaluation.result, uncertainties=["Review the license"])
        reasons = str(call("GET", self.path)[1]["reasons"])
        self.assertIn("below", reasons)
        self.assertIn("ambiguous", reasons)
        profile = call("GET", "/profile")[1]
        profile["data"]["skills"] = []
        self.assertEqual(call("PUT", "/profile", profile)[0], 200)
        self.assertIn("current profile", str(call("GET", self.path)[1]["reasons"]))

    def test_each_veto_before_dispatch(self):
        for veto in ("global", "employer", "cancel", "intervention", "wording", "access", "closed"):
            with self.subTest(veto=veto):
                self.prepare()
                key = self.reserve()
                if veto in ("global", "employer"):
                    self.toggle(veto, False)
                elif veto != "cancel":
                    change = {"intervention": dict(intervention=True), "wording": dict(declarations=("Changed",)),
                              "access": dict(authorized=False), "closed": dict(open_external=False)}
                    self.adapter.inspect.return_value = replace(self.channel, **change[veto])
                self.assertEqual(self.send(key, veto == "cancel"), "pending_review")
                self.adapter.send.assert_not_called()
                self.new_job()

    def test_missing_confirmation_or_evidence(self):
        self.prepare()
        self.body.confirmed.remove("R1")
        self.assertIsNone(self.reserve())
        record = call("GET", self.job + "/application")[1]
        self.assertEqual((record["status"], record["notes"]), ("pending_review", "Keep"))
        with Session(engine) as db, db.begin():
            evaluation = db.get_one(Evaluation, self.evaluation)
            req = evaluation.result["requirements"][0]
            evaluation.result = dict(evaluation.result, requirements=[dict(req, fact_ids=[str(uuid4())])])
            db.get_one(Resume, self.cv).pdf_sha256 = "0" * 64
        reasons = str(call("GET", self.path)[1]["reasons"])
        self.assertIn("lacks confirmed evidence", reasons)
        self.assertIn("regenerate", reasons)

    def test_prior_submission_cannot_be_erased(self):
        self.prepare()
        for version, status in enumerate(("unknown", "ready"), 1):
            self.assertEqual(call("PUT", self.job + "/application",
                                  dict(self.record, version=version, status=status))[0], 200)
        self.assertIn("previous application", str(call("GET", self.path)[1]["reasons"]))
