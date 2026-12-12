"""Queue/admission/browser/recovery tests. Provider fixtures are not live Modal proof."""

import copy
import json
import sqlite3
import tempfile
import threading
import time
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from fastapi.testclient import TestClient

from rebeca.authoring_api import AuthoringFailure, AuthoringWorkspace
from rebeca.compute import ComputeService, OperationStore
from rebeca.compute_worker import ComputeWorker, worker_lock
from rebeca.panel import create_app
from rebeca.releases import PROFILE, runtime_fingerprint
from test_application_flows import FILES, FixtureExecutor, ROOT


class FakeModal(FixtureExecutor):
    def __init__(self, root):
        super().__init__(root)
        self.builds = 0
        self.during_build = None
        self.action_error = None
        self.block = False
        self.allocated = threading.Event()
        self.terminated = threading.Event()

    def build(self, state_dir, revision, *, control):
        self.builds += 1
        control.phase("building_resolver_image")
        if self.during_build:
            self.during_build()
        control.phase("image_built", image_id="im-fixture")
        return {
            "protocol": 1,
            "provider": "modal",
            "source_revision": revision,
            "app": "fixture-app",
            "runtime": runtime_fingerprint(),
            "profile": dict(PROFILE),
            "python": "3.12",
            "image_id": "im-fixture",
            "requirements_lock": "",
            "configuration_version": "1",
        }

    def execute(self, release, request, started):
        if self.block:
            self.calls.append(copy.deepcopy(request))
            started("sb-fixture")
            self.allocated.set()
            if not self.terminated.wait(5):
                raise TimeoutError("Test did not terminate fixture sandbox")
            return {
                "result": {"state": {"must_not_commit": True}, "updates": {}, "logs": "late"},
                "elapsed_seconds": 0.1,
            }
        if self.action_error:
            self.calls.append(copy.deepcopy(request))
            started("sb-fixture")
            return {
                "result": {"error": self.action_error, "logs": "logged before failing"},
                "elapsed_seconds": 0.01,
            }
        return super().execute(release, request, started)

    def reconcile(self, release, execution_id, provider_id, *, terminate=False):
        if terminate:
            self.terminated.set()
        return {"terminal": True, "provider_id": provider_id or "sb-fixture"}

    def cancel_build(self, operation_id, provider_id=None):
        self.terminated.set()
        return True


class ComputeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.authoring = AuthoringWorkspace(self.root)
        self.authoring.call("create", "lab", name="Lab", files=FILES)
        self.revision = self.authoring.call("publish", "lab", expected_version=1)["revision"]
        self.service = ComputeService(self.root)
        self.executor = FakeModal(self.root)
        self.factory = lambda app: self.executor
        self.worker = ComputeWorker(self.root, executor_factory=self.factory)
        self.addCleanup(self.worker.stop)
        self.addCleanup(self.executor.terminated.set)
        with OperationStore(self.root) as store:
            store.configure("fixture-app", 4, 30)

    def request(self, request_id="request-one", **values):
        return {
            "request_id": request_id,
            "expected_runtime": runtime_fingerprint(),
            "expected_policy_version": 1,
            "acknowledge_compute": True,
            **values,
        }

    def build(self, request_id="build-one"):
        return self.service.submit("lab", "build", self.request(request_id, revision=self.revision))

    def work(self):
        with OperationStore(self.root) as store:
            operation = store.claim()
        self.worker.work(operation)
        return self.service.read("lab", operation["id"])

    def built(self):
        self.build()
        operation = self.work()
        self.assertEqual(operation["status"], "succeeded", operation)
        return operation["release_id"]

    def submit_test(self, release, events=None, request_id="test-one"):
        events = events if events is not None else json.loads(FILES["ci-events.json"])
        return self.service.submit(
            "lab", "test", self.request(request_id, release_id=release, events=events)
        )

    def wait_for(self, operation, statuses):
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            value = self.service.read("lab", operation["id"])
            if value["status"] in statuses:
                return value
            time.sleep(0.02)
        self.fail("Operation did not reach " + str(statuses))

    def test_admission_is_explicit_pinned_deduplicated_and_atomic(self):
        before = self.service.review("lab", self.revision)
        self.assertFalse((self.root / "executions.sqlite3").exists())
        self.assertEqual(self.executor.builds, 0)
        self.assertEqual(before["policy"]["builds_remaining"], 4)
        for values in (
            {"acknowledge_compute": False},
            {"expected_runtime": "0" * 64},
            {"expected_policy_version": 2},
        ):
            with self.assertRaises(AuthoringFailure):
                self.service.submit("lab", "build", self.request(revision=self.revision, **values))
        operation = self.build()
        repeated = self.build()
        self.assertEqual(repeated["id"], operation["id"])
        with OperationStore(self.root) as store:
            self.assertEqual(store.policy()["builds_reserved"], 1)
        with self.assertRaises(AuthoringFailure):
            self.service.submit("lab", "build", self.request("build-one", revision="0" * 64))
        with self.assertRaises(AuthoringFailure):
            self.build("second-active")
        self.assertEqual(self.executor.builds, 0)
        done = self.work()
        self.assertEqual(done["status"], "succeeded")
        self.assertEqual(self.build()["id"], done["id"])
        self.assertEqual(self.executor.builds, 1)
        self.assertEqual(len(self.service.review("lab", self.revision)["releases"]), 1)

    def test_concurrent_projects_cannot_over_reserve_the_last_build(self):
        self.authoring.call("create", "other", name="Other", files=FILES)
        self.authoring.call("publish", "other", expected_version=1)
        with OperationStore(self.root) as store:
            store.configure("fixture-app", 1, 0)
        barrier = threading.Barrier(2)

        def submit(project):
            barrier.wait(timeout=3)
            request = self.request(project, revision=self.revision)
            request["expected_policy_version"] = 2
            try:
                return self.service.submit(project, "build", request)["status"]
            except AuthoringFailure as exc:
                return exc.code

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(submit, ["lab", "other"]))
        self.assertEqual(sorted(results), ["allowance_exceeded", "queued"])
        with OperationStore(self.root) as store:
            self.assertEqual(store.policy()["builds_reserved"], 1)
        self.assertEqual(self.executor.builds, 0)

    def test_allowances_survive_restart_and_queued_cancellation(self):
        with OperationStore(self.root) as store:
            store.configure("fixture-app", 1, 0)
        request = self.request(revision=self.revision)
        request["expected_policy_version"] = 2
        operation = self.service.submit("lab", "build", request)
        self.assertEqual(self.service.cancel("lab", operation["id"])["status"], "cancelled")
        self.assertEqual(self.service.cancel("lab", operation["id"])["status"], "cancelled")
        with OperationStore(self.root) as store:
            self.assertEqual(store.policy()["builds_remaining"], 0)
            with self.assertRaises(ValueError):
                store.configure("fixture-app", 0, 0)
        request["request_id"] = "fresh"
        with self.assertRaises(AuthoringFailure) as error:
            ComputeService(self.root).submit("lab", "build", request)
        self.assertEqual(error.exception.code, "allowance_exceeded")
        with OperationStore(self.root) as store:
            self.assertIsNone(store.claim())
        self.assertEqual(self.executor.builds, 0)

    def test_worker_restart_never_replays_an_abandoned_build(self):
        class LostWorker(BaseException):
            pass

        self.executor.during_build = lambda: (_ for _ in ()).throw(LostWorker())
        original = self.build()
        with self.assertRaises(LostWorker):
            self.work()
        self.assertEqual(self.executor.builds, 1)
        self.worker.start()
        interrupted = self.wait_for(original, {"interrupted"})
        self.assertEqual(interrupted["phase"], "building_resolver_image")
        self.assertEqual(self.build()["status"], "interrupted")
        self.assertEqual(self.executor.builds, 1)
        with self.assertRaises(AuthoringFailure):
            self.build("not-a-retry")
        with self.assertRaises(AuthoringFailure):
            self.service.resolve(
                "lab", original["id"], {"note": "No review", "acknowledge_provider_review": False}
            )
        resolved = self.service.resolve(
            "lab",
            original["id"],
            {
                "note": "Provider fixture terminal; no action ran",
                "acknowledge_provider_review": True,
            },
        )
        self.assertEqual(resolved["status"], "resolved")
        self.assertEqual(self.build()["status"], "resolved")
        self.assertEqual(self.executor.builds, 1)

    def test_only_one_worker_can_claim_and_queued_work_survives_restart(self):
        operation = self.build()
        with worker_lock(self.root):
            self.worker.start()
            self.worker.thread.join(timeout=1)
            self.assertEqual(self.service.read("lab", operation["id"])["status"], "queued")
            self.assertEqual(self.executor.builds, 0)
        next_worker = ComputeWorker(self.root, executor_factory=self.factory)
        self.addCleanup(next_worker.stop)
        next_worker.start()
        self.assertEqual(self.wait_for(operation, {"succeeded"})["status"], "succeeded")
        self.assertEqual(self.executor.builds, 1)

    def test_cancel_during_image_build_prevents_release_and_late_success(self):
        operation = self.build()
        self.executor.during_build = lambda: self.service.cancel("lab", operation["id"])
        done = self.work()
        self.assertEqual(done["status"], "cancelled")
        self.assertIsNone(done["release_id"])
        self.assertEqual(self.service.review("lab", self.revision)["releases"], [])

    def test_ordered_page_flows_and_assertions_have_durable_fixture_results(self):
        release = self.built()
        operation = self.submit_test(release)
        done = self.work()
        self.assertEqual(done["status"], "succeeded", done)
        self.assertEqual(
            [e["page"] for e in done["result"]["events"]],
            ["fill", "results", "home", "hitpick", "results"],
        )
        self.assertEqual(len(self.executor.calls), 2)  # Navigation allocates no sandbox.
        self.assertEqual(self.submit_test(release)["id"], operation["id"])
        self.assertEqual(len(self.executor.calls), 2)
        reopened = ComputeService(self.root).read("lab", operation["id"])
        self.assertEqual(reopened["result"], done["result"])
        self.assertFalse((self.root / "connections.sqlite3").exists())
        self.assertFalse((self.root / "scientific.sqlite3").exists())

    def test_failed_assertion_and_action_logs_are_inspectable_without_replay(self):
        release = self.built()
        events = [{"event_id": "wrong-page", "button_id": "fill-open", "expect_page": "home"}]
        self.submit_test(release, events)
        failed = self.work()
        self.assertEqual(failed["status"], "failed")
        self.assertIn("Expected page home; got fill", failed["error"])
        events = json.loads(FILES["ci-events.json"])[:2]
        self.executor.action_error = "ValueError: intentional fixture failure"
        operation = self.submit_test(release, events, "action-failure")
        failed = self.work()
        self.assertEqual(failed["status"], "failed", failed)
        self.assertEqual(failed["result"]["events"][1]["logs"], "logged before failing")
        self.assertIn("intentional fixture failure", failed["error"])
        self.assertEqual(self.submit_test(release, events, "action-failure")["id"], operation["id"])
        self.assertEqual(len(self.executor.calls), 1)

    def test_ambiguous_action_cleanup_retains_receipt_logs_and_blocks_new_work(self):
        release = self.built()
        self.executor.action_error = "ValueError: failed fixture"
        events = json.loads(FILES["ci-events.json"])[:2]
        operation = self.submit_test(release, events)
        with patch.object(
            self.executor,
            "reconcile",
            return_value={"terminal": False, "provider_id": "sb-unknown"},
        ):
            unresolved = self.work()
        self.assertEqual(unresolved["status"], "interrupted")
        from rebeca.execution import ExecutionService

        service = ExecutionService(self.root, self.executor)
        try:
            receipt = service.inspect(unresolved["details"]["execution_id"])
            self.assertEqual(receipt["result"]["logs"], "logged before failing")
            self.assertEqual(receipt["status"], "cancel_requested")
        finally:
            service.close()
        self.assertEqual(self.submit_test(release, events)["id"], operation["id"])
        with self.assertRaises(AuthoringFailure):
            self.submit_test(release, events, "must-not-retry")
        self.assertEqual(len(self.executor.calls), 1)

    def test_cancellation_fences_late_action_state_and_stops_followup_events(self):
        release = self.built()
        self.executor.block = True
        operation = self.submit_test(release)
        self.worker.start()
        self.assertTrue(self.executor.allocated.wait(3))
        self.service.cancel("lab", operation["id"])
        done = self.wait_for(operation, {"cancelled", "interrupted"})
        self.assertEqual(done["status"], "cancelled", done)
        self.assertTrue(self.executor.terminated.is_set())
        self.assertEqual(len(self.executor.calls), 1)
        with sqlite3.connect(self.root / "executions.sqlite3") as db:
            state = json.loads(
                db.execute(
                    "SELECT state FROM execution_bindings WHERE id=?", (operation["id"],)
                ).fetchone()[0]
            )
        self.assertNotIn("must_not_commit", state)

    def test_invalid_fixtures_and_cross_project_source_cannot_allocate(self):
        release = self.built()
        before = self.service.review("lab", self.revision)["policy"]["events_reserved"]
        for events in (
            [],
            [{"event_id": "x", "button_id": "missing"}],
            [{"event_id": "x", "button_id": "fill-open", "secret": "invalid"}],
        ):
            with self.assertRaises(ValueError):
                self.submit_test(release, events)
        self.authoring.call("create", "other", name="Other", files=FILES)
        with self.assertRaises(AuthoringFailure):
            self.service.submit(
                "other",
                "test",
                self.request(release_id=release, events=json.loads(FILES["ci-events.json"])),
            )
        after = self.service.review("lab", self.revision)["policy"]["events_reserved"]
        self.assertEqual(before, after)
        self.assertEqual(self.executor.calls, [])

    def test_review_and_build_do_not_import_application_python(self):
        marker = self.root / "must-not-import"
        unsafe = {
            **FILES,
            "actions.py": f"from pathlib import Path\nPath({str(marker)!r}).touch()\ndef summarize(ctx): return {{}}\n",
        }
        self.authoring.call("update", "lab", expected_version=1, files=unsafe)
        self.revision = self.authoring.call("publish", "lab", expected_version=2)["revision"]
        self.service.review("lab", self.revision)
        self.built()
        self.assertFalse(marker.exists())

    def test_runtime_change_after_admission_fails_before_provider_call(self):
        operation = self.build()
        with patch("rebeca.compute_worker.runtime_fingerprint", return_value="0" * 64):
            failed = self.work()
        self.assertEqual(failed["status"], "failed")
        self.assertIn("Runtime changed", failed["error"])
        self.assertEqual(self.executor.builds, 0)
        self.assertEqual(self.service.read("lab", operation["id"])["status"], "failed")

    def test_scientific_records_are_synthetic_and_never_use_a_broker(self):
        path = ROOT / "examples/scientific-hours"
        files = {p.name: p.read_text() for p in path.iterdir() if p.is_file()}
        self.authoring.call("update", "lab", expected_version=1, files=files)
        self.revision = self.authoring.call("publish", "lab", expected_version=2)["revision"]
        release = self.built()
        spec = self.service.review("lab", self.revision)
        button = spec["fixtures"][0]["button_id"]
        events = [
            {
                "event_id": "scientific",
                "button_id": button,
                "inputs": {"measurement": "fixture-record", "start": "2026-10-25T10:00:00Z"},
                "records": {"record": {"fields": {"Time of measurement": "2026-10-25T12:00:00Z"}}},
                "expect_state": {"cultivation_hours": 2.0},
            }
        ]
        self.submit_test(release, events)
        done = self.work()
        self.assertEqual(done["status"], "succeeded", done)
        self.assertEqual(
            self.executor.calls[0]["context"]["records"]["record"]["fields"]["Time of measurement"],
            "2026-10-25T12:00:00Z",
        )
        self.assertFalse((self.root / "connections.sqlite3").exists())


class ComputeBrowserTests(unittest.TestCase):
    def test_browser_authorization_queue_and_static_transport_boundaries(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            app = create_app(root, origin="http://127.0.0.1:8769")
            with TestClient(app, base_url="http://127.0.0.1:8769") as client:
                client.get("/")
                csrf = client.get("/session").json()["csrf"]
                headers = {"Origin": "http://127.0.0.1:8769", "X-Rebeca-CSRF": csrf}
                self.assertEqual(client.get("/assets/compute.js").status_code, 200)
                authoring = AuthoringWorkspace(root)
                authoring.call("create", "lab", name="Lab", files=FILES)
                revision = authoring.call("publish", "lab", expected_version=1)["revision"]
                review = client.get("/compute/projects/lab", params={"revision": revision}).json()
                self.assertFalse(review["policy"]["enabled"])
                request = {
                    "request_id": "ui-request",
                    "expected_runtime": review["runtime"],
                    "expected_policy_version": 1,
                    "acknowledge_compute": True,
                    "revision": revision,
                }
                route = "/compute/projects/lab/builds"
                self.assertEqual(client.post(route, json=request).status_code, 403)
                self.assertEqual(client.post(route, json=request, headers=headers).status_code, 409)
                with OperationStore(root) as store:
                    store.configure("fixture-app", 1, 5)
                self.assertEqual(
                    client.post(
                        route, json={**request, "repository": "/arbitrary"}, headers=headers
                    ).status_code,
                    422,
                )
                result = client.post(route, json=request, headers=headers)
                self.assertEqual(result.status_code, 202, result.text)
                operation = result.json()
                self.assertEqual(operation["status"], "queued")
                self.assertEqual(
                    client.post(route, json=request, headers=headers).json()["id"], operation["id"]
                )
                authoring.call("create", "other", name="Other", files=FILES)
                self.assertEqual(
                    client.get("/compute/projects/other/operations/" + operation["id"]).status_code,
                    404,
                )
                self.assertEqual(
                    client.post(
                        "/compute/projects/lab/operations/" + operation["id"] + "/cancel",
                        json={},
                        headers=headers,
                    ).json()["status"],
                    "cancelled",
                )
                self.assertFalse((root / "executions.sqlite3").exists())
                self.assertFalse(client.get("/api/v1/capabilities").json()["execution"])
