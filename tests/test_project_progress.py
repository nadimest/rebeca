"""Source-scoped progress from durable fixtures; no live provider or Benchling claim."""

import json
import tempfile
import unittest
from pathlib import Path

from rebeca.authoring_api import AuthoringWorkspace, reference
from rebeca.compute import ComputeService, OperationStore
from rebeca.compute_worker import ComputeWorker
from rebeca.deployments import DeploymentService, DeploymentStore
from rebeca.panel import PanelWorkspace
from rebeca.releases import runtime_fingerprint
from test_compute import FakeModal
from test_deployments import INSTALLATION


class ProjectProgressTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.files = reference()["dilution_files"]
        self.authoring = AuthoringWorkspace(self.root)
        self.authoring.call("create", "lab", name="Lab", files=self.files)
        self.panel = PanelWorkspace(self.root)
        self.counter = 0

    def request(self, **data):
        self.counter += 1
        return {
            "request_id": f"request-{self.counter}",
            "expected_runtime": runtime_fingerprint(),
            "expected_policy_version": 1,
            "acknowledge_compute": True,
            **data,
        }

    def built_and_tested(self):
        self.revision = self.authoring.call("publish", "lab", expected_version=1)["revision"]
        with OperationStore(self.root) as store:
            store.configure("fixture-app", 4, 50)
        self.compute = ComputeService(self.root)
        fake = FakeModal(self.root)
        worker = ComputeWorker(self.root, executor_factory=lambda app: fake)
        self.addCleanup(worker.stop)

        def work():
            with OperationStore(self.root) as store:
                operation = store.claim()
            worker.work(operation)
            return self.compute.read("lab", operation["id"])

        self.compute.submit("lab", "build", self.request(revision=self.revision))
        built = work()
        self.assertEqual(built["status"], "succeeded", built)
        self.release = built["release_id"]
        self.compute.submit(
            "lab",
            "test",
            self.request(release_id=self.release, events=json.loads(self.files["ci-events.json"])),
        )
        self.tested = work()
        self.assertEqual(self.tested["status"], "succeeded", self.tested)

    def test_history_is_static_and_does_not_initialize_compute_or_runtime_stores(self):
        marker = self.root / "must-not-import"
        files = {
            **self.files,
            "actions.py": f"from pathlib import Path\nPath({str(marker)!r}).touch()\n"
            + self.files["actions.py"],
        }
        self.authoring.call("update", "lab", expected_version=1, files=files)
        before = self.panel.history("lab")
        self.assertEqual(before["draft_version"], 2)
        self.assertFalse(before["current_source_published"])
        self.assertEqual(before["progress"]["release_ids"], [])
        self.authoring.call("publish", "lab", expected_version=2)
        self.assertTrue(self.panel.history("lab")["current_source_published"])
        self.assertFalse(marker.exists())
        for name in ["compute.sqlite3", "dispatch.sqlite3", "executions.sqlite3", "releases"]:
            self.assertFalse((self.root / name).exists(), name)

    def test_success_is_exact_to_saved_source_and_project_then_survives_restart(self):
        self.built_and_tested()
        status = self.panel.history("lab")["progress"]
        self.assertEqual(status["release_ids"], [self.release])
        self.assertEqual(status["passed_release_ids"], [self.release])
        self.assertEqual(status["latest_test"]["id"], self.tested["id"])
        self.assertNotIn("result", status["latest_test"])
        self.assertNotIn("inputs", json.dumps(status))
        self.assertEqual(PanelWorkspace(self.root).history("lab")["progress"], status)
        # Identical published source may reuse an environment, but never another project's test.
        self.authoring.call("create", "other", name="Other", files=self.files)
        self.authoring.call("publish", "other", expected_version=1)
        self.assertEqual(self.panel.history("other")["progress"]["passed_release_ids"], [])
        self.authoring.call(
            "update", "lab", expected_version=1, files={**self.files, "notes.txt": "changed"}
        )
        changed = self.panel.history("lab")
        self.assertFalse(changed["current_source_published"])
        self.assertEqual(changed["progress"]["release_ids"], [])
        self.assertEqual(changed["progress"]["passed_release_ids"], [])
        self.assertIsNone(changed["progress"]["latest_test"])

    def test_old_deployment_and_corrupt_receipt_cannot_claim_current_tested_source(self):
        self.built_and_tested()
        with DeploymentStore(self.root) as store:
            store.configure(
                "dev",
                "Development",
                INSTALLATION,
                "rebeca_workflows",
                "fixture-app",
                ["usr_a"],
                20,
                allow_loopback=True,
            )
        deployments = DeploymentService(self.root)
        review = deployments.review("lab", "dev")
        deployments.change(
            "lab",
            "dev",
            "activate",
            {
                "request_id": "activate",
                "expected_target_version": review["target"]["version"],
                "expected_deployment_version": 0,
                "release_id": self.release,
                "test_id": self.tested["id"],
                "users": ["usr_a"],
                "note": "Synthetic review",
            },
        )
        self.assertEqual(self.panel.history("lab")["progress"]["deployments"]["current"], 1)
        self.authoring.call("create", "other", name="Other", files=self.files)
        self.authoring.call("publish", "other", expected_version=1)
        self.assertEqual(self.panel.history("other")["progress"]["deployments"]["current"], 0)
        self.authoring.call(
            "update", "lab", expected_version=1, files={**self.files, "notes.txt": "new source"}
        )
        changed = self.panel.history("lab")["progress"]
        self.assertEqual(changed["deployments"]["earlier"], 1)
        self.assertEqual(changed["deployments"]["current"], 0)
        with OperationStore(self.root) as store:
            store.db.execute(
                "UPDATE compute_operations SET result=? WHERE id=?",
                ('{"fixture_only":true,"events":[]}', self.tested["id"]),
            )
            store.db.commit()
        self.authoring.call("update", "lab", expected_version=2, files=self.files)
        self.assertEqual(self.panel.history("lab")["progress"]["passed_release_ids"], [])
        (self.root / "releases" / (self.release + ".json")).write_text("{}")
        corrupt = self.panel.history("lab")["progress"]
        self.assertEqual(corrupt["release_ids"], [])
        self.assertEqual(corrupt["deployments"]["unknown"], 1)

    def test_other_projects_cannot_push_publication_out_of_status_inventory(self):
        self.authoring.call("publish", "lab", expected_version=1)
        for index in range(102):
            project = f"other-{index}"
            self.authoring.call("create", project, name=project, files=self.files)
            self.authoring.call("publish", project, expected_version=1)
        self.assertTrue(self.panel.history("lab")["current_source_published"])
        self.assertEqual(len(self.panel.history("lab")["revisions"]), 1)


if __name__ == "__main__":
    unittest.main()
