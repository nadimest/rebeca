"""Signed ingress -> detached execution -> ordered outbox against a fake Canvas API."""

import unittest
from dataclasses import replace
from pathlib import Path

from rebeca.authoring import PublicationService
from rebeca.benchling_dispatch import ReleasePipeline
from rebeca.dispatch import DispatchQueue
from rebeca.execution import ExecutionService
from rebeca.model import DefinitionError
from rebeca.releases import ReleaseStore, runtime_fingerprint
from test_execution import FakeExecutor
import test_pipeline

ROOT = Path(__file__).resolve().parents[1]


class DispatchTests(unittest.TestCase):
    start_server = test_pipeline.PipelineTests.start_server
    webhook = test_pipeline.PipelineTests.webhook

    def setUp(self):
        test_pipeline.PipelineTests.setUp(self)
        self.state = Path(self.temp.name) / "dispatch"
        pub = PublicationService(self.state)
        revision = pub.publish_project(ROOT / "examples/hello-canvas", "hello", "Hello")["revision"]
        pub.close()
        self.release = ReleaseStore(self.state).save(
            {
                "protocol": 1,
                "provider": "fake",
                "source_revision": revision,
                "runtime": runtime_fingerprint(),
            }
        )
        self.fake_executor = FakeExecutor()
        self.open_pipeline()
        self.addCleanup(lambda: self.queue.close())
        self.addCleanup(lambda: self.execution.close())

    def open_pipeline(self):
        self.queue = DispatchQueue(self.state, clock=lambda: self.clock)
        self.execution = ExecutionService(self.state, self.fake_executor)
        self.pipeline = ReleasePipeline(
            self.queue, self.execution, self.client, self.installation, self.release, "*"
        )

    def enqueue(self, event="evt_first", kind="interaction"):
        body, headers = self.webhook(kind, event)
        receipt = self.ingress.accept(body, headers)["receipt"]
        self.assertTrue(self.pipeline.process_inbox(self.inbox))
        self.assertEqual(self.inbox.inspect(receipt)["status"], "completed")
        return body, headers

    def test_signed_ingress_defers_execution_and_patch_retry_uses_persisted_output(self):
        body, headers = self.enqueue()
        self.assertEqual(self.fake_executor.requests, [])
        self.assertEqual(self.patches, [])
        self.assertFalse(self.pipeline.work_one())  # disabled/queued UI must be delivered first
        self.assertTrue(self.pipeline.deliver_one())
        self.assertFalse(self.patches[-1]["enabled"])
        self.assertTrue(self.pipeline.work_one())
        self.fail_patch = True
        self.assertTrue(self.pipeline.deliver_one())
        self.fail_patch = False
        self.clock += 2
        self.queue.close()
        self.execution.close()
        self.open_pipeline()
        self.assertTrue(self.pipeline.deliver_one())
        self.assertEqual(self.patches[-1]["blocks"][0]["value"], "1")
        self.assertEqual(len(self.fake_executor.requests), 1)
        self.ingress.accept(body, headers)
        self.assertFalse(self.pipeline.process_inbox(self.inbox))
        self.assertFalse(self.pipeline.work_one())

    def test_worker_crash_after_execution_commit_does_not_rerun_action(self):
        self.enqueue()
        self.pipeline.deliver_one()
        item = self.queue.claim(self.pipeline.partition)
        data = item["payload"]
        result = self.execution.invoke(
            data["release_id"],
            data["action"],
            item["scope"],
            data["event"]["event_id"],
            data["inputs"],
        )
        self.assertEqual(result["status"], "succeeded")
        # No dispatch completion checkpoint; simulate a process restart after lease expiry.
        self.queue.close()
        self.execution.close()
        self.clock += 121
        self.open_pipeline()
        self.assertTrue(self.pipeline.work_one())
        self.assertTrue(self.pipeline.deliver_one())
        self.assertEqual(len(self.fake_executor.requests), 1)
        self.assertEqual(self.patches[-1]["blocks"][0]["value"], "1")

    def test_two_queued_clicks_deliver_in_scientific_order(self):
        self.enqueue("evt_one")
        self.enqueue("evt_two")
        self.pipeline.deliver_one()
        self.assertFalse(
            self.pipeline.deliver_one()
        )  # second initial view cannot overtake first result
        self.pipeline.work_one()
        self.pipeline.deliver_one()
        self.assertEqual(self.patches[-1]["blocks"][0]["value"], "1")
        self.pipeline.deliver_one()
        self.assertEqual(self.patches[-1]["blocks"][0]["value"], "1")
        self.pipeline.work_one()
        self.pipeline.deliver_one()
        self.assertEqual(self.patches[-1]["blocks"][0]["value"], "2")
        self.assertEqual(len(self.fake_executor.requests), 2)

    def test_reload_after_queued_action_uses_latest_projection_without_running_code(self):
        self.enqueue("evt_one")
        self.enqueue("evt_reload", kind="created")
        self.pipeline.deliver_one()
        self.pipeline.work_one()
        self.pipeline.deliver_one()
        self.pipeline.work_one()
        self.pipeline.deliver_one()
        self.assertEqual(self.patches[-1]["blocks"][0]["value"], "1")
        self.assertEqual(len(self.fake_executor.requests), 1)

    def test_queue_delivery_leases_fence_stale_worker(self):
        self.enqueue()
        old = self.queue.claim(self.pipeline.partition, delivery=True)
        self.clock += 121
        new = self.queue.claim(self.pipeline.partition, delivery=True)
        with self.assertRaises(DefinitionError):
            self.queue.delivered(old)
        self.queue.delivered(new)

    def test_revoked_access_and_foreign_installation_cannot_execute_or_deliver(self):
        self.enqueue()
        self.pipeline.deliver_one()
        self.pipeline.users = ["another-user"]
        self.pipeline.work_one()
        self.assertEqual(self.fake_executor.requests, [])
        other = ReleasePipeline(
            self.queue,
            self.execution,
            self.client,
            replace(self.installation, installation_id="foreign"),
            self.release,
            "*",
        )
        self.assertFalse(other.work_one())
        self.assertFalse(other.deliver_one())

    def test_failed_delivery_manual_retry_does_not_run_scientific_action(self):
        self.enqueue()
        self.pipeline.deliver_one()
        self.pipeline.work_one()
        self.fail_patch = True
        for _ in range(3):
            self.pipeline.deliver_one()
            self.clock += 10
        failed = [d for d in self.queue.inspect()["deliveries"] if d["status"] == "failed"][0]
        self.queue.retry_delivery(failed["id"])
        self.fail_patch = False
        self.pipeline.deliver_one()
        self.assertEqual(len(self.fake_executor.requests), 1)
        self.assertEqual(self.patches[-1]["blocks"][0]["value"], "1")

    def test_crash_after_queue_commit_replays_inbox_without_duplicate_job(self):
        from unittest.mock import patch

        body, headers = self.webhook()
        self.ingress.accept(body, headers)
        original = self.inbox.checkpoint

        def checkpoint(item, stage):
            if stage == "dispatched":
                raise KeyboardInterrupt("Simulated process stop")
            return original(item, stage)

        with patch.object(self.inbox, "checkpoint", side_effect=checkpoint):
            with self.assertRaises(KeyboardInterrupt):
                self.pipeline.process_inbox(self.inbox)
        self.clock += 61
        self.pipeline.process_inbox(self.inbox)
        self.assertEqual(len(self.queue.inspect()["jobs"]), 1)
        self.pipeline.deliver_one()
        self.pipeline.work_one()
        self.pipeline.deliver_one()
        self.assertEqual(len(self.fake_executor.requests), 1)

    def test_crash_during_action_waits_for_operator_instead_of_rerunning(self):
        def stop():
            raise KeyboardInterrupt("Simulated worker stop")

        self.enqueue()
        self.pipeline.deliver_one()
        self.fake_executor.during = stop
        with self.assertRaises(KeyboardInterrupt):
            self.pipeline.work_one()
        self.clock += 121
        self.pipeline.work_one()
        self.assertEqual(len(self.fake_executor.requests), 1)
        row = self.execution.db.execute("SELECT id FROM executions").fetchone()
        self.execution.recover(row["id"], cancel=True, note="Fake provider confirmed termination")
        self.clock += 2
        self.pipeline.work_one()
        self.pipeline.deliver_one()
        self.assertEqual(len(self.fake_executor.requests), 1)
        self.assertIn("Execution stopped", self.patches[-1]["blocks"][0]["value"])
