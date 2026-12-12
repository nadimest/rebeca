"""Minimal setup and fixed-app signed identity discovery; fixtures are synthetic."""

import base64
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from rebeca.authoring_api import AuthoringFailure
from rebeca.benchling_setup import BenchlingSetup
from rebeca.canvas_client import CanvasAPIError
from rebeca.compute import OperationStore
from rebeca.onboarding import OnboardingService, runtime_credentials
from rebeca.panel import create_app
from rebeca.service import Supervisor, create_gateway
from rebeca.webhooks import JwksCache
from test_onboarding import SETUP
from test_webhooks import jwk

REQUEST = {k: SETUP[k] for k in ("name", "base_url", "client_id", "client_secret")}
APP = {
    "installation_id": "app_synthetic",
    "app_definition_id": "appdef_synthetic",
    "name": "Synthetic launcher",
}


class ConnectionJourneyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.apps = [APP]
        self.adapter = SimpleNamespace(
            discover=lambda *args: self.apps, probe=lambda *args: {"code": "access_verified"}
        )
        self.service = OnboardingService(
            self.root, adapter=self.adapter, public_url="https://webhook.example.org"
        )
        with OperationStore(self.root) as store:
            store.configure("operator-compute", 2, 4)
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.cache = JwksCache("appdef_synthetic", loader=lambda: {"keys": [jwk(self.key)]})

    def signed(self, payload):
        body = json.dumps(payload).encode()
        timestamp = str(int(time.time()))
        signature = self.key.sign(
            b"evt_setup." + timestamp.encode() + b"." + body, ec.ECDSA(hashes.SHA256())
        )
        return body, {
            "Webhook-Id": "evt_setup",
            "Webhook-Timestamp": timestamp,
            "Webhook-Signature": "v1bder," + base64.b64encode(signature).decode(),
        }

    def payload(self):
        return {
            "version": "0",
            "channel": "app_signals",
            "baseURL": SETUP["base_url"],
            "tenantId": SETUP["tenant_id"],
            "app": {"id": SETUP["installation_id"]},
            "appDefinition": {"id": SETUP["app_definition_id"]},
            "message": {"type": "v2.app.installed"},
        }

    def test_generated_identity_defaults_private_credentials_and_multiple_app_selection(self):
        self.apps = [APP, {**APP, "installation_id": "app_second", "name": "Second launcher"}]
        response = self.service.create(REQUEST)
        self.assertTrue(response["needs_selection"])
        self.assertEqual(self.service.list()["connections"], [])
        self.assertNotIn("synthetic-secret", json.dumps(response))
        connection = self.service.create({**REQUEST, "installation_id": "app_synthetic"})
        t = connection["target"]
        self.assertRegex(t["id"], "^connection-[0-9a-f]{32}$")
        self.assertIsNone(t["installation"]["tenant_id"])
        self.assertFalse(connection["ready"])
        self.assertFalse(t["enabled"])
        self.assertEqual(
            (t["modal_app"], t["user_ceiling"], t["event_allowance"]), ("operator-compute", "*", 20)
        )
        self.assertEqual(
            runtime_credentials(self.root, t["id"])["client_secret"], "synthetic-secret"
        )
        self.assertNotIn("synthetic-secret", json.dumps(connection))
        self.assertNotIn(b"synthetic-secret", (self.root / "dispatch.sqlite3").read_bytes())
        self.assertIn(t["id"], connection["webhook_url"])
        commands, _ = Supervisor(self.root, "https://webhook.example.org").desired()
        self.assertFalse(any(k.startswith("worker:") for k in commands))
        with self.assertRaises(AuthoringFailure):
            self.service.create({**REQUEST, "installation_id": "app_synthetic"})
        with self.assertRaises(ValueError):
            self.service.create({**REQUEST, "modal_app": "browser-selected"})

    def test_missing_apps_auth_failures_and_selection_mismatch_do_not_save(self):
        self.apps = []
        with self.assertRaises(AuthoringFailure) as cm:
            self.service.create(REQUEST)
        self.assertEqual(cm.exception.code, "no_installed_apps")
        self.apps = [APP]
        with self.assertRaises(ValueError):
            self.service.create({**REQUEST, "installation_id": "app_foreign"})
        self.adapter.discover = lambda *args: (_ for _ in ()).throw(
            CanvasAPIError("synthetic-secret", status=403)
        )
        with self.assertRaises(AuthoringFailure) as cm:
            self.service.create(REQUEST)
        self.assertEqual(cm.exception.code, "insufficient_permissions")
        self.assertNotIn("synthetic-secret", str(cm.exception))
        self.assertEqual(self.service.list()["connections"], [])

    def test_pending_verification_and_ready_settings_keep_identity_and_disabled_status(self):
        connection = self.service.create(REQUEST)
        target = connection["target"]["id"]
        with patch.object(self.service, "probe_endpoint", return_value="reachable"):
            checked = self.service.verify(target)
        self.assertFalse(checked["ready"])
        self.assertEqual(checked["diagnostic"]["code"], "access_verified")
        self.assertIsNotNone(checked["checked"])
        legacy = self.service.save("legacy", {**SETUP, "installation_id": "app_legacy"})
        from rebeca.deployments import DeploymentStore

        with DeploymentStore(self.root) as store:
            store.configure(
                "legacy",
                "Disabled",
                legacy["target"]["installation"],
                "rebeca_workflows",
                "fixture-app",
                ["usr_fixture"],
                20,
                enabled=False,
            )
        changed = self.service.settings(
            "legacy", {"expected_version": 2, "users": "*", "event_allowance": 50}
        )
        self.assertFalse(changed["target"]["enabled"])
        self.assertEqual(changed["target"]["installation"], legacy["target"]["installation"])

    def test_only_matching_verified_delivery_can_finish_and_pins_tenant_afterward(self):
        connection = self.service.create(REQUEST)
        target = connection["target"]["id"]
        path = "/webhook/" + target + "/lifecycle"
        with (
            patch("rebeca.webhooks.JwksCache", return_value=self.cache),
            TestClient(create_gateway(self.root)) as client,
        ):
            self.assertEqual(client.get("/webhook/" + target + "/health").status_code, 200)
            self.assertEqual(client.post(path, json=self.payload()).status_code, 403)
            for mutation in (
                {"baseURL": "https://different.benchling.com"},
                {"app": {"id": "app_foreign"}},
                {"appDefinition": {"id": "appdef_foreign"}},
                {"tenantId": "invalid"},
                {"message": {"type": "unsupported"}},
            ):
                body, headers = self.signed({**self.payload(), **mutation})
                self.assertEqual(client.post(path, content=body, headers=headers).status_code, 403)
                self.assertFalse(self.service.read(target)["ready"])
            body, headers = self.signed(self.payload())
            self.assertEqual(client.post(path, content=body, headers=headers).status_code, 200)
            self.assertEqual(client.post(path, content=body, headers=headers).status_code, 200)
            complete = self.service.read(target)
            self.assertTrue(complete["ready"])
            self.assertEqual(complete["target"]["installation"]["tenant_id"], "ten_synthetic")
            self.assertEqual(complete["target"]["version"], 2)
            body, headers = self.signed({**self.payload(), "tenantId": "ten_foreign"})
            self.assertEqual(client.post(path, content=body, headers=headers).status_code, 403)
        commands, _ = Supervisor(self.root, "https://webhook.example.org").desired()
        self.assertIn("worker:" + target, commands)
        self.assertFalse((self.root / ("ingress-" + target + ".sqlite3")).exists())

    def test_first_canvas_delivery_is_retained_after_binding_not_dropped(self):
        connection = self.service.create(REQUEST)
        target = connection["target"]["id"]
        payload = json.loads(
            (Path(__file__).parent / "fixtures/benchling/initialized.json").read_text()
        )
        payload.update(
            baseURL=SETUP["base_url"],
            tenantId=SETUP["tenant_id"],
            app={"id": SETUP["installation_id"]},
            appDefinition={"id": SETUP["app_definition_id"]},
        )
        payload["message"]["featureId"] = "rebeca_workflows"
        body, headers = self.signed(payload)
        with (
            patch("rebeca.webhooks.JwksCache", return_value=self.cache),
            TestClient(create_gateway(self.root)) as client,
        ):
            path = "/webhook/" + target + "/canvas"
            self.assertEqual(client.post(path, content=body, headers=headers).status_code, 200)
            self.assertEqual(client.post(path, content=body, headers=headers).status_code, 200)
        self.assertTrue(self.service.read(target)["ready"])
        import sqlite3

        with sqlite3.connect(self.root / ("ingress-" + target + ".sqlite3")) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM inbox").fetchone()[0], 1)

    def test_stable_base_accepts_signed_lifecycle_then_canvas_and_keeps_suffix_checks(self):
        target = self.service.create(REQUEST)["target"]["id"]
        path = "/webhook/" + target
        body, headers = self.signed(self.payload())
        with (
            patch("rebeca.webhooks.JwksCache", return_value=self.cache),
            TestClient(create_gateway(self.root)) as client,
        ):
            wrong = client.post(path + "/canvas", content=body, headers=headers)
            self.assertEqual(wrong.status_code, 403)
            self.assertEqual(wrong.json()["code"], "route_mismatch")
            self.assertFalse(self.service.read(target)["ready"])
            for route in (path, path, path + "/lifecycle"):
                self.assertEqual(client.post(route, content=body, headers=headers).status_code, 200)
            current = self.service.read(target)
            self.assertTrue(current["ready"])
            self.assertEqual(current["last_delivery"]["code"], "accepted_lifecycle")
            self.assertFalse((self.root / ("ingress-" + target + ".sqlite3")).exists())
            payload = json.loads(
                (Path(__file__).parent / "fixtures/benchling/initialized.json").read_text()
            )
            payload.update(
                baseURL=SETUP["base_url"],
                tenantId=SETUP["tenant_id"],
                app={"id": SETUP["installation_id"]},
                appDefinition={"id": SETUP["app_definition_id"]},
            )
            payload["message"]["featureId"] = "rebeca_workflows"
            body, headers = self.signed(payload)
            self.assertEqual(client.post(path, content=body, headers=headers).status_code, 200)
            self.assertEqual(
                client.post(path + "/canvas", content=body, headers=headers).status_code, 200
            )
            self.assertEqual(self.service.read(target)["last_delivery"]["code"], "accepted_canvas")

    def test_rejection_diagnostics_are_sanitized_without_completing_setup(self):
        target = self.service.create(REQUEST)["target"]["id"]
        path = "/webhook/" + target
        with (
            patch("rebeca.webhooks.JwksCache", return_value=self.cache),
            TestClient(create_gateway(self.root)) as client,
        ):
            response = client.post(path, json={"private-fixture": "never-retain-this-payload"})
            self.assertEqual(response.status_code, 403)
            self.assertEqual(response.json()["code"], "invalid_headers")
            diagnostic = self.service.read(target)["last_delivery"]
            self.assertEqual(diagnostic["status"], 403)
            self.assertNotIn("never-retain", json.dumps(diagnostic))
            self.assertNotIn(b"never-retain", (self.root / "dispatch.sqlite3").read_bytes())
            body, headers = self.signed({**self.payload(), "message": {"type": "unsupported"}})
            response = client.post(path, content=body, headers=headers)
            self.assertEqual(response.json()["code"], "unsupported_event")
            self.assertEqual(
                self.service.read(target)["last_delivery"]["code"], "unsupported_event"
            )
            body, headers = self.signed({**self.payload(), "app": {"id": "app_foreign"}})
            response = client.post(path, content=body, headers=headers)
            self.assertEqual(response.json()["code"], "identity_mismatch")
            self.assertFalse(self.service.read(target)["ready"])

    def test_key_discovery_failure_is_retryable_and_records_no_transport_details(self):
        target = self.service.create(REQUEST)["target"]["id"]

        def fail():
            raise OSError("private-key-url-detail")

        keys = JwksCache("appdef_synthetic", loader=fail)
        body, headers = self.signed(self.payload())
        with (
            patch("rebeca.webhooks.JwksCache", return_value=keys),
            TestClient(create_gateway(self.root)) as client,
        ):
            response = client.post("/webhook/" + target, content=body, headers=headers)
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.json()["code"], "keys_unavailable")
            current = self.service.read(target)
            self.assertNotIn("private-key-url-detail", json.dumps(current))
            self.assertFalse(current["ready"])

    def test_edit_race_rolls_back_binding_and_settings_preserve_access_on_promotion(self):
        connection = self.service.create(REQUEST)
        target = connection["target"]["id"]
        changed = self.service.update(target, {"expected_version": 1, "name": "Renamed"})
        self.assertEqual(changed["target"]["version"], 2)
        self.assertEqual(
            runtime_credentials(self.root, target)["client_secret"], "synthetic-secret"
        )
        installation = {
            k: SETUP[k] for k in ("tenant_id", "installation_id", "app_definition_id", "base_url")
        }
        installation["feature_ids"] = ["rebeca_workflows"]
        with self.assertRaises(AuthoringFailure):
            self.service.finish_identity(target, installation, 1)
        self.assertFalse(self.service.read(target)["ready"])
        settings = self.service.settings(
            target, {"expected_version": 2, "users": ["usr_allowed"], "event_allowance": 5}
        )
        self.service.finish_identity(target, installation, settings["target"]["version"])
        complete = self.service.read(target)
        self.assertEqual(
            (
                complete["target"]["version"],
                complete["target"]["user_ceiling"],
                complete["target"]["event_allowance"],
            ),
            (4, ["usr_allowed"], 5),
        )
        with self.assertRaises(AuthoringFailure):
            self.service.update(target, {"expected_version": 1, "name": "Stale"})
        changed = self.service.update(
            target,
            {
                "expected_version": 4,
                "name": "Final",
                "client_id": "new-client",
                "client_secret": "new-secret",
            },
        )
        self.assertEqual(changed["target"]["modal_app"], "operator-compute")
        self.assertEqual(changed["target"]["user_ceiling"], ["usr_allowed"])
        self.assertEqual(runtime_credentials(self.root, target)["client_secret"], "new-secret")
        changed = self.service.settings(
            target, {"expected_version": 5, "users": "*", "event_allowance": 8}
        )
        self.assertEqual(changed["target"]["event_allowance"], 8)

    def test_browser_create_edit_and_settings_require_the_existing_csrf_boundary(self):
        with (
            patch("rebeca.benchling_setup.BenchlingSetup.discover", return_value=[APP]),
            TestClient(create_app(self.root), base_url="http://127.0.0.1:8769") as client,
        ):
            client.get("/")
            csrf = client.get("/session").json()["csrf"]
            headers = {"Origin": "http://127.0.0.1:8769", "X-Rebeca-CSRF": csrf}
            self.assertEqual(client.post("/connections", json=REQUEST).status_code, 403)
            response = client.post("/connections", json=REQUEST, headers=headers)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertNotIn("synthetic-secret", response.text)
            t = response.json()["target"]
            path = "/connections/" + t["id"]
            response = client.patch(
                path, json={"expected_version": 1, "name": "Edited"}, headers=headers
            )
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(
                client.patch(
                    path + "/settings",
                    json={"expected_version": 2, "users": "*", "event_allowance": 50},
                ).status_code,
                403,
            )
            response = client.patch(
                path + "/settings",
                json={"expected_version": 2, "users": "*", "event_allowance": 50},
                headers=headers,
            )
            self.assertEqual(response.status_code, 200, response.text)


class DiscoveryAdapterTests(unittest.TestCase):
    def test_discovery_is_bounded_paged_and_ignores_archived_or_legacy_apps(self):
        app = {
            "id": "app_synthetic",
            "name": "Launcher",
            "appDefinition": {"id": "appdef_synthetic"},
            "archiveRecord": None,
        }
        pages = [
            {"apps": [app, {"id": "app_legacy", "appDefinition": None}], "nextToken": "page-two"},
            {"apps": [{**app, "id": "app_archived", "archiveRecord": {}}], "nextToken": None},
        ]
        with (
            patch("rebeca.benchling_setup.AppCredentials") as credentials,
            patch("rebeca.benchling_setup.LifecycleClient") as client,
        ):
            client.return_value._request.side_effect = pages
            result = BenchlingSetup().discover(
                "https://synthetic.benchling.com",
                {"client_id": "client", "client_secret": "secret"},
            )
            self.assertEqual(
                result,
                [
                    {
                        "installation_id": "app_synthetic",
                        "app_definition_id": "appdef_synthetic",
                        "name": "Launcher",
                    }
                ],
            )
            self.assertNotIn("secret", json.dumps(result))
            credentials.return_value.assert_called_once_with()
            calls = client.return_value._request.call_args_list
            self.assertIn("pageSize=100", calls[0].args[1])
            self.assertIn("nextToken=page-two", calls[1].args[1])
            self.assertTrue(
                all(c.args[0] == "GET" and c.kwargs["api_version"] == "v2" for c in calls)
            )
