"""Browser boundary and shared authoring acceptance; no code execution or hosting claims."""

import importlib.util
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

AVAILABLE = importlib.util.find_spec("fastapi") is not None
if AVAILABLE:
    from fastapi.testclient import TestClient
    from rebeca.panel import create_app
    from rebeca.authoring_api import AuthoringWorkspace, reference


@unittest.skipUnless(AVAILABLE, "Install the authoring extra")
class PanelTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.origin = "http://127.0.0.1:8769"
        self.clock = [1000.0]
        self.app = create_app(self.root, origin=self.origin, clock=lambda: self.clock[0])
        self.client = TestClient(self.app, base_url=self.origin)
        self.addCleanup(self.client.close)
        self.client.get("/")
        self.csrf = self.client.get("/session").json()["csrf"]
        self.headers = {"Origin": self.origin, "X-Rebeca-CSRF": self.csrf}
        self.files = reference()["example_files"]

    def post(self, route, value):
        return self.client.post(route, json=value, headers=self.headers)

    def create(self, files=None):
        return self.post(
            "/api/v1/workflows",
            {"workflow_id": "hello", "name": "Hello", "files": files or self.files},
        )

    def test_browser_session_assets_and_mcp_share_workspace(self):
        home = self.client.get("/")
        self.assertEqual(home.status_code, 200)
        cookie = home.headers["set-cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Strict", cookie)
        self.assertNotIn(self.csrf, home.text)
        self.assertIn("script-src 'self'", home.headers["content-security-policy"])
        for filename in [
            "panel.js",
            "import.js",
            "progress.js",
            "panel.css",
            "workbench.css",
            "code.js",
            "code.css",
            "syntax.js",
            "canvas.js",
            "designer.js",
        ]:
            self.assertEqual(self.client.get("/assets/" + filename).status_code, 200)
        config = self.client.get("/session").json()["mcp_config"]
        self.assertIn(str(self.root.resolve()), config["mcpServers"]["rebeca"]["args"])
        self.assertNotIn("token", json.dumps(config).lower())
        self.assertEqual(self.create().status_code, 201)
        workspace = AuthoringWorkspace(self.root)
        self.assertEqual(workspace.call("read", "hello")["version"], 1)
        workspace.call("update", "hello", expected_version=1, name="Edited by MCP service")
        self.assertEqual(
            self.client.get("/api/v1/workflows/hello").json()["name"], "Edited by MCP service"
        )

    def test_missing_session_origin_csrf_and_host_precede_mutations(self):
        other = TestClient(self.app, base_url=self.origin)
        self.addCleanup(other.close)
        self.assertEqual(other.get("/session").status_code, 401)
        self.assertEqual(other.get("/api/v1/workflows").status_code, 401)
        body = {"workflow_id": "bad", "name": "Bad", "files": self.files}
        for headers in [
            {},
            {"Origin": self.origin},
            {"X-Rebeca-CSRF": self.csrf},
            {**self.headers, "Origin": "https://evil.invalid"},
            {**self.headers, "Host": "evil.invalid:8769"},
            {**self.headers, "Host": "127.0.0.1:9999"},
            {**self.headers, "Sec-Fetch-Site": "cross-site"},
        ]:
            response = self.client.post("/api/v1/workflows", json=body, headers=headers)
            self.assertIn(response.status_code, [400, 403])
        self.assertFalse((self.root / "drafts.sqlite3").exists())
        self.assertEqual(
            self.client.get("/operations", headers={"Sec-Fetch-Site": "cross-site"}).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                "/api/v1/workflows",
                content="{}",
                headers={**self.headers, "Content-Type": "text/plain"},
            ).status_code,
            415,
        )

    def test_create_edit_validate_preview_publish_archive_without_importing_python(self):
        marker = self.root / "must-not-execute"
        source = {
            **self.files,
            "actions.py": f'from pathlib import Path\nPath({str(marker)!r}).touch()\ndef greet(ctx): return ctx.update(status="Hi")\n',
        }
        self.assertEqual(self.create(source).status_code, 201)
        self.assertTrue(self.post("/api/v1/workflows/hello/validate", {}).json()["valid"])
        self.assertFalse(self.client.get("/api/v1/workflows/hello/preview").json()["executes_code"])
        result = self.post("/api/v1/workflows/hello/publish", {"expected_version": 1})
        self.assertEqual(result.status_code, 200, result.text)
        history = self.client.get("/history/hello").json()
        self.assertTrue(history["current_source_published"])
        self.assertEqual(history["revisions"], [result.json()["revision"]])
        self.assertEqual(history["deployments"], [])
        changed = self.client.put(
            "/api/v1/workflows/hello/draft",
            json={
                "expected_version": 1,
                "name": "New name",
                "files": {**source, "notes.txt": "changed"},
            },
            headers=self.headers,
        )
        self.assertEqual(changed.status_code, 200)
        self.assertFalse(self.client.get("/history/hello").json()["current_source_published"])
        self.assertEqual(
            self.post("/api/v1/workflows/hello/publish", {"expected_version": 1}).status_code, 409
        )
        self.assertEqual(
            self.post("/api/v1/workflows/hello/archive", {"expected_version": 2}).status_code, 200
        )
        self.assertEqual(self.client.get("/api/v1/workflows").json()["workflows"], [])
        self.assertEqual(
            len(self.client.get("/api/v1/workflows?include_archived=true").json()["workflows"]), 1
        )
        self.assertEqual(
            self.post("/api/v1/workflows/hello/publish", {"expected_version": 3}).status_code, 409
        )
        self.assertFalse(marker.exists())

    def test_invalid_source_and_path_escape_do_not_publish_or_execute(self):
        self.assertEqual(self.create({**self.files, "actions.py": "def broken(:"}).status_code, 201)
        diagnostics = self.post("/api/v1/workflows/hello/validate", {}).json()
        self.assertFalse(diagnostics["valid"])
        self.assertEqual(diagnostics["diagnostics"][0]["file"], "actions.py")
        self.assertEqual(
            self.post("/api/v1/workflows/hello/publish", {"expected_version": 1}).status_code, 422
        )
        result = self.post(
            "/api/v1/workflows",
            {"workflow_id": "escape", "name": "Escape", "files": {"../outside": "bad"}},
        )
        self.assertEqual(result.status_code, 422)
        self.assertFalse((self.root.parent / "outside").exists())

    def test_operational_inventory_never_initializes_an_executor(self):
        empty = self.client.get("/operations")
        self.assertEqual(empty.status_code, 200)
        self.assertEqual(empty.json()["runs"], [])
        self.assertFalse((self.root / "executions.sqlite3").exists())
        db = sqlite3.connect(self.root / "executions.sqlite3")
        db.execute(
            "CREATE TABLE executions (id TEXT,binding_id TEXT,event_id TEXT,status TEXT,elapsed REAL,created REAL,error TEXT,result TEXT)"
        )
        db.execute(
            "INSERT INTO executions VALUES (?,?,?,?,?,?,?,?)",
            (
                "execution",
                "binding",
                "event",
                "succeeded",
                1.5,
                1000,
                None,
                json.dumps({"state": {}, "updates": {"status": "done"}, "logs": "synthetic log"}),
            ),
        )
        db.commit()
        db.close()
        self.assertEqual(self.client.get("/operations").json()["runs"][0]["status"], "succeeded")
        self.assertEqual(
            self.client.get("/operations/runs/execution").json()["result"]["logs"], "synthetic log"
        )
        self.assertEqual(self.client.get("/operations/runs/missing").status_code, 404)
        (self.root / "releases").mkdir()
        (self.root / "releases" / "release.json").write_text(
            json.dumps({"provider": "fake", "source_revision": "revision", "secret": "do-not-show"})
        )
        inventory = self.client.get("/operations").json()
        self.assertEqual(inventory["releases"][0]["provider"], "fake")
        self.assertNotIn("do-not-show", json.dumps(inventory))

    def test_session_expiry_and_oversized_requests_fail_closed(self):
        self.clock[0] += 8 * 3600 + 1
        self.assertEqual(self.client.get("/api/v1/workflows").status_code, 401)
        self.assertEqual(self.client.get("/").status_code, 401)
        self.clock[0] = 1000
        response = self.client.post(
            "/api/v1/workflows",
            content=b"x" * (8 * 1024 * 1024 + 1),
            headers={**self.headers, "Content-Type": "application/json"},
        )
        self.assertEqual(response.status_code, 413)
        self.assertFalse((self.root / "drafts.sqlite3").exists())


if __name__ == "__main__":
    unittest.main()
