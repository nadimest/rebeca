"""Real action subprocess fixtures check execution separately from scientific assertions.

FakeModal supplies provider metadata only; this is not live Modal isolation evidence.
"""

import json
import tempfile
import unittest
from pathlib import Path

from rebeca.authoring_api import AuthoringWorkspace, reference
from rebeca.compute import ComputeService, OperationStore
from rebeca.compute_worker import ComputeWorker
from rebeca.deployments import DeploymentService
from rebeca.panel import PanelWorkspace
from rebeca.releases import runtime_fingerprint
from test_compute import FakeModal


class ProjectExecutionCheckTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.files = reference()["dilution_files"]
        self.workspace = AuthoringWorkspace(self.root)
        self.service = ComputeService(self.root)
        self.fake = FakeModal(self.root)
        self.worker = ComputeWorker(self.root, executor_factory=lambda app: self.fake)
        self.addCleanup(self.worker.stop)
        with OperationStore(self.root) as store:
            store.configure("fixture-app", 4, 50)
        self.counter = 0

    def request(self, **payload):
        self.counter += 1
        return {
            "request_id": f"request-{self.counter}",
            "expected_runtime": runtime_fingerprint(),
            "expected_policy_version": 1,
            "acknowledge_compute": True,
            **payload,
        }

    def work(self):
        with OperationStore(self.root) as store:
            operation = store.claim()
        self.worker.work(operation)
        return self.service.read("project", operation["id"])

    def run_project(self, files=None, events=None):
        files = files or self.files
        self.workspace.call("create", "project", name="Project", files=files)
        self.assertTrue(self.workspace.call("validate", "project")["valid"])
        revision = self.workspace.call("publish", "project", expected_version=1)["revision"]
        self.service.submit("project", "build", self.request(revision=revision))
        built = self.work()
        self.assertEqual(built["status"], "succeeded", built)
        self.release = built["release_id"]
        self.service.submit(
            "project",
            "test",
            self.request(
                release_id=self.release,
                events=events if events is not None else json.loads(files["ci-events.json"]),
            ),
        )
        return self.work()

    def test_success_records_execution_behaviour_and_actual_action_coverage(self):
        done = self.run_project()
        self.assertEqual(done["status"], "succeeded", done)
        checks = done["result"]["checks"]
        self.assertEqual(checks["execution"]["status"], "passed")
        self.assertEqual(checks["execution"]["action_events"], 3)
        self.assertEqual(checks["behaviour"]["status"], "passed")
        self.assertGreater(checks["behaviour"]["assertions"], 0)
        self.assertEqual(
            checks["behaviour"]["checked_assertions"], checks["behaviour"]["assertions"]
        )
        self.assertEqual(done["result"]["coverage"]["completed_actions"], ["calculate"])
        self.assertEqual(
            DeploymentService(self.root).passed_test("project", self.release)["id"], done["id"]
        )

    def test_incorrect_formula_passes_structure_and_execution_but_fails_behaviour(self):
        actions = self.files["actions.py"].replace(
            'stock_ul = (values["target"] / values["stock"]) * values["volume"]',
            'stock_ul = (values["target"] / values["stock"]) * values["volume"] * 0.5',
        )
        done = self.run_project({**self.files, "actions.py": actions})
        self.assertEqual(done["status"], "failed", done)
        self.assertEqual(done["result"]["checks"]["execution"]["status"], "passed")
        self.assertEqual(done["result"]["checks"]["behaviour"]["status"], "failed")
        self.assertEqual(done["result"]["events"][0]["execution_failures"], [])
        self.assertTrue(done["result"]["events"][0]["assertion_failures"])
        self.assertEqual(done["result"]["checks"]["behaviour"]["checked_assertions"], 4)

    def test_import_errors_are_execution_failures_not_behavioural_failures(self):
        done = self.run_project(
            {
                **self.files,
                "actions.py": "import rebeca_missing_dependency_fixture\n"
                + self.files["actions.py"],
            }
        )
        self.assertEqual(done["status"], "failed", done)
        self.assertEqual(done["result"]["checks"]["execution"]["status"], "failed")
        self.assertEqual(done["result"]["checks"]["behaviour"]["status"], "blocked")
        self.assertIn("ModuleNotFoundError", done["error"])

    def test_runtime_checks_all_registered_handlers_including_decorated_unused_bindings(self):
        actions = (
            self.files["actions.py"]
            + "\ndef break_binding(fn): return 7\n@break_binding\ndef unused(ctx): return {}\n"
        )
        yaml = self.files["rebeca.yaml"].replace(
            "  calculate: actions:calculate",
            "  calculate: actions:calculate\n  unused: actions:unused",
        )
        done = self.run_project({**self.files, "actions.py": actions, "rebeca.yaml": yaml})
        self.assertEqual(done["status"], "failed", done)
        self.assertIn("actions:unused is not callable", done["error"])
        self.assertEqual(done["result"]["checks"]["execution"]["status"], "failed")

    def test_execution_only_scenarios_do_not_qualify_as_behavioural_deployment_tests(self):
        events = [
            {k: v for k, v in e.items() if not k.startswith("expect_")}
            for e in json.loads(self.files["ci-events.json"])
        ]
        done = self.run_project(events=events)
        self.assertEqual(done["status"], "succeeded", done)
        self.assertEqual(done["result"]["checks"]["execution"]["status"], "passed")
        self.assertEqual(done["result"]["checks"]["behaviour"]["status"], "not_run")
        with self.assertRaisesRegex(ValueError, "with assertions"):
            DeploymentService(self.root).passed_test("project", self.release)
        self.assertEqual(
            PanelWorkspace(self.root).history("project")["progress"]["passed_release_ids"], []
        )

    def test_invalid_action_output_is_an_execution_contract_failure(self):
        prefix, suffix = self.files["actions.py"].rsplit("return {}", 1)
        done = self.run_project(
            {**self.files, "actions.py": prefix + 'return {"not-declared": "bad"}' + suffix}
        )
        self.assertEqual(done["status"], "failed", done)
        self.assertEqual(done["result"]["checks"]["execution"]["status"], "failed")
        self.assertEqual(done["result"]["checks"]["behaviour"]["status"], "blocked")

    def test_navigation_only_scenario_does_not_claim_python_execution(self):
        files = reference()["demo_files"]
        events = json.loads(files["ci-events.json"])[:1]
        done = self.run_project(files, events)
        self.assertEqual(done["status"], "succeeded", done)
        self.assertEqual(done["result"]["checks"]["execution"]["status"], "not_run")
        self.assertEqual(done["result"]["checks"]["execution"]["action_events"], 0)
        self.assertEqual(self.fake.calls, [])
        with self.assertRaisesRegex(ValueError, "required action execution"):
            DeploymentService(self.root).passed_test("project", self.release)
