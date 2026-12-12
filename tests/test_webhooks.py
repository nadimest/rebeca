import base64
import json
import unittest
from pathlib import Path

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

from rebeca.runtime import LocalRuntime
from rebeca.webhooks import Installation, JwksCache, WebhookError, receive

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures/benchling"


def jwk(private):
    numbers = private.public_key().public_numbers()

    def encode(n):
        return base64.urlsafe_b64encode(n.to_bytes(32)).decode().rstrip("=")

    return {"kty": "EC", "crv": "P-256", "x": encode(numbers.x), "y": encode(numbers.y)}


class WebhookTests(unittest.TestCase):
    def setUp(self):
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.clock = 1000
        self.document = {"keys": [jwk(self.key)]}
        self.calls = 0
        self.cache = JwksCache("appdef_synthetic", loader=self.loader, clock=lambda: self.clock)
        self.installation = Installation(
            "ten_synthetic",
            "app_synthetic",
            "appdef_synthetic",
            "https://synthetic.benchling.com",
            frozenset({"hello", "assay"}),
        )

    def loader(self):
        self.calls += 1
        return self.document

    def signed(self, body, version="v1bder", timestamp="1000", key=None):
        signature = (key or self.key).sign(
            b"evt_synthetic." + timestamp.encode() + b"." + body, ec.ECDSA(hashes.SHA256())
        )
        if version == "v1b":
            r, s = decode_dss_signature(signature)
            signature = r.to_bytes(32) + s.to_bytes(32)
        return {
            "Webhook-Id": "evt_synthetic",
            "Webhook-Timestamp": timestamp,
            "Webhook-Signature": version + "," + base64.b64encode(signature).decode(),
        }

    def process(self, body, headers=None):
        return receive(body, headers or self.signed(body), self.installation, self.cache, now=1000)

    def test_documented_lifecycle_shapes(self):
        for kind in ("created", "initialized", "interaction"):
            body = (FIXTURES / f"{kind}.json").read_bytes()
            result = self.process(body)
            self.assertEqual(result.kind, kind)
            if kind == "initialized":
                self.assertIsNone(result.canvas_id)
                self.assertEqual(result.resource_id, "assay_synthetic")
                with self.assertRaises(WebhookError):
                    result.interaction({})

    def test_raw_and_der_signatures_and_multiple_signatures(self):
        body = (FIXTURES / "interaction.json").read_bytes()
        for version in ("v1b", "v1bder", "v2bder"):
            headers = self.signed(body, version)
            headers["Webhook-Signature"] = "v1bder,AAAA " + headers["Webhook-Signature"]
            self.assertEqual(self.process(body, headers).event_id, "evt_synthetic")

    def test_tampering_and_timestamp_rejection(self):
        body = (FIXTURES / "interaction.json").read_bytes()
        with self.assertRaises(WebhookError):
            self.process(body + b" ", self.signed(body))
        for timestamp in ("699", "1301", "NaN", "", "1e3"):
            with self.subTest(timestamp=timestamp), self.assertRaises(WebhookError):
                self.process(body, self.signed(body, timestamp=timestamp))
        self.assertEqual(self.calls, 1)

    def test_signed_wrong_identity_or_shape_rejected(self):
        source = json.loads((FIXTURES / "interaction.json").read_bytes())
        mutations = [
            lambda p: p.update(tenantId="ten_other"),
            lambda p: p["app"].update(id="app_other"),
            lambda p: p["appDefinition"].update(id="appdef_other"),
            lambda p: p.update(baseURL="https://attacker.invalid"),
            lambda p: p["message"].update(featureId="unknown"),
            lambda p: p["message"].update(type="v2.app.installed"),
            lambda p: p["message"].pop("buttonId"),
        ]
        for mutate in mutations:
            payload = json.loads(json.dumps(source))
            mutate(payload)
            body = json.dumps(payload).encode()
            with self.assertRaises(WebhookError):
                self.process(body)

    def test_invalid_json_and_duplicate_fields(self):
        for body in (b"not-json", b"[]", b'{"version":"0","version":"0"}'):
            with self.assertRaises(WebhookError):
                self.process(body)

    def test_rotation_and_refresh_rate_limit(self):
        body = (FIXTURES / "interaction.json").read_bytes()
        self.process(body)
        rotated = ec.generate_private_key(ec.SECP256R1())
        self.document = {"keys": [jwk(rotated)]}
        with self.assertRaises(WebhookError):
            self.process(body, self.signed(body, key=rotated))
        self.assertEqual(self.calls, 1)
        self.clock += 60
        self.process(body, self.signed(body, key=rotated))
        self.assertEqual(self.calls, 2)
        self.clock += 6 * 60 * 60
        self.process(body, self.signed(body, key=rotated))
        self.assertEqual(self.calls, 3)

    def test_malformed_keys_fail_closed(self):
        body = (FIXTURES / "interaction.json").read_bytes()
        self.document = {"keys": [{"kty": "EC", "crv": "P-256", "x": "invalid", "y": "invalid"}]}
        with self.assertRaises(WebhookError):
            self.process(body)

    def test_signed_interaction_dispatches_and_deduplicates(self):
        body = (FIXTURES / "interaction.json").read_bytes()
        event = self.process(body)
        with LocalRuntime(ROOT / "examples/hello-canvas/rebeca.yaml") as runtime:
            first = runtime.dispatch(event.interaction({}))
            second = runtime.dispatch(self.process(body).interaction({}))
            self.assertEqual(first["state"], {"clicks": 1})
            self.assertTrue(second["duplicate"])

    def test_tenant_and_installation_state_do_not_collide(self):
        body = (FIXTURES / "interaction.json").read_bytes()
        one = self.process(body)
        other = json.loads(body)
        other["tenantId"], other["app"]["id"] = "ten_other", "app_other"
        encoded = json.dumps(other).encode()
        trusted = Installation(
            "ten_other",
            "app_other",
            "appdef_synthetic",
            self.installation.base_url,
            self.installation.feature_ids,
        )
        two = receive(encoded, self.signed(encoded), trusted, self.cache, now=1000)
        with LocalRuntime(ROOT / "examples/hello-canvas/rebeca.yaml") as runtime:
            self.assertEqual(runtime.dispatch(one.interaction({}))["state"], {"clicks": 1})
            self.assertEqual(runtime.dispatch(two.interaction({}))["state"], {"clicks": 1})

    def test_header_and_key_configuration_fail_before_parsing(self):
        body = (FIXTURES / "interaction.json").read_bytes()
        headers = self.signed(body)
        headers["webhook-id"] = headers["Webhook-Id"]
        with self.assertRaises(WebhookError):
            self.process(body, headers)
        with self.assertRaises(WebhookError):
            receive(
                body,
                self.signed(body),
                self.installation,
                JwksCache("appdef_other", loader=self.loader),
                now=1000,
            )
        self.assertEqual(self.calls, 0)

    def test_jwks_outage_fails_closed_and_is_rate_limited(self):
        body = (FIXTURES / "interaction.json").read_bytes()
        self.document = {"keys": []}
        for _ in range(2):
            with self.assertRaises(WebhookError):
                self.process(body)
        self.assertEqual(self.calls, 1)
