from threading import Event
from unittest import TestCase, skipUnless
from unittest.mock import patch
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.bridge import FIXTURE
from app.core.database import engine
from app.jobs.models import Source
from app.search.service import execute, queue_run
from app.sources import boards
from app.sources.public import BoardError, BoardReader
from tests.test_discovery import wait_for
from tests.test_workspace import call, posting


KEY = str(UUID(int=42))


def ashby(token="board"):
    return dict(id=KEY, title="Engineer", location="Remote", descriptionPlain="Synthetic text.",
                isListed=True, secondaryLocations=[{"location": "Heredia, Costa Rica"}],
                jobUrl=f"https://jobs.ashbyhq.com/{token}/{KEY}")


class BoardTests(TestCase):
    def test_public_paths_and_pagination(self):
        with patch.object(BoardReader, "get", side_effect=[[{}] * 100, [{}]]) as read:
            self.assertEqual(len(boards.fetch("lever", "sample", "San José & CR", check=False)), 101)
            self.assertEqual(read.call_args.args[0],
                             "/v0/postings/sample?mode=json&limit=100&skip=100&location=San+Jos%C3%A9+%26+CR")
        with patch.object(BoardReader, "get", return_value={"jobs": []}) as read:
            self.assertEqual(boards.fetch("ashby", "Example", None, check=False), [])
            read.assert_called_once_with("/posting-api/job-board/Example")
        with patch.object(BoardReader, "get", side_effect=[[{"id": KEY}] * 100, [{"id": KEY}]]):
            with self.assertRaisesRegex(BoardError, "incomplete_response"):
                boards.fetch("lever", "sample", None, check=False)
        with patch.object(BoardReader, "get", return_value=[{}] * 100):
            with self.assertRaisesRegex(BoardError, "incomplete_response"):
                boards.fetch("lever", "sample", None, check=False)

    def test_reject_invalid_inputs(self):
        for kind in ("lever", "ashby"):
            with self.assertRaises(BoardError):
                boards.fetch(kind, "foo/bar", None, check=False)
            with patch.object(BoardReader, "get", return_value={"error": "no access"}):
                with self.assertRaisesRegex(BoardError, "invalid_response"):
                    boards.fetch(kind, "foo", None, check=False)
        with self.assertRaises(BoardError):
            BoardReader("example.org")

    def test_ashby_visibility_and_scope(self):
        def normalize(**changes):
            return boards.normalize("ashby", "board", ashby() | changes, "Example")
        self.assertIsNone(normalize(isListed=False))
        self.assertIsNone(normalize(secondaryLocations=[], location="Remote LATAM"))
        self.assertIsNone(normalize(secondaryLocations=[], location="Worldwide except Costa Rica"))
        self.assertEqual(normalize(isRemote=True, location="Worldwide Remote")[1].work_mode, "remote")
        self.assertEqual(normalize(location="Worldwide Remote")[1].location, "Heredia, Costa Rica")
        self.assertEqual(normalize()[1].location, "Heredia, Costa Rica")
        self.assertEqual(normalize(address={"postalAddress": {"addressCountry": "CR"}},
                                   secondaryLocations=[])[1].location, "Remote, Costa Rica")
        for change in [dict(isListed="true"), dict(id="bad"), dict(jobUrl="https://example.org/x"),
                       dict(jobUrl=f"https://jobs.ashbyhq.com/different/{KEY}"), dict(secondaryLocations={})]:
            with self.assertRaises(ValueError):
                normalize(**change)

    def test_lever_requirements_and_original(self):
        url = f"https://jobs.lever.co/sample/{KEY}?utm_source=test"
        row = dict(id=KEY, text="Developer", descriptionPlain="Start", workplaceType="on-site",
                   categories={"location": "US", "allLocations": ["US", "San Jose, Costa Rica"]},
                   hostedUrl=url, applyUrl="https://example.org/ignore", additionalPlain="End",
                   lists=[{"text": "Required", "content": "<li>Python</li><script>ignored</script>"}])
        key, result = boards.normalize("lever", "sample", row, "Example")
        self.assertEqual((key, result.source_url, result.work_mode), (KEY, url, "on_site"))
        self.assertEqual(result.description_text, "Start\n\nRequired\n\nPython\n\nEnd")
        row.update(categories={"location": "San José"}, country="CR")
        self.assertEqual(boards.normalize("lever", "sample", row, "Example")[1].location, "San José, Costa Rica")


@skipUnless(FIXTURE, "Requires isolated test database")
class IntegratedBoards(TestCase):
    def setUp(self):
        self.token = "test" + uuid4().hex[:10]

    def add(self, kind, location=None):
        body = dict(board_token=self.token, employer=self.token, connector_type=kind, lever_location=location)
        code, source = call("POST", "/sources", body)
        self.assertEqual(code, 201, source)
        path = "/sources/" + str(source["id"])
        self.addCleanup(call, "PATCH", path, {"enabled": False})
        self.assertEqual(call("POST", "/sources", dict(body, board_token=self.token.upper()))[0], 409)
        self.assertEqual(call("PATCH", path, {"enabled": True})[0], 409)
        self.assertEqual(call("POST", path + "/check", {"reviewed": True})[0], 200)
        self.assertEqual(call("PATCH", path, {"enabled": True})[0], 200)
        return source["id"]

    def test_competition_access(self):
        body = dict(posting(), source_url="https://piep.dgsc.go.cr/PuestosVacantes?id=" + self.token)
        self.assertEqual(call("POST", "/jobs/import", body)[0], 422)
        body["external_competition"] = True
        for title in ("Concurso interno", "Ascenso directo", "Promoción interna",
                      "Nombramiento en sustitución de titular"):
            self.assertEqual(call("POST", "/jobs/import", dict(body, title=title))[0], 422)
        self.assertEqual(call("POST", "/jobs/import", dict(body, title="Concurso externo"))[0], 201)

    def test_registration_limits(self):
        body = dict(employer="Example", connector_type="ashby", board_token=self.token)
        for change in [dict(lever_location="CR"), dict(connector_type="indeed"), dict(board_token="../abc")]:
            self.assertEqual(call("POST", "/sources", body | change)[0], 422)

    def test_mixed_boards_and_replay(self):
        self.add("lever", "Heredia, Costa Rica")
        self.add("ashby")
        url = f"https://jobs.lever.co/{self.token}/{KEY}"
        manual = call("POST", "/jobs/import", dict(posting(), source_url=url + "?utm_source=example"))[1]
        for attempt in range(2):
            if attempt:
                with Session(engine) as db, db.begin():
                    for row in db.scalars(select(Source).where(Source.config_key == self.token)):
                        row.retry_after = None
            run = call("POST", "/search-runs", {})[1]
            result = wait_for(run["id"], {"succeeded"})
            self.assertEqual(result["counts"]["filtered"], 2)
            self.assertEqual(result["counts"]["unchanged"], 2 if attempt else 0)
            self.assertEqual([r["connector_type"] for r in result["source_results"]], ["lever", "ashby"])
        for kind in ("lever", "ashby"):
            page = call("GET", f"/jobs?source={kind}&q={self.token}")[1]
            self.assertEqual(page["total"], 1)
            self.assertEqual(page["items"][0]["availability"], "open")
        detail = call("GET", "/jobs/" + str(manual["id"]))[1]
        self.assertEqual([item["source_url"] for item in detail["listings"]], [manual["source_url"], url])
        with patch("app.search.service.read_board", return_value=[]):
            run_id, snapshot = queue_run("manual")
            execute(run_id, snapshot, Event())
        self.assertEqual(call("GET", "/jobs/" + str(manual["id"]))[1]["availability"], "unknown")
        self.assertEqual(call("GET", "/jobs?source=ashby&q=" + self.token)[1]["items"][0]["availability"], "closed")

    def test_expiry_and_reopening(self):
        self.add("ashby")
        row = ashby(self.token)
        for response, status in [
            ([row], "open"), ([{}], "open"), (BoardError("timeout"), "open"),
            ([dict(row, isListed=False)], "unknown"), ([], "closed"), ([row], "open"),
        ]:
            with patch("app.search.service.read_board", side_effect=[response]):
                run_id, snapshot = queue_run("manual")
                execute(run_id, snapshot, Event())
            page = call("GET", "/jobs?source=ashby&q=" + self.token)[1]
            self.assertEqual(page["total"], 1)
            self.assertEqual(page["items"][0]["availability"], status)
            self.assertIsNotNone(page["items"][0]["availability_checked_at"])
