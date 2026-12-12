"""Hosted operator authentication must precede the local workspace boundary."""

import base64
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from rebeca.hosting import configure_compute, create_hosted_app, HostedSupervisor
from rebeca.compute import OperationStore


class HostingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.clock = [1000.0]
        self.origin = "https://rebeca.example.org"
        self.authorization = "Basic " + base64.b64encode(b"operator:" + b"s" * 40).decode()
        self.headers = {"X-Forwarded-Proto": "https", "Authorization": self.authorization}
        self.app = create_hosted_app(
            self.root, self.origin, "operator", "s" * 40, clock=lambda: self.clock[0]
        )
        self.client = TestClient(self.app, base_url=self.origin)
        self.addCleanup(self.client.close)

    def test_anonymous_cookie_only_wrong_password_wrong_host_and_cleartext_are_denied(self):
        self.assertEqual(self.client.get("/_health").status_code, 200)
        denied = self.client.get("/", headers={"X-Forwarded-Proto": "https"})
        self.assertEqual(denied.status_code, 401)
        self.assertIn("Basic", denied.headers["www-authenticate"])
        self.assertNotIn("set-cookie", denied.headers)
        self.assertEqual(
            self.client.get(
                "/", headers={**self.headers, "Authorization": "Basic wrong"}
            ).status_code,
            401,
        )
        self.assertEqual(
            self.client.get("/", headers={**self.headers, "Host": "foreign.invalid"}).status_code,
            400,
        )
        self.assertEqual(
            self.client.get("/", headers={**self.headers, "X-Forwarded-Proto": "http"}).status_code,
            400,
        )
        self.client.get("/", headers=self.headers)
        self.assertEqual(
            self.client.get("/operations", headers={"X-Forwarded-Proto": "https"}).status_code, 401
        )

    def test_authenticated_session_secure_cookie_csrf_and_public_origin(self):
        page = self.client.get("/", headers=self.headers)
        self.assertEqual(page.status_code, 200)
        self.assertIn("; Secure", page.headers["set-cookie"])
        self.assertIn("HttpOnly", page.headers["set-cookie"])
        self.assertIn("strict-transport-security", page.headers)
        session = self.client.get("/session", headers=self.headers).json()
        self.assertEqual(session["mode"], "hosted_single_operator")
        self.assertEqual(session["mcp_config"], {})
        headers = {**self.headers, "Origin": self.origin, "X-Rebeca-CSRF": session["csrf"]}
        data = {
            "project_id": "lab",
            "name": "Synthetic hosted project",
            "files": {"notes.txt": "fixture"},
        }
        self.assertEqual(
            self.client.post("/api/v1/projects", json=data, headers=self.headers).status_code, 403
        )
        self.assertEqual(
            self.client.post(
                "/api/v1/projects",
                json=data,
                headers={**headers, "Origin": "https://foreign.invalid"},
            ).status_code,
            403,
        )
        response = self.client.post("/api/v1/projects", json=data, headers=headers)
        self.assertEqual(response.status_code, 201, response.text)
        self.assertNotIn(self.authorization, response.text)

    def test_expired_authenticated_session_can_renew_at_home(self):
        self.client.get("/", headers=self.headers)
        self.clock[0] += 8 * 3600 + 1
        self.assertEqual(self.client.get("/session", headers=self.headers).status_code, 401)
        self.assertEqual(self.client.get("/", headers=self.headers).status_code, 200)
        self.assertEqual(self.client.get("/session", headers=self.headers).status_code, 200)

    def test_public_webhook_cannot_enter_browser_routes_without_credentials(self):
        response = self.client.post("/webhook/missing/canvas", json={})
        self.assertEqual(response.status_code, 403)
        self.assertNotIn("www-authenticate", response.headers)
        self.assertEqual(
            self.client.get("/assets/panel.js", headers={"X-Forwarded-Proto": "https"}).status_code,
            401,
        )

    def test_hosted_supervision_has_one_public_authenticator_and_separate_compute(self):
        commands, _ = HostedSupervisor(self.root, self.origin).desired()
        self.assertEqual(set(commands), {"gateway", "compute"})
        self.assertIn("rebeca.hosting", commands["gateway"])
        self.assertNotIn("s" * 40, str(commands))

    def test_incomplete_hosted_auth_configuration_fails_closed(self):
        for origin, password in (
            ("", "s" * 40),
            ("http://example.org", "s" * 40),
            (self.origin, "short"),
        ):
            with self.assertRaises(ValueError):
                create_hosted_app(self.root, origin, "operator", password)

    def test_compute_startup_preserves_policy_and_validates_complete_configuration(self):
        environment = {
            "REBECA_MODAL_APP": "hosted-fixture",
            "REBECA_BUILD_ALLOWANCE": "10",
            "REBECA_TEST_EVENT_ALLOWANCE": "100",
            "MODAL_TOKEN_ID": "fixture-id",
            "MODAL_TOKEN_SECRET": "fixture-secret",
        }
        configured = configure_compute(self.root, environment)
        self.assertEqual(configured["version"], 1)
        self.assertEqual(configure_compute(self.root, environment), configured)
        configure_compute(self.root, {})
        with OperationStore(self.root) as store:
            self.assertEqual(store.policy(), configured)
        for patch in (
            {"MODAL_TOKEN_SECRET": ""},
            {"REBECA_MODAL_APP": ""},
            {"REBECA_BUILD_ALLOWANCE": "-1"},
            {"REBECA_BUILD_ALLOWANCE": "10001"},
            {"REBECA_TEST_EVENT_ALLOWANCE": "1.5"},
        ):
            with self.assertRaises(ValueError):
                configure_compute(self.root, {**environment, **patch})
        self.client.get("/", headers=self.headers)
        response = self.client.get("/connections", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["compute_policy"], configured)
        self.assertNotIn("fixture-secret", response.text)
