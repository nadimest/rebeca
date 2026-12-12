"""Synthetic setup, signed ingress and supervisor evidence; no live compatibility claim."""

import base64
import json
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from rebeca.authoring_api import AuthoringFailure
from rebeca.canvas_client import CanvasAPIError
from rebeca.onboarding import OnboardingService, prepare_store, runtime_credentials
from rebeca.panel import create_app
from rebeca.service import Supervisor, create_gateway, StoredCredentials, process_lock
from rebeca.service_package import generate
from rebeca.webhooks import JwksCache
from test_webhooks import jwk


SETUP = {
    "expected_version": 0,
    "name": "Synthetic lab",
    "tenant_id": "ten_synthetic",
    "installation_id": "app_synthetic",
    "app_definition_id": "appdef_synthetic",
    "base_url": "https://synthetic.benchling.com",
    "modal_app": "fixture-app",
    "users": ["usr_fixture"],
    "event_allowance": 20,
    "client_id": "synthetic-client",
    "client_secret": "synthetic-secret",
}


class OnboardingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.adapter = SimpleNamespace(
            probe=lambda *args: {"code": "access_verified", "canvas_read": False}
        )
        self.service = OnboardingService(self.root, adapter=self.adapter)

    def test_credentials_are_private_durable_rotatable_and_never_returned(self):
        first = self.service.save("lab", SETUP)
        self.assertTrue(first["credentials_configured"])
        self.assertNotIn("synthetic-secret", json.dumps(first))
        self.assertEqual(runtime_credentials(self.root, "lab")["client_secret"], "synthetic-secret")
        self.assertEqual((self.root / "secrets/connections.key").stat().st_mode & 0o777, 0o600)
        self.assertNotIn(b"synthetic-secret", (self.root / "dispatch.sqlite3").read_bytes())
        updated = self.service.save(
            "lab", {**SETUP, "expected_version": 1, "client_secret": "rotated-secret"}
        )
        self.assertEqual(updated["target"]["version"], 2)
        stored = StoredCredentials(self.root, "lab", SETUP["base_url"])
        with patch("rebeca.canvas_client.AppCredentials.__call__", return_value="access"):
            self.assertEqual(stored(), "access")
            self.assertEqual(stored.provider.client_secret, "rotated-secret")
            self.service.save("lab", {**SETUP, "expected_version": 2})
            stored()
            self.assertEqual(stored.provider.client_secret, "synthetic-secret")
        with self.assertRaises(AuthoringFailure):
            self.service.save("lab", SETUP)
        self.assertEqual(runtime_credentials(self.root, "lab")["client_secret"], "synthetic-secret")

    def test_failed_atomic_save_does_not_leave_target_or_credentials(self):
        self.service.save("lab", SETUP)
        with patch("rebeca.onboarding.credential_cipher") as cipher:
            cipher.return_value.encrypt.return_value = object()  # SQLite cannot bind this.
            with self.assertRaises(Exception):
                self.service.save("other", {**SETUP, "installation_id": "app_other"})
        self.assertEqual(len(self.service.list()["connections"]), 1)

    def test_access_failures_are_distinct_and_transport_details_are_sanitized(self):
        self.service.save("lab", SETUP)
        for status, code in (
            (401, "invalid_credentials"),
            (403, "insufficient_permissions"),
            (404, "installation_or_resource_unavailable"),
            (429, "rate_limited"),
            (None, "benchling_unreachable"),
        ):

            def fail(*args):
                raise CanvasAPIError("do-not-return-private-detail", status=status)

            self.adapter.probe = fail
            result = self.service.verify("lab")
            self.assertEqual(result["diagnostic"]["code"], code)
            self.assertNotIn("do-not-return", json.dumps(result))
        self.adapter.probe = lambda *args: {"code": "access_verified"}
        self.assertEqual(self.service.verify("lab")["diagnostic"]["code"], "access_verified")
        (self.root / "secrets/connections.key").unlink()
        self.assertEqual(self.service.verify("lab")["diagnostic"]["code"], "credentials_unreadable")

    def test_missing_credentials_stopped_processes_stale_checks_and_clock_skew(self):
        data = {k: v for k, v in SETUP.items() if not k.startswith("client_")}
        self.service.save("lab", data)
        result = self.service.verify("lab")
        self.assertEqual(result["diagnostic"]["code"], "missing_credentials")
        self.assertEqual(result["worker"], "stopped")
        with prepare_store(self.root) as store:
            store.observe("lab", "worker_seen")
        self.assertEqual(self.service.read("lab")["worker"], "running")
        later = OnboardingService(self.root, clock=lambda: time.time() + 30)
        self.assertEqual(later.read("lab")["worker"], "stopped")
        self.adapter.probe = lambda *args: self.service.save(
            "lab", {**SETUP, "expected_version": 1}
        )
        self.service.save("lab", {**SETUP, "expected_version": 1})

        def racing(*args):
            self.service.save("lab", {**SETUP, "expected_version": 2})
            return {"code": "access_verified"}

        self.adapter.probe = racing
        with self.assertRaises(AuthoringFailure):
            self.service.verify("lab")
        self.assertIsNone(self.service.read("lab")["checked"])

    def test_browser_boundary_rejects_secret_echoes_and_authoring_cannot_manage_connections(self):
        app = create_app(self.root)
        with TestClient(app, base_url="http://127.0.0.1:8769") as client:
            self.assertEqual(client.get("/connections").status_code, 401)
            client.get("/")
            csrf = client.get("/session").json()["csrf"]
            headers = {"Origin": "http://127.0.0.1:8769", "X-Rebeca-CSRF": csrf}
            self.assertEqual(client.put("/connections/lab", json=SETUP).status_code, 403)
            bad = client.put(
                "/connections/lab", json={**SETUP, "unknown": "synthetic-secret"}, headers=headers
            )
            self.assertEqual(bad.status_code, 422)
            self.assertNotIn("synthetic-secret", bad.text)
            result = client.put("/connections/lab", json=SETUP, headers=headers)
            self.assertEqual(result.status_code, 200, result.text)
            self.assertNotIn("synthetic-secret", result.text)
            self.assertEqual(
                client.put("/connections/lab", json=SETUP, headers=headers).status_code, 409
            )
            self.assertEqual(client.get("/connections/launcher-manifest").status_code, 200)
            self.assertEqual(client.get("/assets/connections.js").status_code, 200)
            self.assertFalse(client.get("/api/v1/capabilities").json()["execution"])

    def test_gateway_queues_only_signed_scoped_events_and_health_is_not_signed_evidence(self):
        self.service.save("lab", SETUP)
        key = ec.generate_private_key(ec.SECP256R1())
        cache = JwksCache("appdef_synthetic", loader=lambda: {"keys": [jwk(key)]})
        with patch("rebeca.webhooks.JwksCache", return_value=cache):
            gateway = TestClient(create_gateway(self.root))
            self.addCleanup(gateway.close)
            health = gateway.get("/webhook/lab/health")
            self.assertEqual(
                health.json(), {"endpoint_id": self.service.read("lab")["endpoint_id"]}
            )
            self.assertIsNone(self.service.read("lab")["signed_delivery_seen"])
            self.assertEqual(gateway.get("/webhook/missing/health").status_code, 404)
            payload = json.loads(
                (Path(__file__).parent / "fixtures/benchling/created.json").read_text()
            )
            payload["message"]["featureId"] = "rebeca_workflows"
            body = json.dumps(payload).encode()
            timestamp = str(int(time.time()))
            signature = key.sign(
                b"evt_test." + timestamp.encode() + b"." + body, ec.ECDSA(hashes.SHA256())
            )
            headers = {
                "Webhook-Id": "evt_test",
                "Webhook-Timestamp": timestamp,
                "Webhook-Signature": "v1bder," + base64.b64encode(signature).decode(),
            }
            self.assertEqual(gateway.post("/webhook/lab/canvas", content=body).status_code, 403)
            self.assertEqual(
                gateway.post("/webhook/lab/canvas", content=body, headers=headers).status_code, 200
            )
            self.assertEqual(
                gateway.post("/webhook/lab/canvas", content=body, headers=headers).status_code, 200
            )
            self.assertIsNotNone(self.service.read("lab")["signed_delivery_seen"])
            foreign = json.dumps({**payload, "tenantId": "ten_other"}).encode()
            signature = key.sign(
                b"evt_test." + timestamp.encode() + b"." + foreign, ec.ECDSA(hashes.SHA256())
            )
            headers["Webhook-Signature"] = "v1bder," + base64.b64encode(signature).decode()
            self.assertEqual(
                gateway.post("/webhook/lab/canvas", content=foreign, headers=headers).status_code,
                403,
            )
            self.assertEqual(gateway.get("/connections").status_code, 404)
            installed = json.dumps(
                {**payload, "message": {"type": "v2.app.installed", "deprecated": False}}
            ).encode()
            signature = key.sign(
                b"evt_test." + timestamp.encode() + b"." + installed, ec.ECDSA(hashes.SHA256())
            )
            headers["Webhook-Signature"] = "v1bder," + base64.b64encode(signature).decode()
            self.assertEqual(
                gateway.post(
                    "/webhook/lab/lifecycle", content=installed, headers=headers
                ).status_code,
                200,
            )
            self.assertEqual(
                gateway.post("/webhook/lab/canvas", content=installed, headers=headers).status_code,
                403,
            )
        import sqlite3

        with sqlite3.connect(self.root / "ingress-lab.sqlite3") as db:
            self.assertEqual(db.execute("SELECT count(*) FROM inbox").fetchone()[0], 1)

    def test_supervisor_discovers_connections_restarts_with_backoff_and_owns_one_service(self):
        processes = []

        class Child:
            pid = 999999
            returncode = None

            def poll(self):
                return self.returncode

            def wait(self, **kwargs):
                self.returncode = 0

        def spawn(command, **kwargs):
            child = Child()
            processes.append((command, child))
            return child

        now = [100.0]
        supervisor = Supervisor(
            self.root, "https://webhook.example.org", popen=spawn, clock=lambda: now[0]
        )
        supervisor.tick()
        self.assertEqual(len(processes), 3)
        self.service.save("lab", SETUP)
        supervisor.tick()
        self.assertEqual(len(processes), 4)
        self.assertEqual(self.service.read("lab")["worker"], "running")
        processes[-1][1].returncode = 1
        supervisor.tick()
        self.assertEqual(len(processes), 4)
        now[0] += 3
        supervisor.tick()
        self.assertEqual(len(processes), 5)
        self.assertNotIn("synthetic-secret", json.dumps([p[0] for p in processes]))
        with process_lock(self.root, "service"):
            with self.assertRaises(BlockingIOError), process_lock(self.root, "service"):
                pass
        with patch("os.killpg") as kill:
            supervisor.stop()
            self.assertTrue(kill.called)

    def test_generate_persistent_host_configuration_without_mutating_the_host(self):
        args = SimpleNamespace(
            state_dir=self.root / "workspace",
            public_url="https://webhook.example.org",
            user="rebeca",
            executable="/opt/rebeca/.venv/bin/rebeca",
            output=self.root / "package",
            port=8768,
            panel_port=8769,
            modal_app="fixture-app",
            build_allowance=4,
            test_event_allowance=40,
        )
        generate(args)
        self.assertIn("Restart=on-failure", (args.output / "rebeca.service").read_text())
        self.assertIn("KillMode=control-group", (args.output / "rebeca.service").read_text())
        self.assertNotIn("8769", (args.output / "Caddyfile").read_text())
        self.assertFalse(args.state_dir.exists())
        with self.assertRaises(FileExistsError):
            generate(args)
