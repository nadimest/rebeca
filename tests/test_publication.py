"""Publication/registry boundary and hot deployment acceptance checks."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from rebeca.model import DefinitionError
from rebeca.registry import SQLiteRegistry
from rebeca.webhooks import CanvasEvent, Installation, WebhookError
from rebeca.workflows import WorkflowRouter

ROOT = Path(__file__).resolve().parents[1]


class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.state = self.root / "platform"
        self.installation = Installation(
            "ten_test",
            "app_test",
            "def_test",
            "https://example.com",
            frozenset({"rebeca_workflows"}),
        )
        self.router = WorkflowRouter(None, self.installation, self.state)
        self.addCleanup(lambda: self.router.close() if not self.router.owner.closed else None)

    def cli(self, *args, expected=0):
        completed = subprocess.run(
            [
                sys.executable,
                "-m",
                "rebeca.cli",
                "workflow",
                "--state-dir",
                str(self.state),
                *map(str, args),
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(completed.returncode, expected, completed.stdout + completed.stderr)
        return completed.stdout

    def publish(self, project, identity):
        return json.loads(self.cli("publish", project, "--id", identity, "--name", identity))[
            "revision"
        ]

    def deploy(self, identity, revision, *access):
        self.cli(
            "deploy",
            identity,
            revision,
            "--tenant-id",
            "ten_test",
            "--installation-id",
            "app_test",
            "--app-definition-id",
            "def_test",
            *(access or ("--all-users",)),
        )

    def event(self, canvas):
        return CanvasEvent(
            "evt_" + canvas,
            "interaction",
            "ten_test",
            "app_test",
            "rebeca_workflows",
            canvas,
            None,
            "run",
            "user_test",
        )

    def result(self, canvas):
        event = self.event(canvas)
        return self.router.for_event(event).dispatch(event.interaction({}))["canvas"]["blocks"][0][
            "value"
        ]

    def test_third_project_and_update_while_same_router_runs(self):
        for identity, example in (("hello", "hello-canvas"), ("analysis", "plate-analysis")):
            self.deploy(identity, self.publish(ROOT / "examples" / example, identity))
        self.assertEqual(len(self.router.catalog), 2)
        source = self.root / "third"
        shutil.copytree(ROOT / "examples/third-workflow", source)
        v1 = self.publish(source, "third")
        self.assertEqual(len(self.router.catalog), 2)  # publication does not grant access
        self.deploy("third", v1)
        self.assertEqual(len(self.router.catalog), 3)
        inventory = json.loads(self.cli("list"))
        self.assertEqual(len(inventory["revisions"]), 3)
        self.assertEqual(len(inventory["deployments"]), 3)
        self.router.select(self.event("old"), "third")
        self.assertEqual(self.result("old"), "Third workflow revision one.")
        action = source / "actions.py"
        action.write_text(action.read_text().replace("revision one", "revision two"))
        v2 = self.publish(source, "third")
        self.assertNotEqual(v1, v2)
        self.deploy("third", v2)
        # Deleting the editable source cannot affect either published artifact.
        shutil.rmtree(source)
        self.router.select(self.event("new"), "third")
        self.assertEqual(self.result("old"), "Third workflow revision one.")
        self.assertEqual(self.result("new"), "Third workflow revision two.")
        self.assertEqual(self.router.binding(self.event("old"))["revision"], v1)
        self.router.select(self.event("old"), "third")  # retry retains the old revision
        self.router.close()
        self.router = WorkflowRouter(None, self.installation, self.state)
        self.assertEqual(self.result("old"), "Third workflow revision one.")
        self.assertEqual(self.result("new"), "Third workflow revision two.")

    def test_static_publication_access_and_artifact_integrity(self):
        source = self.root / "third"
        shutil.copytree(ROOT / "examples/third-workflow", source)
        marker = self.root / "executed"
        (source / "actions.py").write_text(
            f"from pathlib import Path\nPath({str(marker)!r}).touch()\ndef run(ctx): pass\n"
        )
        revision = self.publish(source, "third")
        self.assertFalse(marker.exists())
        self.assertEqual(revision, self.publish(source, "third"))
        self.deploy("third", revision, "--user", "other_user")
        with self.assertRaises(WebhookError):
            self.router.select(self.event("denied"), "third")
        registry = SQLiteRegistry(self.state / "registry.sqlite3")
        self.addCleanup(registry.close)
        self.assertEqual(registry.deployments("another_tenant", "app_test", "def_test"), {})
        self.assertEqual(registry.deployments("ten_test", "another_app", "def_test"), {})
        self.assertEqual(registry.deployments("ten_test", "app_test", "another_def"), {})
        with self.assertRaises(DefinitionError):
            registry.deploy("ten_test", "app_test", "def_test", "third", "0" * 64)
        self.deploy("third", revision)
        self.router.select(self.event("bound"), "third")
        self.deploy("third", revision, "--user", "other_user")
        with self.assertRaises(WebhookError):
            self.router.for_event(self.event("bound"))
        (self.state / "revisions" / revision / "actions.py").write_text("tampered")
        self.cli(
            "deploy",
            "third",
            revision,
            "--tenant-id",
            "ten_test",
            "--installation-id",
            "app_test",
            "--app-definition-id",
            "def_test",
            "--all-users",
            expected=1,
        )
        self.assertFalse(marker.exists())

    def test_invalid_declaration_and_symlinks_never_register(self):
        source = self.root / "invalid"
        shutil.copytree(ROOT / "examples/third-workflow", source)
        (source / "linked").symlink_to(ROOT / "src", target_is_directory=True)
        self.cli("publish", source, "--id", "invalid", "--name", "invalid", expected=1)
        (source / "linked").unlink()
        (source / "rebeca.yaml").write_text("schema_version: 99")
        self.cli("publish", source, "--id", "invalid", "--name", "invalid", expected=1)
        self.assertEqual(self.router.registry.db.execute("SELECT * FROM revisions").fetchall(), [])
