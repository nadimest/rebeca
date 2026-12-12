import base64
import json
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

from rebeca.canvas_client import AppCredentials, CanvasAPIError, CanvasClient, input_values
from rebeca.inbox import Inbox
from rebeca.processor import Ingress, Processor
from rebeca.receiver import create_receiver
from rebeca.runtime import LocalRuntime
from rebeca.webhooks import CanvasEvent, Installation, JwksCache, WebhookError
from test_webhooks import jwk

ROOT = Path(__file__).resolve().parents[1]


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.clock = 1000
        self.inbox_path = Path(self.temp.name) / "inbox.sqlite3"
        self.inbox = Inbox(self.inbox_path, clock=lambda: self.clock)
        self.addCleanup(lambda: self.inbox.close())
        self.runtime = LocalRuntime(ROOT / "examples/hello-canvas/rebeca.yaml")
        self.addCleanup(lambda: self.runtime.close())
        self.patches, self.requests = [], []
        self.fail_patch = False
        self.redirect = False
        self.canvas = {"blocks": []}
        self.token_calls = 0
        owner = self

        class FakeBenchling(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                pass

            def do_GET(self):
                owner.requests.append(("GET", self.path, self.headers.get("Authorization")))
                if owner.redirect:
                    self.send_response(302)
                    self.send_header("Location", "/trap")
                    self.end_headers()
                    return
                data = json.dumps(owner.canvas).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                owner.token_calls += 1
                data = json.dumps(
                    {
                        "access_token": f"token-{owner.token_calls}",
                        "token_type": "Bearer",
                        "expires_in": 900,
                    }
                ).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_PATCH(self):
                owner.requests.append(("PATCH", self.path, self.headers.get("Authorization")))
                data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if owner.fail_patch:
                    self.send_response(503)
                    self.end_headers()
                    return
                owner.patches.append(data)
                self.send_response(200)
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"{}")

        self.fake = ThreadingHTTPServer(("127.0.0.1", 0), FakeBenchling)
        self.start_server(self.fake)
        origin = f"http://127.0.0.1:{self.fake.server_port}"
        self.installation = Installation(
            "ten_synthetic",
            "app_synthetic",
            "appdef_synthetic",
            origin,
            frozenset({"hello", "assay"}),
        )
        self.client = CanvasClient(origin, lambda: "synthetic-token", allow_loopback=True)
        self.private = ec.generate_private_key(ec.SECP256R1())
        self.keys = JwksCache("appdef_synthetic", loader=lambda: {"keys": [jwk(self.private)]})
        self.ingress = Ingress(self.installation, self.keys, self.inbox)
        self.processor = Processor(self.inbox, self.runtime, self.client, self.installation)

    def start_server(self, server):
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        def close():
            server.shutdown()
            server.server_close()
            thread.join()

        self.addCleanup(close)

    def webhook(self, kind="interaction", event_id="evt_test"):
        payload = json.loads((ROOT / f"tests/fixtures/benchling/{kind}.json").read_text())
        payload["baseURL"] = self.installation.base_url
        body = json.dumps(payload).encode()
        timestamp = str(int(time.time()))
        signed = event_id.encode() + b"." + timestamp.encode() + b"." + body
        signature = base64.b64encode(self.private.sign(signed, ec.ECDSA(hashes.SHA256()))).decode()
        return body, {
            "Webhook-Id": event_id,
            "Webhook-Timestamp": timestamp,
            "Webhook-Signature": "v1bder," + signature,
        }

    def test_http_ack_then_processing_and_duplicate_delivery(self):
        receiver = create_receiver(self.ingress)
        self.start_server(receiver)
        body, headers = self.webhook()
        url = f"http://127.0.0.1:{receiver.server_port}/webhook/canvas"
        start = time.monotonic()
        with urlopen(Request(url, data=body, headers=headers)) as response:
            receipt = json.load(response)["receipt"]
        self.assertLess(time.monotonic() - start, 3)
        self.assertEqual(self.inbox.inspect(receipt)["status"], "queued")
        self.assertEqual(self.patches, [])
        self.processor.process_one()
        self.assertEqual(self.inbox.inspect(receipt)["status"], "completed")
        self.assertIn("Click 1", self.patches[-1]["blocks"][0]["value"])
        self.ingress.accept(body, headers)
        self.assertFalse(self.processor.process_one())
        self.assertEqual(len(self.patches), 1)
        self.assertTrue(all(r[2] == "Bearer synthetic-token" for r in self.requests))

    def test_patch_retry_does_not_execute_action_twice(self):
        body, headers = self.webhook()
        receipt = self.ingress.accept(body, headers)["receipt"]
        self.fail_patch = True
        self.processor.process_one()
        self.assertEqual(self.inbox.inspect(receipt)["stage"], "patch")
        self.assertEqual(self.inbox.inspect(receipt)["status"], "queued")
        self.fail_patch = False
        self.clock += 2
        self.processor.process_one()
        self.assertIn("Click 1", self.patches[-1]["blocks"][0]["value"])
        self.assertEqual(self.inbox.inspect(receipt)["attempts"], 2)

    def test_acceptance_survives_reopen_and_initial_render(self):
        body, headers = self.webhook("created")
        receipt = self.ingress.accept(body, headers)["receipt"]
        self.inbox.close()
        self.inbox = Inbox(self.inbox_path, clock=lambda: self.clock)
        self.processor = Processor(self.inbox, self.runtime, self.client, self.installation)
        self.processor.process_one()
        self.assertEqual(self.inbox.inspect(receipt)["status"], "completed")
        self.assertEqual(self.patches[0]["blocks"][0]["value"], "Ready to run.")

    def test_expired_invocation_requires_reconciliation(self):
        body, headers = self.webhook()
        receipt = self.ingress.accept(body, headers)["receipt"]
        item = self.inbox.claim()
        self.inbox.checkpoint(item, "invoking")
        self.clock += 61
        self.assertIsNone(self.inbox.claim())
        self.assertEqual(self.inbox.inspect(receipt)["status"], "interrupted")
        with self.assertRaises(WebhookError):
            self.inbox.checkpoint(item, "patch")
        self.assertEqual(self.patches, [])

    def test_recovered_patch_uses_saved_action_result(self):
        body, headers = self.webhook()
        self.ingress.accept(body, headers)
        item = self.inbox.claim()
        event = CanvasEvent(**item["data"]["event"])
        result = self.runtime.dispatch(event.interaction({}))
        item["data"]["result"] = result["canvas"]
        self.inbox.checkpoint(item, "patch")
        self.clock += 61
        self.processor.process_one()
        self.assertIn("Click 1", self.patches[0]["blocks"][0]["value"])

    def test_queue_preserves_canvas_order_and_rejects_conflicting_ids(self):
        body, headers = self.webhook()
        event = self.ingress.accept(body, headers)
        one = self.inbox.claim()
        self.ingress.accept(*self.webhook(event_id="second"))
        self.assertIsNone(self.inbox.claim())
        self.inbox.retry(one, "transient")
        self.assertIsNone(self.inbox.claim())
        with self.assertRaises(WebhookError):
            self.inbox.enqueue(CanvasEvent(**one["data"]["event"]), body + b" ")
        self.assertEqual(self.inbox.inspect(event["receipt"])["status"], "queued")

    def test_security_boundary_and_nested_inputs(self):
        with self.assertRaises(CanvasAPIError):
            CanvasClient(self.installation.base_url, lambda: "token")
        with self.assertRaises(CanvasAPIError):
            self.client.get("../escape")
        self.redirect = True
        with self.assertRaises(WebhookError):
            self.client.get("cnvs_synthetic")
        self.assertEqual(len(self.requests), 1)
        canvas = {
            "blocks": [{"type": "SECTION", "children": [{"id": "plate", "value": "plt_fake"}]}]
        }
        self.assertEqual(input_values(canvas, {"plate"}), {"plate": "plt_fake"})

    def test_background_analysis_updates_queued_and_final_canvas(self):
        self.runtime.close()
        self.runtime = LocalRuntime(ROOT / "examples/plate-analysis/rebeca.yaml")
        self.processor = Processor(self.inbox, self.runtime, self.client, self.installation)
        self.canvas = {
            "blocks": [{"id": "plate", "value": "plt_fake"}, {"id": "analysis", "value": "Summary"}]
        }
        body, headers = self.webhook()
        payload = json.loads(body)
        payload["message"]["buttonId"] = "run"
        body = json.dumps(payload).encode()
        timestamp = headers["Webhook-Timestamp"]
        headers["Webhook-Signature"] = (
            "v1bder,"
            + base64.b64encode(
                self.private.sign(
                    b"evt_test." + timestamp.encode() + b"." + body, ec.ECDSA(hashes.SHA256())
                )
            ).decode()
        )
        self.ingress.accept(body, headers)
        self.processor.process_one()
        self.assertEqual(len(self.patches), 2)
        self.assertIn("queued", self.patches[0]["blocks"][-1]["value"])
        self.assertIn("completed for plt_fake", self.patches[1]["blocks"][-1]["value"])

    def test_unimplemented_assay_creation_is_explicit_failure(self):
        receipt = self.ingress.accept(*self.webhook("initialized"))["receipt"]
        self.processor.process_one()
        self.assertEqual(self.inbox.inspect(receipt)["status"], "failed")
        self.assertEqual(self.requests, [])

    def test_app_token_cache_refreshes_before_expiry(self):
        provider = AppCredentials(
            self.installation.base_url,
            "synthetic-client",
            "synthetic-secret",
            allow_loopback=True,
            clock=lambda: self.clock,
        )
        self.assertEqual(provider(), "token-1")
        self.assertEqual(provider(), "token-1")
        self.assertEqual(self.token_calls, 1)
        self.clock += 871
        self.assertEqual(provider(), "token-2")
        self.assertEqual(self.token_calls, 2)

    def test_receiver_rejects_tampering_and_does_not_ack_storage_failure(self):
        receiver = create_receiver(self.ingress)
        self.start_server(receiver)
        url = f"http://127.0.0.1:{receiver.server_port}/webhook"
        body, headers = self.webhook()
        with self.assertRaises(HTTPError) as tampered:
            urlopen(Request(url, data=body + b" ", headers=headers))
        self.assertEqual(tampered.exception.code, 403)
        self.inbox.close()
        with self.assertRaises(HTTPError) as unavailable:
            urlopen(Request(url, data=body, headers=headers))
        self.assertEqual(unavailable.exception.code, 503)

    def test_transient_api_failure_has_bounded_retries(self):
        receipt = self.ingress.accept(*self.webhook())["receipt"]
        self.fail_patch = True
        for _ in range(3):
            self.processor.process_one()
            self.clock += 10
        self.assertEqual(self.inbox.inspect(receipt)["status"], "failed")
        self.assertFalse(self.processor.process_one())
