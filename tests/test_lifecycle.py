import io
import json
import os
import tempfile
import threading
import unittest
import yaml
from contextlib import redirect_stdout, redirect_stderr
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from rebeca.cli import main
from rebeca.lifecycle import LifecycleClient, LifecycleError

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "examples/hello-canvas/rebeca.yaml"


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.requests = []
        self.status = 200
        self.body = None
        self.version = {
            "id": "appdefver_synthetic",
            "name": "Synthetic app",
            "versionNumber": "0.1.0",
        }
        owner = self

        class Service(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def handle_request(self):
                payload = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                owner.requests.append((self.command, self.path, dict(self.headers), payload))
                path = urlsplit(self.path).path
                body = owner.body
                if body is None:
                    if path.endswith("/manifest.yaml"):
                        body = yaml.safe_dump(json.loads(payload)).encode()
                    elif path == "/api/v2/apps":
                        body = {
                            "apps": [
                                {
                                    "id": "app_synthetic",
                                    "appDefinition": {
                                        "id": "appdef_synthetic",
                                        "versionNumber": "0.1.0",
                                    },
                                },
                                {"id": "app_legacy"},
                            ],
                            "nextToken": "opaque/+?=&",
                        }
                    elif path.endswith(":upsert-version"):
                        owner.version = {**json.loads(payload), "id": "appdefver_synthetic"}
                        body = owner.version
                    elif self.command == "POST":
                        owner.version = {
                            **json.loads(payload)["version"],
                            "id": "appdefver_synthetic",
                        }
                        body = {"id": "appdef_synthetic"}
                    elif "/versions/" in path:
                        body = {"items": [owner.version]}
                    elif path.endswith("/items"):
                        body = {"items": [{"id": "synthetic"}], "nextToken": "opaque/+?=&"}
                    else:
                        body = {"id": "appdef_synthetic"}
                data = body if isinstance(body, bytes) else json.dumps(body).encode()
                self.send_response(owner.status)
                if 300 <= owner.status < 400:
                    self.send_header("Location", "/credential-trap")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = do_PUT = do_PATCH = handle_request

        server = ThreadingHTTPServer(("127.0.0.1", 0), Service)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.origin = f"http://127.0.0.1:{server.server_port}"
        self.client = LifecycleClient(self.origin, lambda: "synthetic-token", allow_loopback=True)

    def test_list_pagination_and_version_paths(self):
        page = self.client.definitions(page_size=2)
        self.client.definitions(next_token=page["nextToken"])
        self.client.installations()
        self.client.versions("appdef_synthetic")
        self.assertEqual(
            parse_qs(urlsplit(self.requests[1][1]).query)["nextToken"], ["opaque/+?=&"]
        )
        self.assertEqual(urlsplit(self.requests[2][1]).path, "/api/v3/app-installation/items")
        self.assertEqual(
            urlsplit(self.requests[3][1]).path,
            "/api/v3/app-definition/appdef_synthetic/versions/items",
        )
        for _, _, headers, _ in self.requests:
            headers = {k.lower(): v for k, v in headers.items()}
            self.assertEqual(headers["early-access"], "true")
            self.assertEqual(headers["authorization"], "Bearer synthetic-token")

    def test_create_version_and_readback_over_http(self):
        spec = {"name": "Synthetic app"}
        definition = self.client.create(spec, "0.1.0")
        self.assertEqual(
            json.loads(self.requests[0][3]),
            {"version": {"name": "Synthetic app", "versionNumber": "0.1.0"}},
        )
        self.assertEqual(self.client.definition(definition["id"]), definition)
        updated = self.client.upsert_metadata_version(definition["id"], spec, "0.2.0")
        self.assertEqual(self.client.versions(definition["id"])["items"], [updated])
        self.assertEqual(updated["versionNumber"], "0.2.0")
        self.assertTrue(self.requests[2][1].endswith("/appdef_synthetic:upsert-version"))

    def test_operator_webhook_route_has_a_narrow_patch_boundary(self):
        self.client.set_webhook_route(
            "appdef_synthetic", "https://receiver.example/webhook", "STABLE"
        )
        method, path, _, body = self.requests[0]
        self.assertEqual((method, path), ("PATCH", "/api/v3/app-definition/appdef_synthetic"))
        self.assertEqual(
            json.loads(body),
            {"webhookUrl": "https://receiver.example/webhook", "webhookUrlRouting": "STABLE"},
        )
        for url, routing in (
            ("http://example.com", "STABLE"),
            ("https://user:secret@example.com", "STABLE"),
            ("https://example.com/#secret", "STABLE"),
            (None, "invented"),
        ):
            with self.assertRaises(LifecycleError):
                self.client.set_webhook_route("appdef_synthetic", url, routing)
        self.assertEqual(len(self.requests), 1)

    def test_discover_installed_references_then_read_v3_definition(self):
        page = self.client.discover_definitions(next_token="opaque/+?=&", page_size=3)
        self.assertEqual(page["source"], "GET /api/v2/apps")
        self.assertIn("excludes uninstalled", page["coverage"])
        self.assertEqual(page["appsWithoutDefinition"], 1)
        self.assertEqual(
            page["items"],
            [
                {
                    "id": "appdef_synthetic",
                    "versionNumber": "0.1.0",
                    "installationId": "app_synthetic",
                }
            ],
        )
        self.assertEqual(page["nextToken"], "opaque/+?=&")
        self.assertEqual(urlsplit(self.requests[0][1]).path, "/api/v2/apps")
        self.assertEqual(
            parse_qs(urlsplit(self.requests[0][1]).query)["nextToken"], ["opaque/+?=&"]
        )
        self.client.definition(page["items"][0]["id"])
        self.assertEqual(
            urlsplit(self.requests[1][1]).path, "/api/v3/app-definition/appdef_synthetic"
        )

    def test_discovery_rejects_malformed_responses_and_reference_paths(self):
        for body in (
            {"apps": "bad"},
            {"apps": [42]},
            {"apps": [], "nextToken": 42},
            {"apps": [{"appDefinition": "bad"}]},
            {"apps": [{"appDefinition": {"id": "../escape"}}]},
        ):
            self.body = body
            with self.assertRaises(LifecycleError):
                self.client.discover_definitions()

    def test_manifest_uses_verified_v2_json_request_and_yaml_response(self):
        from rebeca.launcher_manifest import load_manifest

        manifest = load_manifest(ROOT / "examples/shared-launcher/benchling-manifest.yaml")
        result = self.client.publish_launcher_manifest("appdef_synthetic", manifest)
        self.assertEqual(result, manifest)
        method, path, headers, body = self.requests[0]
        self.assertEqual(method, "PUT")
        self.assertEqual(
            path, "/api/v2-beta/app-definitions/appdef_synthetic/versions/0.1.0/manifest.yaml"
        )
        self.assertEqual(json.loads(body), manifest)
        self.assertEqual(headers["Content-Type"], "application/json")
        manifest["features"][0]["type"] = "unsupported"
        with self.assertRaises(ValueError):
            self.client.publish_launcher_manifest("appdef_synthetic", manifest)
        self.assertEqual(len(self.requests), 1)

    def test_identifiers_origins_tokens_and_query_boundaries(self):
        for origin in (self.origin, "https://user:secret@example.com", "https://example.com/path"):
            with self.subTest(origin=origin), self.assertRaises(ValueError):
                LifecycleClient(origin, lambda: "token")
        for value in ("../escape", "id?query", "id/child", "id#fragment", ""):
            with self.subTest(value=value), self.assertRaises(LifecycleError):
                self.client.definition(value)
        for value in (0, 101, True):
            with self.assertRaises(LifecycleError):
                self.client.definitions(page_size=value)
        self.client.token_provider = lambda: "secret\r\nInjected: yes"
        with self.assertRaises(LifecycleError):
            self.client.definitions()
        self.assertEqual(self.requests, [])

    def test_redirect_errors_and_writes_are_not_retried_or_exposed(self):
        for status in (302, 403, 409, 429, 503):
            self.status, self.body = status, {"secret": "must-not-leak"}
            before = len(self.requests)
            with self.assertRaises(LifecycleError) as caught:
                self.client.create({"name": "Synthetic"}, "0.1.0")
            self.assertEqual(caught.exception.status, status)
            self.assertNotIn("must-not-leak", str(caught.exception))
            self.assertEqual(len(self.requests), before + 1)

    def test_malformed_and_oversized_responses(self):
        for body in (
            b"bad json",
            b"[]",
            b"x" * (1024 * 1024 + 1),
            {"items": ["bad"]},
            {"items": [], "nextToken": 42},
        ):
            self.body = body
            with self.subTest(body_type=type(body).__name__), self.assertRaises(LifecycleError):
                self.client.definitions()

    def test_read_404_explains_beta_header_without_claiming_auth_failure(self):
        self.status, self.body = 404, {"detail": "private diagnostic details"}
        with self.assertRaises(LifecycleError) as caught:
            self.client.definitions()
        self.assertEqual(caught.exception.status, 404)
        self.assertIn("EARLY-ACCESS: true", str(caught.exception))
        self.assertNotIn("Writes", str(caught.exception))
        self.assertNotIn("private diagnostic details", str(caught.exception))


class LifecycleCLITests(unittest.TestCase):
    def invoke(self, *args):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = main(["lifecycle", *args])
        return code, stdout.getvalue(), stderr.getvalue()

    def test_plan_has_no_network_or_action_execution(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {}, clear=True):
            path = Path(directory) / "rebeca.yaml"
            path.write_text(SOURCE.read_text())
            (path.parent / "actions.py").write_text(
                "raise RuntimeError('must not run')\ndef greet(ctx): pass\n"
            )
            with patch("rebeca.lifecycle.LifecycleClient") as client:
                code, output, _ = self.invoke("plan", str(path), "--version", "0.1.0")
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(output)["body"]["version"]["versionNumber"], "0.1.0")
            client.assert_not_called()

    def test_missing_configuration_and_conflicting_auth(self):
        with patch.dict(os.environ, {}, clear=True):
            code, _, error = self.invoke("definitions")
            self.assertEqual(code, 1)
            self.assertIn("BENCHLING_URL", error)
        with patch.dict(
            os.environ,
            {
                "BENCHLING_URL": "https://example.com",
                "BENCHLING_ACCESS_TOKEN": "secret",
                "BENCHLING_CLIENT_ID": "id",
            },
            clear=True,
        ):
            code, _, error = self.invoke("definitions")
            self.assertEqual(code, 1)
            self.assertNotIn("secret", error)

    def test_cli_dispatches_token_and_pagination(self):
        with (
            patch.dict(
                os.environ,
                {"BENCHLING_URL": "https://example.com", "BENCHLING_ACCESS_TOKEN": "synthetic"},
                clear=True,
            ),
            patch("rebeca.lifecycle_cli.LifecycleClient") as client,
        ):
            client.return_value.versions.return_value = {"items": []}
            code, _, _ = self.invoke("versions", "appdef_synthetic", "--page-size", "3")
            self.assertEqual(code, 0)
            self.assertEqual(client.call_args.args[1](), "synthetic")
            client.return_value.versions.assert_called_once_with(
                "appdef_synthetic", page_size=3, next_token=None
            )

    def test_upsert_requires_replacement_acknowledgement(self):
        with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
            self.invoke("upsert-version", "appdef_synthetic", str(SOURCE), "--version", "0.2.0")

    def test_user_mode_login_then_request_without_app_identity_fallback(self):
        from rebeca.delegated_auth import LoginRequired

        with (
            patch.dict(
                os.environ,
                {"BENCHLING_URL": "https://example.com", "BENCHLING_AUTH_MODE": "user"},
                clear=True,
            ),
            patch("rebeca.delegated_auth.DelegatedCredentials.from_env") as credentials,
            patch("rebeca.lifecycle_cli.AppCredentials") as app,
            patch("rebeca.lifecycle_cli.LifecycleClient") as client,
        ):
            credentials.return_value.side_effect = LoginRequired("Login needed")
            client.return_value.definitions.side_effect = LifecycleError("HTTP 404", status=404)
            code, _, _ = self.invoke("definitions")
            self.assertEqual(code, 1)
            credentials.return_value.login.assert_called_once()
            app.assert_not_called()
            self.assertIs(client.call_args.args[1], credentials.return_value)
