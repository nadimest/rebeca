"""Scientific completion boundaries. Fake providers do not prove live compatibility."""

import copy
import tempfile
import unittest
from pathlib import Path

from rebeca.authoring import PublicationService
from rebeca.connections import ConnectionBroker, ConnectionError, Principal
from rebeca.execution import ExecutionService
from rebeca.model import DefinitionError, load
from rebeca.releases import ReleaseStore, runtime_fingerprint
from rebeca.scientific import ScientificExecution

ROOT = Path(__file__).resolve().parents[1]


class Crash(BaseException):
    pass


class Entity:
    base_url = "https://synthetic.benchling.com"

    def __init__(self):
        self.reads = self.writes = 0
        self.data = {
            "id": "bfi_test",
            "modified_at": "v1",
            "fields": {
                "Time of measurement": "2026-10-23T12:00:00Z",
                "Cultivation time [h]": None,
                "Private": "never-pass-to-action",
            },
        }
        self.fail = False
        self.crash = False

    def read(self, entity):
        self.reads += 1
        return copy.deepcopy(self.data)

    def write(self, entity, fields):
        self.writes += 1
        self.data["fields"].update(fields)
        self.data["modified_at"] = "v2"
        if self.crash:
            raise Crash()
        if self.fail:
            raise RuntimeError("transport after effect")
        return copy.deepcopy(self.data)


class Executor:
    def __init__(self):
        self.requests = []
        self.during = None
        self.bad = False

    def execute(self, release, request, started):
        self.requests.append(copy.deepcopy(request))
        started("sandbox-test")
        if self.during:
            self.during()
        return {
            "result": {
                "state": {"cultivation_hours": 4.0},
                "updates": {"unknown" if self.bad else "status": "4 h"},
                "logs": "",
            },
            "elapsed_seconds": 0.1,
        }

    def reconcile(self, *args, **kwargs):
        return {"terminal": True, "provider_id": "sandbox-test"}


class ScientificExecutionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        publisher = PublicationService(self.root)
        revision = publisher.publish_project(ROOT / "examples/scientific-hours", "hours", "Hours")[
            "revision"
        ]
        publisher.close()
        self.release = ReleaseStore(self.root).save(
            {
                "protocol": 1,
                "provider": "fake",
                "source_revision": revision,
                "runtime": runtime_fingerprint(),
                "image_id": "im-test",
                "requirements_lock": "",
                "configuration_version": "1",
            }
        )
        self.policy = {
            "id": "science",
            "origin": Entity.base_url,
            "installation": "app-test",
            "release": self.release,
            "users": ["user-test"],
            "enabled": True,
            "access_mode": "app",
            "entities": ["bfi_test"],
            "read_fields": ["Time of measurement", "Cultivation time [h]"],
            "write_fields": ["Cultivation time [h]"],
        }
        self.entity = Entity()
        self.broker = ConnectionBroker(self.root, lambda: copy.deepcopy(self.policy), self.entity)
        self.addCleanup(self.broker.close)
        self.science = ScientificExecution(self.broker)
        self.executor = Executor()
        self.service = ExecutionService(self.root, self.executor, scientific=self.science)
        self.addCleanup(self.service.close)
        self.principal = Principal("app-test", self.release, "user-test")
        self.inputs = {"measurement": "bfi_test", "start": "2026-10-23T08:00:00Z"}

    def invoke(self, event="one", **kwargs):
        return self.service.invoke(
            self.release,
            "calculate",
            "binding",
            event,
            self.inputs,
            principal=kwargs.get("principal", self.principal),
        )

    def test_snapshot_write_and_replay_are_scoped(self):
        result = self.invoke()
        self.assertEqual(result["status"], "succeeded")
        snapshot = self.executor.requests[0]["context"]["records"]["record"]
        self.assertNotIn("Private", snapshot["fields"])
        self.assertNotIn("principal", snapshot)
        self.assertEqual(self.entity.data["fields"]["Cultivation time [h]"], 4)
        self.assertEqual(self.invoke(), result)
        self.assertEqual((len(self.executor.requests), self.entity.writes), (1, 1))
        with self.assertRaises(ConnectionError):
            self.invoke(principal=Principal("foreign", self.release, "user-test"))

    def test_missing_broker_and_revocation_prevent_execution(self):
        self.policy["enabled"] = False
        with self.assertRaises(ConnectionError):
            self.invoke()
        self.assertEqual(self.executor.requests, [])
        self.assertEqual(self.entity.reads, 0)
        with self.assertRaises(DefinitionError):
            self.invoke(principal=None)

    def test_invalid_action_output_never_writes(self):
        self.executor.bad = True
        self.assertEqual(self.invoke()["status"], "interrupted")
        self.assertEqual(self.entity.writes, 0)

    def test_cancel_before_completion_prevents_scientific_write(self):
        other = ExecutionService(self.root, self.executor, scientific=self.science)
        self.addCleanup(other.close)

        def cancel():
            eid = self.executor.requests[0]["execution_id"]
            other.recover(eid, cancel=True, note="cancel before scientific completion")

        self.executor.during = cancel
        self.assertEqual(self.invoke()["status"], "cancelled")
        self.assertEqual(self.entity.writes, 0)

    def test_crash_after_saved_completion_restarts_without_rerunning_action(self):
        original = self.science.apply
        self.science.apply = lambda *args: (_ for _ in ()).throw(Crash())
        with self.assertRaises(Crash):
            self.invoke()
        self.science.apply = original
        restarted = ExecutionService(self.root, self.executor, scientific=self.science)
        self.addCleanup(restarted.close)
        result = restarted.invoke(
            self.release, "calculate", "binding", "one", self.inputs, principal=self.principal
        )
        self.assertEqual(result["status"], "succeeded")
        self.assertEqual((len(self.executor.requests), self.entity.writes), (1, 1))

    def test_crash_after_broker_receipt_reuses_write_and_commits_state_once(self):
        original = self.science.apply

        def apply_then_crash(*args):
            original(*args)
            raise Crash()

        self.science.apply = apply_then_crash
        with self.assertRaises(Crash):
            self.invoke()
        self.science.apply = original
        self.assertEqual(self.invoke()["status"], "succeeded")
        self.assertEqual(self.entity.writes, 1)
        self.assertEqual(len(self.executor.requests), 1)
        self.assertEqual(
            self.service.db.execute("SELECT version FROM execution_bindings").fetchone()[0], 1
        )

    def test_crash_during_write_blocks_replay_until_operator_review(self):
        self.entity.crash = True
        with self.assertRaises(Crash):
            self.invoke()
        self.entity.crash = False
        self.assertEqual(self.invoke()["status"], "interrupted")
        self.assertEqual(self.entity.writes, 1)
        self.assertEqual(len(self.executor.requests), 1)
        with self.assertRaises(DefinitionError):
            self.invoke("two")

    def test_revocation_during_action_prevents_write(self):
        self.executor.during = lambda: self.policy.update(enabled=False)
        self.assertEqual(self.invoke()["status"], "interrupted")
        self.assertEqual(self.entity.writes, 0)

    def test_entity_modification_during_modal_action_prevents_write(self):
        self.executor.during = lambda: self.entity.data.update(modified_at="external-change")
        self.assertEqual(self.invoke()["status"], "interrupted")
        self.assertEqual(self.entity.writes, 0)

    def test_canvas_delivery_retry_does_not_repeat_scientific_effect(self):
        from rebeca.benchling_dispatch import ReleasePipeline
        from rebeca.dispatch import DispatchQueue
        from rebeca.canvas_client import CanvasAPIError
        from rebeca.webhooks import CanvasEvent, Installation

        entity = self.entity

        class Canvas:
            base_url = entity.base_url
            calls = 0
            payloads = []

            def patch(self, canvas_id, payload):
                self.calls += 1
                if self.calls == 2:
                    raise CanvasAPIError("temporary", retryable=True)
                self.payloads.append(payload)

        client = Canvas()
        clock = [1000]
        queue = DispatchQueue(self.root, clock=lambda: clock[0])
        self.addCleanup(queue.close)
        installation = Installation(
            "tenant", "app-test", "appdef_test", entity.base_url, frozenset({"science"})
        )
        pipeline = ReleasePipeline(queue, self.service, client, installation, self.release, "*")
        event = CanvasEvent(
            "canvas-science",
            "interaction",
            "tenant",
            "app-test",
            "science",
            "canvas-test",
            None,
            "calculate",
            "user-test",
        )
        pipeline.accept(event, self.inputs)
        pipeline.deliver_one()
        pipeline.work_one()
        pipeline.deliver_one()
        self.assertEqual(self.entity.writes, 1)
        clock[0] += 5
        pipeline.deliver_one()
        self.assertEqual(len(self.executor.requests), 1)
        self.assertEqual(self.entity.writes, 1)
        self.assertTrue(client.payloads[-1]["enabled"])
        self.assertIn("4 h", str(client.payloads[-1]))

    def test_schema_validation_is_static_and_rejects_invalid_science(self):
        import yaml

        source = self.root / "invalid"
        source.mkdir()
        document = yaml.safe_load((ROOT / "examples/scientific-hours/rebeca.yaml").read_text())
        (source / "actions.py").write_text(
            "raise RuntimeError('must not run')\ndef calculate(ctx): pass\n"
        )
        for key, value in [
            ("action", "missing"),
            ("entity_input", "status"),
            ("read_fields", ["duplicate", "duplicate"]),
            ("write_fields", []),
        ]:
            invalid = copy.deepcopy(document)
            invalid["scientific"][key] = value
            (source / "rebeca.yaml").write_text(yaml.safe_dump(invalid))
            with self.assertRaises(DefinitionError):
                load(source / "rebeca.yaml")
        (source / "rebeca.yaml").write_text(yaml.safe_dump(document))
        self.assertEqual(load(source / "rebeca.yaml")["name"], "Cultivation hours")


if __name__ == "__main__":
    unittest.main()
