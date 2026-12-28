import json
import re
from unittest import TestCase
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from app.core.database import database_ready, schema_heads


def request(path: str, **headers: str) -> tuple[int, str, bytes]:
    req = Request(f"http://127.0.0.1:8000{path}", headers=headers)
    try:
        response = urlopen(req, timeout=6)
    except HTTPError as exc:
        response = exc
    with response:
        return response.status, response.headers.get_content_type(), response.read()


class FoundationTests(TestCase):
    def test_health(self) -> None:
        for path, expected in [("/health/live", "ok"), ("/health/ready", "ready")]:
            with self.subTest(path=path):
                status, mime, body = request(path)
                self.assertEqual((status, mime), (200, "application/json"))
                self.assertEqual(json.loads(body), {"status": expected})

    def test_revision_matches_migrations(self) -> None:
        self.assertTrue(database_ready(schema_heads()))
        self.assertFalse(database_ready({"unknown_revision"}))

    def test_local_access_only(self) -> None:
        self.assertEqual(request("/", Host="example.org:8000")[0], 400)
        self.assertEqual(request("/", Origin="https://example.org")[0], 403)
        self.assertEqual(request("/", Host="localhost:8000", Origin="http://localhost:8000")[0], 200)

    def test_shell_and_bundled_assets(self) -> None:
        status, mime, page = request("/")
        self.assertEqual((status, mime), (200, "text/html"))
        self.assertEqual(request("/workspace")[2], page)
        for extension in ["js", "css"]:
            path = re.search(rf'"/assets/[^"]+\.{extension}"', page.decode())
            self.assertIsNotNone(path)
            status, mime, data = request(path.group()[1:-1])
            self.assertEqual(status, 200)
            self.assertNotEqual(mime, "text/html")
            self.assertTrue(data)

    def test_no_spa_fallback_on_reserved_paths(self) -> None:
        for path in ["/api/v1/missing", "/artifacts/example", "/health/other",
                     "/assets/missing.js", "/.env"]:
            with self.subTest(path=path):
                self.assertEqual(request(path)[:2], (404, "application/json"))
