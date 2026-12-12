"""Deployment policy, atomic launcher pins and browser boundaries; synthetic adapters only."""

import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from dataclasses import replace
from pathlib import Path

from fastapi.testclient import TestClient

from rebeca.authoring_api import AuthoringFailure, AuthoringWorkspace
from rebeca.compute import ComputeService, OperationStore
from rebeca.compute_worker import ComputeWorker
from rebeca.deployment_dispatch import DeploymentPipeline, OPEN, SELECTOR, CHECK_LIMIT
from rebeca.deployments import DeploymentService, DeploymentStore
from rebeca.dispatch import DispatchQueue
from rebeca.execution import ExecutionService
from rebeca.panel import create_app
from rebeca.releases import runtime_fingerprint
from rebeca.webhooks import CanvasEvent, WebhookError
from test_compute import FakeModal
from test_application_flows import FILES

INSTALLATION = {
    "tenant_id": "ten_fixture",
    "installation_id": "app_fixture",
    "app_definition_id": "appdef_fixture",
    "base_url": "http://127.0.0.1:9001",
    "feature_ids": ["rebeca_workflows"],
}


class CanvasFixture:
    base_url = INSTALLATION["base_url"]

    def __init__(self):
        self.canvases, self.patches = {}, []

    def get(self, canvas_id):
        return self.canvases[canvas_id]

    def patch(self, canvas_id, canvas):
        self.canvases[canvas_id] = canvas
        self.patches.append((canvas_id, canvas))


class DeploymentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.authoring = AuthoringWorkspace(self.root)
        self.authoring.call("create", "lab", name="Lab", files=FILES)
        self.compute = ComputeService(self.root)
        self.fake = FakeModal(self.root)
        self.worker = ComputeWorker(self.root, executor_factory=lambda app: self.fake)
        self.counter = 0
        with OperationStore(self.root) as store:
            store.configure("fixture-app", 4, 100)
        self.release = self.build_test()
        with DeploymentStore(self.root) as store:
            store.configure(
                "dev",
                "Development",
                INSTALLATION,
                "rebeca_workflows",
                "fixture-app",
                ["usr_a", "usr_b"],
                20,
                allow_loopback=True,
            )
        self.service = DeploymentService(self.root)
        self.queue = DispatchQueue(self.root)
        self.execution = ExecutionService(self.root, self.fake)
        self.client = CanvasFixture()
        self.pipeline = DeploymentPipeline(self.queue, self.execution, self.client, "dev")
        self.addCleanup(self.queue.close)
        self.addCleanup(self.execution.close)
        self.fake.calls.clear()

    def unique(self):
        self.counter += 1
        return "request-" + str(self.counter)

    def work_compute(self):
        with OperationStore(self.root) as store:
            operation = store.claim()
        self.worker.work(operation)
        return self.compute.read("lab", operation["id"])

    def build_test(self):
        draft = self.authoring.call("read", "lab")
        revision = self.authoring.call("publish", "lab", expected_version=draft["version"])[
            "revision"
        ]
        common = {
            "expected_runtime": runtime_fingerprint(),
            "expected_policy_version": 1,
            "acknowledge_compute": True,
        }
        self.compute.submit(
            "lab", "build", {**common, "request_id": self.unique(), "revision": revision}
        )
        built = self.work_compute()
        self.assertEqual(built["status"], "succeeded", built)
        release = built["release_id"]
        self.compute.submit(
            "lab",
            "test",
            {
                **common,
                "request_id": self.unique(),
                "release_id": release,
                "events": json.loads(FILES["ci-events.json"]),
            },
        )
        tested = self.work_compute()
        self.assertEqual(tested["status"], "succeeded", tested)
        return release

    def request(self, kind="activate", release=None, **extra):
        review = self.service.review("lab", "dev")
        result = {
            "request_id": self.unique(),
            "expected_target_version": review["target"]["version"],
            "expected_deployment_version": review["deployment"]["version"],
            "note": "Reviewed synthetic deployment",
        }
        if kind != "disable":
            release = release or self.release
            test = self.service.passed_test("lab", release)
            result.update(release_id=release, test_id=test["id"], users=["usr_a"])
        return {**result, **extra}

    def activate(self, release=None, **extra):
        return self.service.change("lab", "dev", "activate", self.request(release=release, **extra))

    def event(self, event_id, canvas="cnvs_one", *, button=None, user="usr_a"):
        return CanvasEvent(
            event_id,
            "interaction" if button else "created",
            "ten_fixture",
            "app_fixture",
            "rebeca_workflows",
            canvas,
            "entry_fixture",
            button,
            user,
        )

    def drain(self):
        for _ in range(15):
            worked = self.pipeline.work_one()
            delivered = self.pipeline.deliver_one()
            if not worked and not delivered:
                break

    def select(self, canvas="cnvs_one", event_id="select-one"):
        event = self.event(event_id, canvas, button=OPEN)
        _, choices = self.pipeline.catalog(event)
        label = next(label for label, project in choices.items() if project == "lab")
        self.pipeline.accept(event, {SELECTOR: label})
        self.drain()
        return event

    def test_activation_is_versioned_idempotent_and_bounded_by_operator_access(self):
        review = self.service.review("lab", "dev")
        self.assertEqual(review["deployment"]["version"], 0)
        self.assertEqual(review["releases"][0]["release_id"], self.release)
        self.assertNotIn("scientific_policy", review["target"])
        denied = self.request(users="*")
        with self.assertRaises(ValueError):
            self.service.change("lab", "dev", "activate", denied)
        data = self.request()
        activated = self.service.change("lab", "dev", "activate", data)
        self.assertTrue(activated["deployment"]["enabled"])
        self.assertEqual(self.service.change("lab", "dev", "activate", data), activated)
        with self.assertRaises(AuthoringFailure):
            self.service.change("lab", "dev", "activate", {**data, "users": ["usr_b"]})
        with self.assertRaises(AuthoringFailure):
            self.service.change("lab", "dev", "activate", {**data, "request_id": self.unique()})
        self.assertEqual(len(self.service.review("lab", "dev")["history"]), 1)
        self.assertEqual(self.fake.calls, [])

    def test_target_edits_invalidate_review_and_do_not_retarget_an_installation(self):
        data = self.request()
        with DeploymentStore(self.root) as store:
            store.configure(
                "dev",
                "Updated name",
                INSTALLATION,
                "rebeca_workflows",
                "fixture-app",
                ["usr_a"],
                20,
                allow_loopback=True,
            )
            with self.assertRaises(ValueError):
                store.configure(
                    "dev",
                    "Invalid",
                    {**INSTALLATION, "tenant_id": "ten_other"},
                    "rebeca_workflows",
                    "fixture-app",
                    ["usr_a"],
                    20,
                    allow_loopback=True,
                )
        with self.assertRaises(AuthoringFailure):
            self.service.change("lab", "dev", "activate", data)
        self.assertEqual(self.service.review("lab", "dev")["deployment"]["version"], 0)

    def test_cross_project_or_untested_release_cannot_activate(self):
        self.authoring.call("create", "other", name="Other", files=FILES)
        data = self.request()
        with self.assertRaises(AuthoringFailure):
            self.service.change("other", "dev", "activate", data)
        with self.assertRaises(ValueError):
            self.service.change(
                "lab", "dev", "activate", {**data, "test_id": "rebeca-op-" + "0" * 32}
            )
        self.assertEqual(self.service.review("other", "dev")["releases"], [])

    def test_shared_catalog_and_selection_execute_no_python(self):
        empty = self.event("created-empty")
        self.pipeline.accept(empty, {})
        self.drain()
        self.assertIn("No projects", self.client.patches[-1][1]["blocks"][0]["value"])
        self.activate()
        self.pipeline.accept(self.event("created-available"), {})
        self.drain()
        self.assertIn("Lab · lab", self.client.patches[-1][1]["blocks"][1]["options"])
        selected = self.select()
        binding = self.pipeline.binding(selected)
        self.assertEqual(binding["project_id"], "lab")
        self.assertEqual(binding["release_id"], self.release)
        self.assertEqual(self.fake.calls, [])
        self.assertEqual(self.service.review("lab", "dev")["target"]["events_reserved"], 0)
        self.assertEqual(self.service.review("lab", "dev")["pins"][0]["canvas_id"], "cnvs_one")

    def test_workers_for_two_features_do_not_claim_each_others_jobs_or_deliveries(self):
        self.activate()
        with DeploymentStore(self.root) as store:
            store.configure(
                "second",
                "Second feature",
                {**INSTALLATION, "feature_ids": ["second_feature"]},
                "second_feature",
                "fixture-app",
                ["usr_a"],
                20,
                allow_loopback=True,
            )
        second = DeploymentPipeline(self.queue, self.execution, self.client, "second")
        self.assertEqual(second.partition, self.pipeline.partition)
        self.pipeline.accept(self.event("first-feature", "cnvs_first"), {})
        second.accept(
            replace(self.event("second-feature", "cnvs_second"), feature_id="second_feature"), {}
        )
        self.assertTrue(second.work_one())
        self.assertTrue(second.deliver_one())
        self.assertEqual([canvas for canvas, _ in self.client.patches], ["cnvs_second"])
        self.assertFalse(second.work_one())
        self.drain()
        self.assertEqual(
            [canvas for canvas, _ in self.client.patches], ["cnvs_second", "cnvs_first"]
        )

    def test_upgrade_and_rollback_only_change_new_selections_and_keep_state(self):
        initial = self.activate()
        selected = self.select()
        self.pipeline.accept(self.event("open-fill", button="fill-open"), {})
        self.drain()
        self.pipeline.accept(
            self.event("run-fill", button="fill-run"),
            {"fill-plate": "fixture", "fill-mode": "Full plate"},
        )
        self.drain()
        original = self.pipeline.binding(selected)
        draft = self.authoring.call("read", "lab")
        files = {
            **draft["files"],
            "rebeca.yaml": draft["files"]["rebeca.yaml"].replace(
                "name: Lab tools", "name: Lab tools updated", 1
            ),
        }
        self.authoring.call("update", "lab", expected_version=draft["version"], files=files)
        newer = self.build_test()
        self.assertNotEqual(newer, self.release)
        self.activate(newer)
        second = self.select("cnvs_two", "select-two")
        self.assertEqual(self.pipeline.binding(second)["release_id"], newer)
        self.assertEqual(self.pipeline.binding(selected)["release_id"], self.release)
        data = self.request("rollback", release=self.release, rollback_to=initial["change_id"])
        self.service.change("lab", "dev", "rollback", data)
        third = self.select("cnvs_three", "select-three")
        self.assertEqual(self.pipeline.binding(third)["release_id"], self.release)
        self.assertEqual(self.pipeline.binding(second)["release_id"], newer)
        self.assertEqual(self.pipeline.binding(selected), original)
        spec = self.pipeline.pipeline(selected).source(self.release)
        self.assertEqual(
            self.execution.binding(self.pipeline.scope(selected), spec)["state"]["reviews"], 1
        )
        self.assertEqual(len(self.service.review("lab", "dev")["pins"]), 3)

    def test_rollback_does_not_restore_a_previous_access_grant(self):
        first = self.activate(users=["usr_a", "usr_b"])
        self.activate(users=["usr_a"])
        data = self.request("rollback", rollback_to=first["change_id"], users=["usr_a"])
        changed = self.service.change("lab", "dev", "rollback", data)
        self.assertEqual(changed["deployment"]["users"], ["usr_a"])
        with self.assertRaises(ValueError):
            self.service.change(
                "lab",
                "dev",
                "rollback",
                self.request("rollback", rollback_to="deployment-" + "0" * 32),
            )

    def test_access_revocation_and_disable_block_queued_execution_and_delivery(self):
        self.activate()
        self.select()
        self.pipeline.accept(self.event("queued-open", button="fill-open"), {})
        self.pipeline.deliver_one()
        self.service.change("lab", "dev", "disable", self.request("disable"))
        self.pipeline.work_one()
        self.assertEqual(self.fake.calls, [])
        with self.assertRaises(WebhookError):
            self.pipeline.accept(self.event("denied", button="fill-open"), {})
        self.assertEqual(self.pipeline.binding(self.event("binding"))["release_id"], self.release)
        self.assertFalse(self.service.review("lab", "dev")["deployment"]["enabled"])

    def test_event_replay_preserves_pin_and_reserves_once_across_restart(self):
        self.activate()
        selected = self.select()
        event = self.event("one-event", button="fill-open")
        job = self.pipeline.accept(event, {})
        self.assertEqual(self.pipeline.accept(event, {}), job)
        self.drain()
        other_queue = DispatchQueue(self.root)
        other_execution = ExecutionService(self.root, self.fake)
        try:
            other = DeploymentPipeline(other_queue, other_execution, self.client, "dev")
            self.assertEqual(other.accept(event, {}), job)
            self.assertEqual(other.binding(selected)["release_id"], self.release)
        finally:
            other_queue.close()
            other_execution.close()
        self.assertEqual(self.service.review("lab", "dev")["target"]["events_reserved"], 1)
        with self.assertRaises(WebhookError):
            self.pipeline.accept(replace(event, canvas_id="cnvs_other"), {})

    def test_invocation_allowance_and_invalid_inputs_cannot_partially_admit(self):
        self.activate()
        self.select()
        with DeploymentStore(self.root) as store:
            store.configure(
                "dev",
                "Development",
                INSTALLATION,
                "rebeca_workflows",
                "fixture-app",
                ["usr_a", "usr_b"],
                0,
                allow_loopback=True,
            )
        event = self.event("exhausted", button="fill-open")
        job = self.pipeline.accept(event, {})
        self.assertEqual(self.pipeline.accept(event, {}), job)
        self.assertTrue(
            self.queue.event_payload(self.pipeline.partition, "exhausted")["quota_notice"]
        )
        self.drain()
        canvas = self.client.canvases["cnvs_one"]
        self.assertTrue(canvas["enabled"])
        self.assertIn("Limit reached", canvas["blocks"][1]["value"])
        self.assertEqual(canvas["blocks"][-1]["id"], CHECK_LIMIT)
        self.assertEqual(self.fake.calls, [])
        with self.assertRaises(ValueError):
            self.pipeline.accept(self.event("invalid", button="fill-open"), {"not-declared": "bad"})
        self.assertIsNone(self.queue.event_payload(self.pipeline.partition, "invalid"))
        self.assertEqual(self.service.review("lab", "dev")["target"]["events_reserved"], 0)
        self.pipeline.accept(self.event("check-empty", button=CHECK_LIMIT), {})
        self.drain()
        self.assertEqual(self.client.canvases["cnvs_one"]["blocks"][-1]["id"], CHECK_LIMIT)
        with DeploymentStore(self.root) as store:
            store.configure(
                "dev",
                "Development",
                INSTALLATION,
                "rebeca_workflows",
                "fixture-app",
                ["usr_a", "usr_b"],
                2,
                allow_loopback=True,
            )
        self.pipeline.accept(self.event("check-refilled", button=CHECK_LIMIT), {})
        self.drain()
        self.assertIn("fill-open", str(self.client.canvases["cnvs_one"]))
        self.assertEqual(self.service.review("lab", "dev")["target"]["events_reserved"], 0)
        self.pipeline.accept(self.event("resume", button="fill-open"), {})
        self.drain()
        self.assertEqual(self.service.review("lab", "dev")["target"]["events_reserved"], 1)
        with DeploymentStore(self.root) as store:
            store.configure(
                "dev",
                "Development",
                INSTALLATION,
                "rebeca_workflows",
                "fixture-app",
                ["usr_a", "usr_b"],
                1,
                allow_loopback=True,
            )
        inputs = {"fill-plate": "edited-before-limit", "fill-mode": "Full plate"}
        self.pipeline.accept(self.event("save-edits", button="fill-run"), inputs)
        self.drain()
        spec = self.pipeline.pipeline(event).source(self.release)
        ui = self.execution.binding(self.pipeline.scope(event), spec)
        self.assertEqual(ui["page"], "fill")
        self.assertEqual(ui["inputs"], inputs)
        self.assertEqual(self.fake.calls, [])
        with DeploymentStore(self.root) as store:
            store.configure(
                "dev",
                "Development",
                INSTALLATION,
                "rebeca_workflows",
                "fixture-app",
                ["usr_a", "usr_b"],
                2,
                allow_loopback=True,
            )
        self.pipeline.accept(self.event("restore-edits", button=CHECK_LIMIT), {})
        self.drain()
        self.assertIn("edited-before-limit", str(self.client.canvases["cnvs_one"]))
        self.assertEqual(self.service.review("lab", "dev")["target"]["events_reserved"], 1)

    def test_selection_failure_rolls_back_pin_and_queue_together(self):
        self.activate()
        event = self.event("atomic", button=OPEN)
        original = self.queue.enqueue

        def lose_selection(*args, **kwargs):
            prepare = kwargs["prepare"]

            def fail(db, payload):
                prepare(db, payload)
                raise RuntimeError("simulated failure before queue insertion")

            return original(*args, **{**kwargs, "prepare": fail})

        self.queue.enqueue = lose_selection
        try:
            with self.assertRaises(RuntimeError):
                self.pipeline.accept(event, {SELECTOR: "Lab · lab"})
        finally:
            self.queue.enqueue = original
        self.assertIsNone(self.pipeline.binding(event))
        self.assertIsNone(self.queue.event_payload(self.pipeline.partition, "atomic"))
        self.assertEqual(self.fake.calls, [])

    def test_concurrent_admission_cannot_exceed_target_allowance(self):
        self.activate()
        self.select()
        with DeploymentStore(self.root) as store:
            store.configure(
                "dev",
                "Development",
                INSTALLATION,
                "rebeca_workflows",
                "fixture-app",
                ["usr_a"],
                1,
                allow_loopback=True,
            )
        barrier = Barrier(2)

        def admit(event_id):
            queue = DispatchQueue(self.root)
            execution = ExecutionService(self.root, self.fake)
            try:
                pipeline = DeploymentPipeline(queue, execution, self.client, "dev")
                barrier.wait(timeout=10)
                try:
                    pipeline.accept(self.event(event_id, button="fill-open"), {})
                    return not pipeline.queue.event_payload(pipeline.partition, event_id).get(
                        "quota_notice", False
                    )
                except WebhookError:
                    return False
            finally:
                execution.close()
                queue.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(admit, ["race-one", "race-two"]))
        self.assertEqual(sorted(outcomes), [False, True])
        self.assertEqual(self.service.review("lab", "dev")["target"]["events_reserved"], 1)

    def test_disable_does_not_require_a_readable_release_artifact(self):
        self.activate()
        (self.root / "releases" / (self.release + ".json")).unlink()
        changed = self.service.change("lab", "dev", "disable", self.request("disable"))
        self.assertFalse(changed["deployment"]["enabled"])

    def test_foreign_installation_feature_and_revoked_user_fail_closed(self):
        self.activate()
        event = self.event("foreign", button=OPEN)
        for changed in (
            replace(event, tenant_id="ten_other"),
            replace(event, installation_id="app_other"),
            replace(event, feature_id="other"),
            replace(event, user_id="usr_outside"),
        ):
            with self.assertRaises(WebhookError):
                self.pipeline.accept(changed, {SELECTOR: "Lab · lab"})
        with self.assertRaises(WebhookError):
            self.pipeline.accept(replace(event, user_id="usr_b"), {SELECTOR: "Lab · lab"})
        self.assertEqual(self.service.review("lab", "dev")["pins"], [])

    def test_browser_review_and_mutations_require_session_origin_and_csrf(self):
        app = create_app(self.root, origin="http://127.0.0.1:8769")
        with TestClient(app, base_url="http://127.0.0.1:8769") as client:
            self.assertEqual(client.get("/deployments/projects/lab").status_code, 401)
            client.get("/")
            csrf = client.get("/session").json()["csrf"]
            headers = {"Origin": "http://127.0.0.1:8769", "X-Rebeca-CSRF": csrf}
            self.assertEqual(client.get("/assets/deployments.js").status_code, 200)
            review = client.get("/deployments/projects/lab?target=dev")
            self.assertEqual(review.status_code, 200, review.text)
            self.assertNotIn("scientific_policy", review.text)
            request = self.request()
            route = "/deployments/projects/lab/targets/dev/activate"
            self.assertEqual(client.post(route, json=request).status_code, 403)
            self.assertEqual(
                client.post(
                    route, json={**request, "credentials": "not-allowed"}, headers=headers
                ).status_code,
                422,
            )
            result = client.post(route, json=request, headers=headers)
            self.assertEqual(result.status_code, 200, result.text)
            self.assertEqual(
                client.post(route, json=request, headers=headers).json(), result.json()
            )
            self.assertEqual(self.fake.calls, [])
            self.assertFalse(client.get("/api/v1/capabilities").json()["execution"])
