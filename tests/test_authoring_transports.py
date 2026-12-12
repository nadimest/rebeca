"""HTTP and real stdio MCP authoring acceptance tests; no Benchling/Modal claims."""

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

AVAILABLE = (
    importlib.util.find_spec("mcp") is not None and importlib.util.find_spec("fastapi") is not None
)
if AVAILABLE:
    from fastapi.testclient import TestClient
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    from rebeca.authoring_api import reference
    from rebeca.http_api import MAX_BODY, create_app

TOKEN = "test-workspace-token-000000000000"
ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(AVAILABLE, "Install authoring extra for HTTP/MCP checks")
class HTTPTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.client = TestClient(create_app(self.root, TOKEN), base_url="http://127.0.0.1")
        self.addCleanup(self.client.close)
        self.client.headers["authorization"] = "Bearer " + TOKEN
        self.files = reference()["example_files"]

    def create(self, files=None):
        return self.client.post(
            "/v1/workflows",
            json={"workflow_id": "hello", "name": "Hello", "files": files or self.files},
        )

    def test_auth_origin_host_and_size_boundaries_precede_mutations(self):
        for headers, status in (
            ({"authorization": "bad"}, 401),
            ({"origin": "https://evil.example"}, 403),
            ({"host": "evil.example"}, 400),
        ):
            response = self.client.post("/v1/workflows", json={}, headers=headers)
            self.assertEqual(response.status_code, status)
            self.assertIn("x-request-id", response.headers)
        response = self.client.post("/v1/workflows", content=b"x" * (MAX_BODY + 1))
        self.assertEqual(response.status_code, 413)
        self.assertFalse((self.root / "drafts.sqlite3").exists())
        self.assertEqual(
            self.client.get("/v1/openapi.json", headers={"authorization": ""}).status_code, 401
        )

    def test_repair_preview_and_publish_without_importing_python(self):
        marker = self.root / "executed"
        unsafe = {
            **self.files,
            "actions.py": f"from pathlib import Path\nPath({str(marker)!r}).touch()\ndef greet(ctx): pass\n",
        }
        response = self.create(unsafe)
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["version"], 1)
        self.assertEqual(self.client.post("/v1/workflows/hello/validate").json()["valid"], True)
        preview = self.client.get("/v1/workflows/hello/preview").json()
        self.assertFalse(preview["executes_code"])
        self.assertIn("BUTTON", [b["type"] for b in preview["canvas"]["blocks"]])
        response = self.client.post("/v1/workflows/hello/publish", json={"expected_version": 1})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(len(response.json()["revision"]), 64)
        self.assertFalse(marker.exists())
        self.assertEqual(self.client.get("/v1/capabilities").json()["execution"], False)
        schema = self.client.get("/v1/openapi.json").json()
        self.assertEqual(schema["security"], [{"workspaceToken": []}])
        self.assertIn("/v1/workflows/{workflow_id}/publish", schema["paths"])

    def test_conflicts_strict_versions_and_diagnostics(self):
        self.create()
        for version in (True, "1", 0):
            response = self.client.put(
                "/v1/workflows/hello/draft", json={"expected_version": version, "name": "bad"}
            )
            self.assertEqual(response.status_code, 422)
        response = self.client.put(
            "/v1/workflows/hello/draft",
            json={"expected_version": 1, "files": {**self.files, "actions.py": "def greet(:"}},
        )
        self.assertEqual(response.status_code, 200)
        diagnostics = self.client.post("/v1/workflows/hello/validate").json()
        self.assertEqual(diagnostics["diagnostics"][0]["file"], "actions.py")
        failed = self.client.post("/v1/workflows/hello/publish", json={"expected_version": 2})
        self.assertEqual(failed.status_code, 422)
        self.assertEqual(failed.json()["error"]["code"], "invalid_structure")
        stale = self.client.put(
            "/v1/workflows/hello/draft", json={"expected_version": 1, "files": self.files}
        )
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(stale.json()["error"]["code"], "conflict")
        self.assertEqual(self.client.get("/v1/workflows/missing").status_code, 404)

    def test_safe_html_export_and_archive(self):
        files = {
            **self.files,
            "rebeca.yaml": self.files["rebeca.yaml"].replace(
                "Ready to run.", "<script>alert(1)</script>"
            ),
        }
        self.create(files)
        page = self.client.get("/v1/workflows/hello/preview.html")
        self.assertNotIn("<script>", page.text)
        self.assertIn("&lt;script&gt;", page.text)
        self.assertIn("default-src 'none'", page.headers["content-security-policy"])
        self.assertEqual(self.client.get("/v1/workflows/hello/export").json()["files"], files)
        self.assertEqual(
            self.client.post(
                "/v1/workflows/hello/archive", json={"expected_version": 1}
            ).status_code,
            200,
        )
        self.assertEqual(self.client.get("/v1/workflows").json(), {"workflows": []})
        self.assertEqual(
            self.client.post(
                "/v1/workflows/hello/publish", json={"expected_version": 2}
            ).status_code,
            409,
        )

    def test_source_path_escape_rejected_and_no_source_in_request_error(self):
        result = self.create({"../escape": "secret-source"})
        self.assertEqual(result.status_code, 422)
        result = self.client.post("/v1/workflows", json={"name": {"secret-source": "x"}})
        self.assertEqual(result.status_code, 422)
        self.assertNotIn("secret-source", result.text)
        self.assertFalse((self.root.parent / "escape").exists())


@unittest.skipUnless(AVAILABLE, "Install authoring extra for HTTP/MCP checks")
class MCPAcceptanceTests(unittest.IsolatedAsyncioTestCase):
    async def test_stdio_create_repair_preview_publish_and_http_parity(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            params = StdioServerParameters(
                command=sys.executable,
                args=["-m", "rebeca.cli", "authoring", "mcp", "--state-dir", directory],
                cwd=str(ROOT),
            )
            async with stdio_client(params) as (reader, writer):
                async with ClientSession(reader, writer, read_timeout_seconds=15) as session:
                    await session.initialize()
                    tools = {t.name for t in (await session.list_tools()).tools}
                    self.assertIn("publish_project", tools)
                    self.assertNotIn("execute_project", tools)
                    resources = await session.list_resources()
                    self.assertIn("rebeca://reference", [str(r.uri) for r in resources.resources])
                    resource = await session.read_resource("rebeca://reference")
                    files = json.loads(resource.contents[0].text)["example_files"]
                    marker = root / "executed"
                    files["actions.py"] = (
                        f"from pathlib import Path\nPath({str(marker)!r}).touch()\n"
                        "def greet(ctx): pass\n"
                    )
                    invalid = {**files, "actions.py": "def greet(:"}
                    created = await session.call_tool(
                        "create_project",
                        {"project_id": "from_ai", "name": "AI authored", "files": invalid},
                    )
                    self.assertFalse(created.is_error, created)
                    result = await session.call_tool("validate_project", {"project_id": "from_ai"})
                    self.assertFalse(result.structured_content["valid"])
                    failed = await session.call_tool("preview_project", {"project_id": "from_ai"})
                    self.assertTrue(failed.is_error)
                    self.assertEqual(
                        failed.structured_content["error"]["code"], "invalid_structure"
                    )
                    updated = await session.call_tool(
                        "update_project",
                        {"project_id": "from_ai", "expected_version": 1, "files": files},
                    )
                    self.assertEqual(updated.structured_content["version"], 2)
                    checked = await session.call_tool("validate_project", {"project_id": "from_ai"})
                    self.assertEqual(
                        [stage["status"] for stage in checked.structured_content["checks"]],
                        ["passed", "not_run", "not_run"],
                    )
                    self.assertFalse(checked.structured_content["test_plan"]["executed"])
                    stale = await session.call_tool(
                        "update_project",
                        {"project_id": "from_ai", "expected_version": 1, "name": "stale"},
                    )
                    self.assertTrue(stale.is_error)
                    self.assertEqual(stale.structured_content["error"]["code"], "conflict")
                    preview = await session.call_tool("preview_project", {"project_id": "from_ai"})
                    self.assertFalse(preview.structured_content["executes_code"])
                    published = await session.call_tool(
                        "publish_project", {"project_id": "from_ai", "expected_version": 2}
                    )
                    self.assertFalse(published.is_error, published)
                    revision = published.structured_content["revision"]
                    self.assertTrue((root / "revisions" / revision / "actions.py").exists())
                    self.assertFalse(marker.exists())
                    with TestClient(
                        create_app(root, TOKEN),
                        base_url="http://127.0.0.1",
                        headers={"authorization": "Bearer " + TOKEN},
                    ) as client:
                        http_preview = client.get("/v1/workflows/from_ai/preview").json()
                        self.assertEqual(http_preview, preview.structured_content)
                        self.assertEqual(
                            client.post("/v1/projects/from_ai/validate").json(),
                            checked.structured_content,
                        )
                        duplicate = client.post(
                            "/v1/workflows/from_ai/publish", json={"expected_version": 2}
                        ).json()
                        self.assertEqual(duplicate["revision"], revision)
                    prompt = await session.get_prompt(
                        "build_project", {"goal": "Make a plate checker"}
                    )
                    self.assertTrue(prompt.messages)
