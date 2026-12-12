"""Release/state/idempotency tests; fake execution does not establish Modal compatibility."""

import copy
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from rebeca.authoring import PublicationService
from rebeca.execution import ExecutionService
from rebeca.model import DefinitionError
from rebeca.releases import ReleaseStore, dependencies, runtime_fingerprint

ROOT = Path(__file__).resolve().parents[1]
MODAL = importlib.util.find_spec("modal") is not None


class FakeExecutor:
    def __init__(self):
        self.requests = []
        self.result = None
        self.during = None
        self.provider_terminal = True
        self.reconciliations = []
        self.before_started = None

    def execute(self, release, request, started):
        self.requests.append(copy.deepcopy(request))
        if self.before_started:
            self.before_started()
        started("sb-test")
        if self.during:
            self.during()
        if isinstance(self.result, Exception):
            raise self.result
        state = request["context"]["state"]
        state["clicks"] = state.get("clicks", 0) + 1
        result = (
            self.result
            if self.result is not None
            else {"state": state, "updates": {"status": str(state["clicks"])}, "logs": ""}
        )
        return {"result": result, "elapsed_seconds": 0.01, "provider_id": "sb-test"}

    def reconcile(self, release, execution_id, provider_id, *, terminate=False):
        self.reconciliations.append((execution_id, terminate))
        return {"terminal": self.provider_terminal, "provider_id": provider_id}


class ExecutionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        publisher = PublicationService(self.root)
        self.addCleanup(publisher.close)
        revision = publisher.publish_project(ROOT / "examples/hello-canvas", "hello", "Hello")[
            "revision"
        ]
        self.manifest = {
            "protocol": 1,
            "provider": "fake",
            "source_revision": revision,
            "runtime": runtime_fingerprint(),
            "image_id": "im-test",
            "requirements_lock": "",
            "configuration_version": "1",
        }
        self.releases = ReleaseStore(self.root)
        self.release = self.releases.save(self.manifest)
        self.executor = FakeExecutor()
        self.service = ExecutionService(self.root, self.executor)
        self.addCleanup(self.service.close)

    def invoke(self, event="first", **kwargs):
        return self.service.invoke(
            self.release, "greet", "counter", event, kwargs.get("inputs", {})
        )

    def test_state_survives_reopening_and_event_replay_does_not_increment(self):
        first = self.invoke()
        self.assertEqual(first["status"], "succeeded")
        self.assertEqual(first["result"]["state"], {"clicks": 1})
        self.assertEqual(self.invoke(), first)
        self.assertEqual(len(self.executor.requests), 1)
        other = ExecutionService(self.root, self.executor)
        self.addCleanup(other.close)
        second = other.invoke(self.release, "greet", "counter", "second", {})
        self.assertEqual(second["result"]["state"], {"clicks": 2})
        self.assertEqual(len(self.executor.requests), 2)

    def test_running_binding_blocks_other_events_and_duplicate_returns_receipt(self):
        other = ExecutionService(self.root, self.executor)
        self.addCleanup(other.close)

        def during():
            replay = other.invoke(self.release, "greet", "counter", "first", {})
            self.assertEqual(replay["status"], "running")
            with self.assertRaises(DefinitionError):
                other.invoke(self.release, "greet", "counter", "second", {})

        self.executor.during = during
        self.assertEqual(self.invoke()["status"], "succeeded")
        self.assertEqual(len(self.executor.requests), 1)

    def test_ambiguous_failure_remains_blocked_and_is_not_automatically_retried(self):
        self.executor.result = RuntimeError("unknown completion")
        first = self.invoke()
        self.assertEqual(first["status"], "interrupted")
        self.assertEqual(first["provider_id"], "sb-test")
        self.assertEqual(self.invoke()["id"], first["id"])
        with self.assertRaises(DefinitionError):
            self.invoke("another")
        self.assertEqual(len(self.executor.requests), 1)
        state = self.service.db.execute("SELECT state FROM execution_bindings").fetchone()[0]
        self.assertEqual(json.loads(state), {})

    def test_invalid_result_never_commits_state(self):
        self.executor.result = {
            "state": {"clicks": 99},
            "updates": {"undeclared": "bad"},
            "logs": "",
        }
        self.assertEqual(self.invoke()["status"], "interrupted")
        state = self.service.db.execute("SELECT state FROM execution_bindings").fetchone()[0]
        self.assertEqual(json.loads(state), {})

    def test_binding_pin_event_identity_and_input_validation(self):
        self.invoke()
        other = self.releases.save({**self.manifest, "configuration_version": "2"})
        with self.assertRaises(DefinitionError):
            self.service.invoke(other, "greet", "counter", "new", {})
        with self.assertRaises(DefinitionError):
            self.service.invoke(other, "greet", "counter", "first", {})
        with self.assertRaises(DefinitionError):
            self.invoke("new", inputs={"not-a-component": "x"})
        self.assertEqual(len(self.executor.requests), 1)

    def test_release_and_source_tampering_fail_before_execution(self):
        manifest_file = self.releases.directory / (self.release + ".json")
        manifest_file.write_text(json.dumps({**self.manifest, "image_id": "tampered"}))
        with self.assertRaises(DefinitionError):
            self.invoke()
        manifest_file.write_text(json.dumps(self.manifest))
        source = self.root / "revisions" / self.manifest["source_revision"] / "actions.py"
        source.write_text("modified")
        with self.assertRaises(DefinitionError):
            self.invoke()
        self.assertEqual(self.executor.requests, [])

    def test_dependency_policy_rejects_urls_and_build_flags(self):
        project = self.root / "project"
        project.mkdir()
        for requirement in [
            "pkg @ https://example.com/a.whl",
            "../local",
            "--index-url=evil",
            "pkg\n--extra-index-url=evil",
            'pkg; python_version>="3.12"',
        ]:
            (project / "pyproject.toml").write_text(
                "[project]\ndependencies=" + json.dumps([requirement])
            )
            with self.assertRaises(DefinitionError):
                dependencies(project)
        (project / "pyproject.toml").write_text('[project]\ndependencies=["numpy>=2,<3"]')
        self.assertEqual(dependencies(project), ["numpy>=2,<3"])

    def test_cancel_fences_inflight_result_and_preserves_committed_state(self):
        other = ExecutionService(self.root, self.executor)
        self.addCleanup(other.close)

        def during():
            row = other.db.execute("SELECT id FROM executions WHERE event_id='first'").fetchone()
            cancelled = other.recover(row["id"], cancel=True, note="Operator cancelled this test")
            self.assertEqual(cancelled["status"], "cancelled")

        self.executor.during = during
        first = self.invoke()
        self.assertEqual(first["status"], "cancelled")
        state = self.service.db.execute("SELECT state FROM execution_bindings").fetchone()[0]
        self.assertEqual(json.loads(state), {})
        self.assertIsNone(first["result"])
        self.executor.during = None
        self.assertEqual(self.invoke("second")["result"]["state"], {"clicks": 1})
        self.assertEqual(self.invoke()["status"], "cancelled")

    def test_unknown_provider_does_not_release_cancelled_binding(self):
        other = ExecutionService(self.root, self.executor)
        self.addCleanup(other.close)
        self.executor.provider_terminal = False

        def before_started():
            row = other.db.execute("SELECT id FROM executions").fetchone()
            result = other.recover(row["id"], cancel=True, note="Cancel before allocation returns")
            self.assertEqual(result["status"], "cancel_requested")

        self.executor.before_started = before_started
        self.executor.during = lambda: self.fail("Action must not start after cancellation request")
        result = self.invoke()
        self.assertEqual(result["status"], "cancel_requested")
        self.assertEqual(result["provider_id"], "sb-test")
        with self.assertRaises(DefinitionError):
            self.invoke("next")
        self.executor.provider_terminal = True
        terminal = other.recover(
            result["id"], acknowledge_effects=True, note="Confirmed no action ran"
        )
        self.assertEqual(terminal["status"], "cancelled")

    def test_reconcile_requires_acknowledgement_and_never_replays_code(self):
        self.executor.result = RuntimeError("Lost completion")
        first = self.invoke()
        with self.assertRaises(DefinitionError):
            self.service.recover(first["id"], note="Missing acknowledgement")
        self.executor.provider_terminal = False
        self.assertEqual(
            self.service.recover(
                first["id"], acknowledge_effects=True, note="Provider still running"
            )["status"],
            "interrupted",
        )
        self.executor.provider_terminal = True
        resolved = self.service.recover(
            first["id"], acknowledge_effects=True, note="Reviewed effects; retain prior state"
        )
        self.assertEqual(resolved["status"], "resolved")
        self.assertEqual(len(self.executor.requests), 1)
        self.assertEqual(self.invoke()["status"], "resolved")
        self.executor.result = None
        self.assertEqual(self.invoke("second")["result"]["state"], {"clicks": 1})
        operations = self.service.db.execute(
            "SELECT operation FROM execution_operations"
        ).fetchall()
        self.assertIn("resolved", [r[0] for r in operations])

    def test_completed_execution_cancellation_is_noop_and_recovery_survives_source_loss(self):
        success = self.invoke()
        self.assertEqual(
            self.service.recover(success["id"], cancel=True, note="Late cancel"), success
        )
        self.assertEqual(self.executor.reconciliations, [])
        self.executor.result = RuntimeError("Lost completion")
        failed = self.invoke("second")
        source = self.root / "revisions" / self.manifest["source_revision"] / "actions.py"
        source.unlink()
        recovered = self.service.recover(
            failed["id"],
            acknowledge_effects=True,
            note="Inspected terminal provider after source removal",
        )
        self.assertEqual(recovered["status"], "resolved")


@unittest.skipUnless(MODAL, "Install modal extra for SDK boundary tests")
class ModalBoundaryTests(unittest.TestCase):
    def test_cleanup_on_protocol_error_and_no_credentials_or_network(self):
        from rebeca.modal_adapter import ModalAdapter, PROFILE

        adapter = ModalAdapter("test-app")
        sandbox = Mock()
        sandbox.object_id = "sb-test"
        sandbox.poll.return_value = 0
        process = sandbox.exec.return_value
        process.stdout = iter(["not-json"])
        process.wait.return_value = 0
        release = {"app": "test-app", "profile": dict(PROFILE), "image_id": "im-test"}
        request = {"execution_id": "test-execution", "handler": "run", "context": {}}
        with (
            patch("rebeca.modal_adapter.modal.App.lookup"),
            patch("rebeca.modal_adapter.modal.Image.from_id"),
            patch("rebeca.modal_adapter.modal.Sandbox.create", return_value=sandbox) as create,
        ):
            with self.assertRaises(json.JSONDecodeError):
                adapter.execute(release, request, Mock())
        sandbox.terminate.assert_called_once_with(wait=True)
        self.assertTrue(create.call_args.kwargs["block_network"])
        self.assertEqual(create.call_args.kwargs["secrets"], [])
        self.assertFalse(create.call_args.kwargs["include_oidc_identity_token"])
        self.assertNotIn("env", create.call_args.kwargs)
        self.assertEqual(create.call_args.kwargs["cpu"], (0.125, 0.5))

    def test_flow_definition_crosses_the_actual_modal_stdin_protocol(self):
        from rebeca.modal_adapter import ModalAdapter, PROFILE

        sandbox = Mock()
        sandbox.object_id = "sb-flow"
        sandbox.poll.return_value = 0
        process = sandbox.exec.return_value
        process.stdout = iter(
            [json.dumps({"state": {}, "updates": {}, "logs": "", "page": "results", "trace": []})]
        )
        process.wait.return_value = 0
        request = {
            "execution_id": "flow-test",
            "handler": None,
            "handlers": ["calculate", "other"],
            "context": {},
            "flow": "review",
            "flow_spec": {"actions": {}, "flows": {}},
        }
        with (
            patch("rebeca.modal_adapter.modal.App.lookup"),
            patch("rebeca.modal_adapter.modal.Image.from_id"),
            patch("rebeca.modal_adapter.modal.Sandbox.create", return_value=sandbox),
        ):
            ModalAdapter().execute(
                {"app": "rebeca-development", "profile": dict(PROFILE), "image_id": "im-flow"},
                request,
                Mock(),
            )
        sent = json.loads(process.stdin.write.call_args.args[0])
        self.assertEqual(sent["flow"], "review")
        self.assertEqual(sent["handlers"], request["handlers"])
        self.assertEqual(sent["flow_spec"], request["flow_spec"])
        self.assertNotIn("execution_id", sent)
        sandbox.terminate.assert_called_once_with(wait=True)

    def test_cleanup_failure_prevents_success(self):
        from rebeca.modal_adapter import ModalAdapter, PROFILE

        sandbox = Mock()
        sandbox.object_id = "sb-test"
        sandbox.poll.return_value = None
        sandbox.exec.return_value.stdout = iter(["{}"])
        sandbox.exec.return_value.wait.return_value = 0
        with (
            patch("rebeca.modal_adapter.modal.App.lookup"),
            patch("rebeca.modal_adapter.modal.Image.from_id"),
            patch("rebeca.modal_adapter.modal.Sandbox.create", return_value=sandbox),
        ):
            with self.assertRaisesRegex(RuntimeError, "termination"):
                ModalAdapter().execute(
                    {"app": "rebeca-development", "profile": dict(PROFILE), "image_id": "im-test"},
                    {"execution_id": "test", "handler": "run", "context": {}},
                    Mock(),
                )

    def test_modal_lookup_absence_is_not_terminal_evidence(self):
        from rebeca.modal_adapter import ModalAdapter
        import modal

        with patch(
            "rebeca.modal_adapter.modal.Sandbox.from_name",
            side_effect=modal.exception.NotFoundError("not found"),
        ):
            result = ModalAdapter().reconcile(
                {"app": "rebeca-development"}, "id", None, terminate=True
            )
        self.assertFalse(result["terminal"])

    def test_modal_reconciliation_confirms_termination(self):
        from rebeca.modal_adapter import ModalAdapter

        sandbox = Mock()
        sandbox.poll.return_value = 0
        sandbox.object_id = "sb-recovery"
        with patch("rebeca.modal_adapter.modal.Sandbox.from_id", return_value=sandbox):
            result = ModalAdapter().reconcile(
                {"app": "rebeca-development"}, "id", "sb-recovery", terminate=True
            )
        self.assertTrue(result["terminal"])
        sandbox.terminate.assert_called_once_with(wait=True)
