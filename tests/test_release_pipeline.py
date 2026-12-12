"""Exact Git commits through provider fixtures, deployment receipts and rollback."""

import io
import json
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient

from rebeca.authoring_api import AuthoringWorkspace
from rebeca.compute import OperationStore
from rebeca.deployment_cli import main as deployment_main
from rebeca.deployments import DeploymentService
from rebeca.onboarding import OnboardingService
from rebeca.operations_api import create_app
from rebeca.pipeline import run_pipeline
from test_application_flows import FILES
from test_compute import FakeModal
from test_onboarding import SETUP


class ReleasePipelineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.git("init", "-b", "main")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        for name, value in FILES.items():
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(value)
        self.commit()
        self.workspace = self.root / "workspace"
        self.fake = FakeModal(self.workspace)
        with OperationStore(self.workspace) as store:
            store.configure("fixture-app", 4, 40)
        OnboardingService(self.workspace).save("dev", SETUP)
        self.args = SimpleNamespace(
            state_dir=self.workspace,
            repository=self.repo,
            ref="HEAD",
            subdirectory="",
            project_id="lab",
            name="Lab",
            tag=[],
            publish=True,
            build=True,
            events=self.repo / "ci-events.json",
            deploy="dev",
            target_version=1,
            deployment_version=0,
            users=["usr_fixture"],
            note="Reviewed synthetic release",
            app="fixture-app",
            request_id="ci-one",
            output=self.root / "receipt.json",
            timeout=30,
        )

    def git(self, *args):
        return (
            subprocess.run(["git", "-C", str(self.repo), *args], check=True, capture_output=True)
            .stdout.decode()
            .strip()
        )

    def commit(self):
        self.git("add", ".")
        self.git("commit", "-m", "Fixture source")

    def run_ci(self):
        return run_pipeline(self.args, executor_factory=lambda app: self.fake)

    def test_commit_build_test_deploy_retry_second_commit_and_cli_rollback(self):
        first = self.run_ci()
        self.assertEqual(first["status"], "succeeded", first)
        self.assertEqual(first["commit"], self.git("rev-parse", "HEAD"))
        self.assertTrue(first["git"]["source_matches_commit"])
        self.assertEqual(first["deployment"]["deployment"]["test_id"], first["test_id"])
        self.assertTrue(
            DeploymentService(self.workspace).passed_test(
                "lab", first["release_id"], first["test_id"]
            )
        )
        calls, builds = len(self.fake.calls), self.fake.builds
        self.assertEqual(self.run_ci(), first)
        self.assertEqual((len(self.fake.calls), self.fake.builds), (calls, builds))
        source = self.repo / "rebeca.yaml"
        source.write_text(source.read_text().replace("name: Lab tools", "name: Lab tools v2", 1))
        self.commit()
        self.args.request_id = "ci-two"
        self.args.deployment_version = 1
        second = self.run_ci()
        self.assertEqual(second["status"], "succeeded", second)
        self.assertNotEqual(first["release_id"], second["release_id"])
        rollback = self.root / "rollback.json"
        rollback.write_text(
            json.dumps(
                {
                    "request_id": "rollback-one",
                    "expected_target_version": 1,
                    "expected_deployment_version": 2,
                    "release_id": first["release_id"],
                    "test_id": first["test_id"],
                    "users": ["usr_fixture"],
                    "note": "Reviewed rollback",
                    "rollback_to": first["deployment"]["change_id"],
                }
            )
        )
        with redirect_stdout(io.StringIO()):
            code = deployment_main(
                [
                    "--state-dir",
                    str(self.workspace),
                    "rollback",
                    "lab",
                    "--target",
                    "dev",
                    "--request",
                    str(rollback),
                    "--output",
                    str(self.root / "rollback-receipt.json"),
                ]
            )
        self.assertEqual(code, 0)
        self.assertEqual(
            DeploymentService(self.workspace).review("lab", "dev")["deployment"]["release_id"],
            first["release_id"],
        )
        self.assertEqual(json.loads(self.args.output.read_text()), second)

    def test_failed_fixtures_cannot_deploy_and_retry_never_allocates_again(self):
        events = json.loads(self.args.events.read_text())
        events[0]["expect_page"] = "home"
        self.args.events = self.root / "failing-events.json"
        self.args.events.write_text(json.dumps(events))
        result = self.run_ci()
        self.assertEqual(result["status"], "failed", result)
        self.assertEqual(result["test"]["result"]["events"][0]["status"], "failed")
        self.assertEqual(
            DeploymentService(self.workspace).review("lab", "dev")["deployment"]["version"], 0
        )
        builds = self.fake.builds
        self.assertEqual(self.run_ci(), result)
        self.assertEqual(self.fake.builds, builds)
        self.assertEqual(json.loads(self.args.output.read_text())["status"], "failed")

    def test_ci_rejects_independent_draft_edits_and_changed_retry_payload(self):
        first = self.run_ci()
        self.args.note = "Different activation intent"
        with self.assertRaisesRegex(ValueError, "different inputs"):
            self.run_ci()
        self.args.note = "Reviewed synthetic release"
        workspace = AuthoringWorkspace(self.workspace)
        draft = workspace.call("read", "lab")
        workspace.call(
            "update",
            "lab",
            expected_version=draft["version"],
            files={**draft["files"], "notes.txt": "uncommitted browser work"},
        )
        source = self.repo / "rebeca.yaml"
        source.write_text(source.read_text().replace("name: Lab tools", "name: Lab tools next", 1))
        self.commit()
        self.args.request_id = "new-commit"
        self.args.deployment_version = 1
        with self.assertRaisesRegex(ValueError, "independent changes"):
            self.run_ci()
        self.assertEqual(
            workspace.call("read", "lab")["files"]["notes.txt"], "uncommitted browser work"
        )
        self.assertEqual(self.fake.builds, 1)
        self.assertEqual(
            DeploymentService(self.workspace).review("lab", "dev")["deployment"]["release_id"],
            first["release_id"],
        )

    def test_operator_api_requires_its_bearer_and_reviews_and_reuses_release_changes(self):
        first = self.run_ci()
        token = "operator-fixture-token-0123456789"
        with TestClient(
            create_app(self.workspace, token), base_url="http://127.0.0.1:8770"
        ) as client:
            route = "/v1/projects/lab/deployments?target=dev"
            self.assertEqual(client.get(route).status_code, 401)
            headers = {"Authorization": "Bearer " + token}
            self.assertEqual(
                client.get(
                    route, headers={**headers, "Origin": "https://example.invalid"}
                ).status_code,
                403,
            )
            review = client.get(route, headers=headers)
            self.assertEqual(review.status_code, 200)
            self.assertEqual(review.json()["deployment"]["test_id"], first["test_id"])
            data = {
                "request_id": "disable-ci",
                "expected_target_version": 1,
                "expected_deployment_version": 1,
                "note": "Reviewed disable",
            }
            route = "/v1/projects/lab/targets/dev/disable"
            changed = client.post(route, json=data, headers=headers)
            self.assertEqual(changed.status_code, 200, changed.text)
            self.assertFalse(changed.json()["deployment"]["enabled"])
            self.assertEqual(client.post(route, json=data, headers=headers).json(), changed.json())
            self.assertEqual(client.get("/connections", headers=headers).status_code, 404)
