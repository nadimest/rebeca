import base64
import json
import shutil
import tempfile
import time
import unittest
from dataclasses import replace
from pathlib import Path

import yaml
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec

from rebeca.model import DefinitionError
from rebeca.processor import Processor
from rebeca.webhooks import CanvasEvent, WebhookError
from rebeca.workflows import OPEN, SELECTOR, WorkflowRouter
import test_pipeline

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "examples/shared-launcher/catalog.yaml"


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        from rebeca.webhooks import Installation

        self.installation = Installation(
            "ten_one",
            "app_one",
            "appdef_one",
            "https://example.com",
            frozenset({"rebeca_workflows"}),
        )
        self.router = WorkflowRouter(CATALOG, self.installation, self.root / "router")
        self.addCleanup(lambda: self.router.close() if not self.router.owner.closed else None)

    def event(self, canvas="cnvs_one", user="ent_user"):
        return CanvasEvent(
            "evt_one",
            "interaction",
            "ten_one",
            "app_one",
            "rebeca_workflows",
            canvas,
            None,
            OPEN,
            user,
        )

    def test_two_canvases_bind_different_workflows_and_survive_reopen(self):
        first, second = self.event(), self.event("cnvs_two")
        launcher = self.router.for_event(first)
        self.assertEqual(
            launcher.spec["canvas"]["components"][1]["options"], ["Hello counter", "Plate analysis"]
        )
        one = launcher.dispatch(first.interaction({SELECTOR: "Hello counter"}))
        two = self.router.for_event(second).dispatch(
            second.interaction({SELECTOR: "Plate analysis"})
        )
        self.assertIn("greet-button", [b["id"] for b in one["canvas"]["blocks"]])
        self.assertIn("run", [b["id"] for b in two["canvas"]["blocks"]])
        self.router.close()
        self.router = WorkflowRouter(CATALOG, self.installation, self.root / "router")
        self.assertEqual(self.router.binding(first)["workflow_id"], "hello")
        self.assertEqual(self.router.binding(second)["workflow_id"], "analysis")
        runtime = self.router.for_event(first)
        result = runtime.dispatch(replace(first, button_id="greet-button").interaction({}))
        self.assertIn("Click 1", result["canvas"]["blocks"][0]["value"])
        self.assertEqual(self.router.for_event(first).initial_canvas(), result["canvas"])

    def test_rejects_forged_scope_unknown_workflow_and_rebinding(self):
        event = self.event()
        for fields in (
            {"tenant_id": "ten_other"},
            {"installation_id": "app_other"},
            {"feature_id": "other"},
        ):
            with self.subTest(fields=fields), self.assertRaises(WebhookError):
                self.router.for_event(replace(event, **fields))
        with self.assertRaises(WebhookError):
            self.router.select(event, "foreign-workflow")
        with self.assertRaises(WebhookError):
            self.router.for_event(event).dispatch(event.interaction({SELECTOR: "foreign-workflow"}))
        self.router.select(event, "hello")
        with self.assertRaises(WebhookError):
            self.router.select(event, "analysis")
        deployment = self.router.catalog["hello"]
        self.router.registry.deploy(
            "ten_one", "app_one", "appdef_one", "hello", deployment["revision"], ["ent_other"]
        )
        with self.assertRaises(WebhookError):
            self.router.for_event(event)

    def test_publishing_does_not_execute_actions_and_existing_binding_pins_source(self):
        source = self.root / "source"
        shutil.copytree(ROOT / "examples/hello-canvas", source)
        catalog = self.root / "catalog.yaml"
        catalog.write_text(
            yaml.safe_dump(
                {
                    "schema_version": 1,
                    "workflows": [
                        {
                            "id": "hello",
                            "name": "Hello",
                            "path": "source/rebeca.yaml",
                            "users": "*",
                            "configuration_version": "config-1",
                        }
                    ],
                }
            )
        )
        # Structural publication must not execute this top-level statement.
        (source / "actions.py").write_text(
            "raise RuntimeError('must not execute')\ndef greet(ctx): pass\n"
        )
        self.router.close()
        self.router = WorkflowRouter(catalog, self.installation, self.root / "router")
        event = self.event()
        self.router.select(event, "hello")
        original = self.router.binding(event)
        self.router.close()
        path = source / "rebeca.yaml"
        path.write_text(path.read_text().replace("Ready to run.", "New release."))
        self.router = WorkflowRouter(catalog, self.installation, self.root / "router")
        self.assertNotEqual(self.router.catalog["hello"]["revision"], original["revision"])
        self.assertEqual(self.router.binding(event), original)
        self.assertEqual(
            self.router.for_event(event).initial_canvas()["blocks"][0]["value"], "Ready to run."
        )
        self.router.select(self.event("cnvs_new"), "hello")
        self.assertEqual(
            self.router.for_event(self.event("cnvs_new")).initial_canvas()["blocks"][0]["value"],
            "New release.",
        )

    def test_tampered_snapshot_and_concurrent_owner_fail_closed(self):
        with self.assertRaises(DefinitionError):
            WorkflowRouter(CATALOG, self.installation, self.root / "router")
        event = self.event()
        self.router.select(event, "hello")
        revision = self.router.binding(event)["revision"]
        (self.router.revisions / revision / "actions.py").write_text(
            'raise RuntimeError("tampered")'
        )
        with self.assertRaises(DefinitionError):
            self.router.for_event(event)


class WorkflowPipelineTests(unittest.TestCase):
    start_server = test_pipeline.PipelineTests.start_server

    def setUp(self):
        test_pipeline.PipelineTests.setUp(self)
        self.router = WorkflowRouter(CATALOG, self.installation, Path(self.temp.name) / "router")
        self.addCleanup(lambda: self.router.close())
        self.processor = Processor(self.inbox, self.router, self.client, self.installation)
        self.sequence = 0

    def send(self, canvas, kind="interaction", button=OPEN, inputs=None):
        self.sequence += 1
        payload = json.loads((ROOT / f"tests/fixtures/benchling/{kind}.json").read_text())
        payload["baseURL"] = self.installation.base_url
        payload["message"].update(canvasId=canvas, userId="ent_synthetic")
        if kind == "interaction":
            payload["message"]["buttonId"] = button
        body = json.dumps(payload).encode()
        identifier = f"evt_route_{self.sequence}"
        timestamp = str(int(time.time()))
        signature = base64.b64encode(
            self.private.sign(
                identifier.encode() + b"." + timestamp.encode() + b"." + body,
                ec.ECDSA(hashes.SHA256()),
            )
        ).decode()
        self.canvas = {"blocks": [{"id": k, "value": v} for k, v in (inputs or {}).items()]}
        headers = {
            "Webhook-Id": identifier,
            "Webhook-Timestamp": timestamp,
            "Webhook-Signature": "v1bder," + signature,
        }
        receipt = self.ingress.accept(body, headers)["receipt"]
        self.processor.process_one()
        return receipt, body, headers

    def test_signed_ingress_selects_two_workflows_actions_and_replay(self):
        # Existing fixture uses feature 'hello'; both Canvases use that single feature.
        self.send("cnvs_one", "created")
        self.send("cnvs_two", "created")
        self.assertEqual(self.patches[0], self.patches[1])
        receipt, body, headers = self.send("cnvs_one", inputs={SELECTOR: "Hello counter"})
        self.assertEqual(self.inbox.inspect(receipt)["status"], "completed")
        self.assertIn("greet-button", [b["id"] for b in self.patches[-1]["blocks"]])
        self.send("cnvs_two", inputs={SELECTOR: "Plate analysis"})
        self.assertIn("run", [b["id"] for b in self.patches[-1]["blocks"]])
        self.send("cnvs_one", button="greet-button")
        self.assertIn("Click 1", self.patches[-1]["blocks"][0]["value"])
        receipt, body, headers = self.send(
            "cnvs_two", button="run", inputs={"plate": "plt_fake", "analysis": "Summary"}
        )
        self.assertEqual(self.inbox.inspect(receipt)["status"], "completed")
        self.assertIn("completed for plt_fake", self.patches[-1]["blocks"][-1]["value"])
        count = len(self.patches)
        self.ingress.accept(body, headers)
        self.assertFalse(self.processor.process_one())
        self.assertEqual(len(self.patches), count)

    def test_signed_hot_third_publication_and_action_revision_pinning(self):
        import contextlib
        import io
        from rebeca.cli import main

        state = self.router.state_dir
        source = Path(self.temp.name) / "third"
        shutil.copytree(ROOT / "examples/third-workflow", source)

        def publish_and_deploy():
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(
                    main(
                        [
                            "workflow",
                            "--state-dir",
                            str(state),
                            "publish",
                            str(source),
                            "--id",
                            "third",
                            "--name",
                            "Third",
                        ]
                    ),
                    0,
                )
            revision = json.loads(output.getvalue())["revision"]
            i = self.installation
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(
                    main(
                        [
                            "workflow",
                            "--state-dir",
                            str(state),
                            "deploy",
                            "third",
                            revision,
                            "--tenant-id",
                            i.tenant_id,
                            "--installation-id",
                            i.installation_id,
                            "--app-definition-id",
                            i.app_definition_id,
                            "--all-users",
                        ]
                    ),
                    0,
                )

        publish_and_deploy()
        receipt, _, _ = self.send("cnvs_old", inputs={SELECTOR: "Third"})
        self.assertEqual(self.inbox.inspect(receipt)["status"], "completed")
        action = source / "actions.py"
        action.write_text(action.read_text().replace("revision one", "revision two"))
        publish_and_deploy()
        self.send("cnvs_new", inputs={SELECTOR: "Third"})
        for canvas, expected in (("cnvs_old", "one"), ("cnvs_new", "two")):
            receipt, _, _ = self.send(canvas, button="run")
            self.assertEqual(self.inbox.inspect(receipt)["status"], "completed")
            self.assertEqual(
                self.patches[-1]["blocks"][0]["value"], f"Third workflow revision {expected}."
            )

    def test_selection_patch_retry_retains_binding_and_does_not_invoke_actions(self):
        self.fail_patch = True
        receipt, _, _ = self.send("cnvs_one", inputs={SELECTOR: "Hello counter"})
        self.assertEqual(self.inbox.inspect(receipt)["stage"], "patch")
        self.fail_patch = False
        self.clock += 2
        self.processor.process_one()
        self.assertEqual(self.inbox.inspect(receipt)["status"], "completed")
        self.assertEqual(self.patches[-1]["blocks"][0]["value"], "Ready to run.")
        self.send("cnvs_one", button="greet-button")
        self.assertIn("Click 1", self.patches[-1]["blocks"][0]["value"])
