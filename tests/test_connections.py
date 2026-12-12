import copy
import contextlib
import io
from pathlib import Path
from unittest.mock import patch
import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from rebeca.benchling_scientific import CustomEntityAdapter
from rebeca.connections import ConnectionBroker, ConnectionError, Principal


class ConnectionsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.calls = []
        self.entity = {
            "id": "bfi_synthetic",
            "modifiedAt": "v1",
            "fields": {
                "Measurement": {"value": 4.0},
                "Result": {"value": None},
                "Private": {"value": "not-for-action"},
            },
        }
        self.failure = None
        test = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                self.handle_request(False)

            def do_PATCH(self):
                self.handle_request(True)

            def handle_request(self, write):
                test.calls.append((self.command, self.path, self.headers.get("Authorization")))
                if self.path != "/api/v2/custom-entities/bfi_synthetic":
                    self.send_error(404)
                    return
                if write:
                    body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                    test.assertEqual(set(body), {"fields"})
                    test.entity["fields"].update(body["fields"])
                    test.entity["modifiedAt"] = "v2"
                if test.failure:
                    self.send_response(test.failure)
                    self.send_header("Location", "/do-not-follow")
                    self.end_headers()
                    self.wfile.write(b"private-response-secret-token")
                    return
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(test.entity).encode())

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.origin = f"http://127.0.0.1:{self.server.server_port}"
        self.policy = {
            "id": "development",
            "origin": self.origin,
            "installation": "installation-one",
            "release": "release-one",
            "users": ["user-one"],
            "enabled": True,
            "access_mode": "app",
            "entities": ["bfi_synthetic"],
            "read_fields": ["Measurement", "Result"],
            "write_fields": ["Result"],
        }
        self.principal = Principal("installation-one", "release-one", "user-one")
        self.adapter = CustomEntityAdapter(
            self.origin, lambda: "synthetic-token", allow_loopback=True
        )
        self.broker = self.open()

    def open(self):
        return ConnectionBroker(self.temp.name, lambda: copy.deepcopy(self.policy), self.adapter)

    def tearDown(self):
        self.broker.close()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.temp.cleanup()

    def read(self, operation="read-one"):
        return self.broker.perform(self.principal, operation, "bfi_synthetic", ["Measurement"])

    def write(self, operation="write-one", expected="v1"):
        return self.broker.perform(
            self.principal,
            operation,
            "bfi_synthetic",
            ["Result"],
            values={"Result": 8.0},
            expected=expected,
        )

    def test_read_compute_write_restart_and_replay(self):
        snapshot = self.read()
        self.assertEqual(snapshot["result"]["fields"], {"Measurement": 4.0})
        computed = snapshot["result"]["fields"]["Measurement"] * 2
        result = self.broker.perform(
            self.principal,
            "write-one",
            "bfi_synthetic",
            ["Result"],
            values={"Result": computed},
            expected=snapshot["result"]["modified_at"],
        )
        self.assertEqual(result["status"], "succeeded")
        self.assertEqual(result["result"]["fields"], {"Result": 8.0})
        self.assertNotIn("Private", json.dumps(result))
        self.broker.close()
        self.broker = self.open()
        self.assertEqual(self.write(), result)
        self.assertEqual([c[0] for c in self.calls], ["GET", "GET", "PATCH"])
        self.assertTrue(all(c[2] == "Bearer synthetic-token" for c in self.calls))
        with self.assertRaises(ConnectionError):
            self.write(expected="v2")

    def test_authorization_denies_before_network_and_cached_read(self):
        self.read()
        count = len(self.calls)
        for key, value in [
            ("enabled", False),
            ("installation", "another"),
            ("release", "another"),
            ("users", ["another"]),
            ("entities", ["another"]),
            ("access_mode", "delegated"),
            ("origin", "https://another.invalid"),
            ("read_fields", ["Result"]),
        ]:
            before = copy.deepcopy(self.policy)
            self.policy[key] = value
            with self.assertRaises(ConnectionError):
                self.read()
            self.policy = before
        self.assertEqual(len(self.calls), count)
        with self.assertRaises(ConnectionError):
            self.broker.perform(self.principal, "private", "bfi_synthetic", ["Private"])
        with self.assertRaises(ConnectionError):
            self.broker.perform(
                self.principal,
                "write-input",
                "bfi_synthetic",
                ["Measurement"],
                values={"Measurement": 7},
                expected="v1",
            )

    def test_modification_conflict_never_patches(self):
        self.entity["modifiedAt"] = "changed"
        self.assertEqual(self.write()["status"], "failed")
        self.assertEqual([c[0] for c in self.calls], ["GET"])
        # Replaying the failed receipt is also effect-free.
        self.write()
        self.assertEqual(len(self.calls), 1)

    def test_uncertain_write_is_not_replayed_or_bypassed_after_restart(self):
        original = self.adapter.write

        def write_then_fail(entity, values):
            self.failure = 503
            return original(entity, values)

        self.adapter.write = write_then_fail
        result = self.write()
        self.assertEqual(result["status"], "uncertain")
        self.assertEqual(self.entity["fields"]["Result"]["value"], 8.0)
        self.assertNotIn("private-response", json.dumps(result))
        self.broker.close()
        self.broker = self.open()
        self.assertEqual(self.write(), result)
        with self.assertRaises(ConnectionError):
            self.write("another-write")
        self.assertEqual([c[0] for c in self.calls], ["GET", "PATCH"])
        with self.assertRaises(ConnectionError):
            self.broker.resolve("development", "write-one", note="checked")
        resolved = self.broker.resolve(
            "development",
            "write-one",
            note="Worker stopped, remote value reviewed",
            acknowledge_effects=True,
            confirm_worker_stopped=True,
        )
        self.assertEqual(resolved["status"], "resolved")
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.write()["status"], "resolved")

    def test_revocation_between_read_and_patch(self):
        original = self.adapter.read

        def revoke(entity):
            response = original(entity)
            self.policy["enabled"] = False
            return response

        self.adapter.read = revoke
        self.assertEqual(self.write()["status"], "failed")
        self.assertEqual([c[0] for c in self.calls], ["GET"])

    def test_redirect_and_http_errors_do_not_leak_or_follow(self):
        for code in [302, 403, 429, 500]:
            self.failure = code
            receipt = self.read(f"read-{code}")
            self.assertEqual(receipt["status"], "failed")
            self.assertNotIn("secret", json.dumps(receipt))
        self.assertEqual(len(self.calls), 4)

    def test_unresolved_crash_receipt_blocks_followup_write(self):
        self.broker.db.execute(
            "INSERT INTO connection_operations VALUES (?, ?, ?, ?, 'write', 'pending', NULL, 0, NULL)",
            ("development", "crashed", "hash", "bfi_synthetic"),
        )
        self.broker.db.commit()
        with self.assertRaises(ConnectionError):
            self.write()
        self.assertEqual(self.calls, [])

    def test_cli_read_write_and_invalid_values(self):
        from rebeca.connection_cli import main

        policy = Path(self.temp.name) / "policy.json"
        policy.write_text(json.dumps(self.policy))
        values = Path(self.temp.name) / "values.json"
        args = [
            "--policy",
            str(policy),
            "--installation",
            self.principal.installation,
            "--release",
            self.principal.release,
            "--user",
            self.principal.user,
            "--entity",
            "bfi_synthetic",
        ]
        common = ["--state-dir", self.temp.name]
        with (
            patch("rebeca.canvas_client.AppCredentials", return_value=lambda: "synthetic-token"),
            patch("rebeca.benchling_scientific.CustomEntityAdapter", return_value=self.adapter),
            patch.dict(
                "os.environ",
                {
                    "BENCHLING_SCIENTIFIC_CLIENT_ID": "test",
                    "BENCHLING_SCIENTIFIC_CLIENT_SECRET": "test",
                },
            ),
            contextlib.redirect_stdout(io.StringIO()) as output,
        ):
            self.assertEqual(
                main(
                    common + ["read"] + args + ["--operation", "cli-read", "--field", "Measurement"]
                ),
                0,
            )
            snapshot = json.loads(output.getvalue())["result"]
            values.write_text(json.dumps({"Result": snapshot["fields"]["Measurement"] * 2}))
            write = (
                common
                + ["write"]
                + args
                + [
                    "--operation",
                    "cli-write",
                    "--values",
                    str(values),
                    "--expected-modified-at",
                    snapshot["modified_at"],
                ]
            )
            self.assertEqual(main(write), 0)
            self.assertEqual(self.entity["fields"]["Result"]["value"], 8)
            values.write_text("null")
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(write), 1)

    def test_reject_nonfinite_nested_and_path_values(self):
        for value in [float("nan"), {"nested": 1}, [1]]:
            with self.assertRaises(ConnectionError):
                self.broker.perform(
                    self.principal,
                    "bad",
                    "bfi_synthetic",
                    ["Result"],
                    values={"Result": value},
                    expected="v1",
                )
        for entity in ["../escape", "bfi_synthetic?token=secret"]:
            with self.assertRaises(ConnectionError):
                self.broker.perform(self.principal, "bad", entity, ["Measurement"])
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
