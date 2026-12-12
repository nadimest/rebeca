"""Whole-journey authoring and bounded execution across persistent screen waits."""

import copy
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import yaml
from fastapi.testclient import TestClient

from rebeca.authoring import PublicationService, prepare_publication, validate_source
from rebeca.authoring_api import AuthoringFailure, AuthoringWorkspace, reference
from rebeca.benchling_dispatch import ReleasePipeline
from rebeca.dispatch import DispatchQueue
from rebeca.execution import ExecutionService
from rebeca.journeys import event_key, screen_key
from rebeca.http_api import create_app
from rebeca.model import load
from rebeca.releases import ReleaseStore, runtime_fingerprint
from rebeca.runtime import ActionError, LocalRuntime
from rebeca.webhooks import CanvasEvent, Installation
from test_application_flows import FixtureExecutor

ROOT = Path(__file__).resolve().parents[1]
FILES = {p.name: p.read_text() for p in (ROOT / "examples/workflow-tools").iterdir() if p.is_file()}


class WorkflowScreenTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.path = self.root / "source/rebeca.yaml"
        self.path.parent.mkdir()
        for name, value in FILES.items():
            (self.path.parent / name).write_text(value)

    def event(self, button, event="one", inputs=None):
        return {
            "event_id": event,
            "canvas_id": "canvas",
            "button_id": button,
            "inputs": inputs or {},
        }

    def release(self):
        publisher = PublicationService(self.root)
        try:
            revision = publisher.publish_project(self.path, "lab", "Lab")["revision"]
        finally:
            publisher.close()
        return ReleaseStore(self.root).save(
            {
                "protocol": 1,
                "source_revision": revision,
                "runtime": runtime_fingerprint(),
                "provider": "fixture",
            }
        )

    def test_source_ownership_static_compile_preview_and_publication_never_import_python(self):
        marker = self.root / "must-not-import"
        files = {
            **FILES,
            "actions.py": f"from pathlib import Path\nPath({str(marker)!r}).touch()\ndef summarize(ctx): return {{}}\n",
        }
        self.assertTrue(validate_source(files)["valid"])
        workspace = AuthoringWorkspace(self.root / "authoring")
        workspace.call("create", "tools", name="Tools", files=files)
        design = workspace.call("design", "tools")
        self.assertEqual(design["definition"], yaml.safe_load(files["rebeca.yaml"]))
        self.assertNotIn("canvas", design["definition"])
        self.assertNotIn("upgrade", design)
        preview = workspace.call("preview", "tools", page="fill-plate::configure")
        self.assertEqual(preview["canvas"]["blocks"][0]["type"], "SECTION")
        snapshot = prepare_publication(files)
        self.assertEqual(snapshot["files"]["rebeca.yaml"], files["rebeca.yaml"])
        self.assertFalse(marker.exists())
        self.assertIn(3, reference()["supported_schema_versions"])

    def test_new_starters_and_packaged_demo_use_owned_screens(self):
        for files in [reference()["example_files"], reference()["demo_files"]]:
            self.assertEqual(yaml.safe_load(files["rebeca.yaml"])["schema_version"], 3)
            self.assertTrue(validate_source(files)["valid"])
        self.assertEqual(reference()["demo_files"], FILES)

    def test_waits_do_not_execute_downstream_actions_and_inputs_are_screen_scoped(self):
        with (
            LocalRuntime(self.path) as runtime,
            patch(
                "rebeca.runtime.subprocess.run",
                side_effect=AssertionError("No worker while entering a screen"),
            ),
        ):
            self.assertEqual(runtime.snapshot("canvas")["page"], screen_key("tools", "home"))
            first = runtime.dispatch(self.event("fill-open"))
            self.assertEqual(first["page"], screen_key("fill-plate", "configure"))
            with self.assertRaises(ActionError):
                runtime.dispatch(self.event("hitpick-open", "stale"))
            with self.assertRaises(ActionError):
                runtime.dispatch(self.event("fill-run", "hidden", {"hitpick-plate": "hidden"}))

    def test_screen_resume_cycles_restart_replay_and_subflow_results(self):
        db = self.root / "runtime.sqlite3"
        run = self.event(
            "fill-run", "run", {"fill-plate": "fixture-plate", "fill-mode": "Full plate"}
        )
        with LocalRuntime(self.path, state_db=db) as runtime:
            runtime.dispatch(self.event("fill-open"))
            result = runtime.dispatch(run)
            self.assertEqual(result["page"], "fill-plate::review")
            self.assertEqual(result["state"]["reviews"], 1)
            self.assertIn("fixture-plate", result["canvas"]["blocks"][0]["value"])
            self.assertEqual(
                [s["node"] for s in result["trace"]],
                ["summarize", "compute", "return", "check", "review"],
            )
        with LocalRuntime(self.path, state_db=db) as runtime:
            self.assertEqual(runtime.snapshot("canvas")["page"], "fill-plate::review")
            self.assertTrue(runtime.dispatch(run)["duplicate"])
            runtime.dispatch(self.event("fill-revise", "revise"))
            self.assertEqual(runtime.snapshot("canvas")["page"], "fill-plate::configure")
            result = runtime.dispatch(self.event("fill-run", "rerun", {"fill-plate": ""}))
            self.assertEqual(result["page"], "fill-plate::invalid")
            runtime.dispatch(self.event("fill-retry", "retry"))
            runtime.dispatch(self.event("fill-back", "home"))
            runtime.dispatch(self.event("hitpick-open", "hitpick"))
            result = runtime.dispatch(
                self.event(
                    "hitpick-run", "other", {"hitpick-plate": "other", "hitpick-wells": ["B2"]}
                )
            )
            self.assertEqual(result["page"], "hitpick::review")
            self.assertEqual(result["state"]["reviews"], 3)

    def test_validation_rejects_unbounded_loops_cross_owner_edges_and_screen_subflows(self):
        original = yaml.safe_load(FILES["rebeca.yaml"])
        cases = []

        def case():
            value = copy.deepcopy(original)
            cases.append(value)
            return value

        case()["workflows"]["fill-plate"]["nodes"]["configure"]["components"][1]["next"] = (
            "hitpick::configure"
        )
        case()["workflows"]["fill-plate"]["nodes"]["summarize"]["next"] = "summarize"
        case()["workflows"]["fill-plate"]["start"] = "summarize"
        case()["workflows"]["fill-plate"]["nodes"]["extra"] = {
            "type": "screen",
            "components": [{"id": "extra", "type": "text", "text": "Unreachable"}],
        }
        case()["workflows"]["tools"]["nodes"]["fill"]["workflow"] = "missing"
        case()["workflows"]["fill-plate"]["nodes"]["summarize"]["flow"] = "hitpick"
        case()["subflows"]["summarize-plate"]["nodes"]["compute"] = {
            "type": "screen",
            "components": [],
        }
        case()["workflows"]["fill-plate"]["nodes"]["configure"]["components"][1]["flow"] = "shared"
        case()["workflows"]["fill-plate"]["nodes"]["review"]["components"][0]["id"] = (
            "hitpick-summary"
        )
        case()["initial_workflow"] = []
        case()["workflows"]["tools"]["nodes"]["fill"]["type"] = []
        case()["workflows"]["tools"]["nodes"]["home"]["components"] = {}
        nested = case()["workflows"]["tools"]["nodes"]["home"]["components"]
        nested.append({"id": "nested", "type": "section", "children": nested})
        for value in cases:
            with self.subTest(value=value):
                self.assertFalse(
                    validate_source({**FILES, "rebeca.yaml": yaml.safe_dump(value)})["valid"]
                )

    def test_authoring_roundtrip_keeps_python_expected_versions_and_rejects_invalid_graph(self):
        workspace = AuthoringWorkspace(self.root / "workspace")
        workspace.call("create", "lab", name="Lab", files=FILES)
        definition = workspace.call("design", "lab")["definition"]
        definition["workflows"]["fill-plate"]["nodes"]["review"]["name"] = "Confirm fill"
        workspace.call("design_update", "lab", expected_version=1, definition=definition)
        saved = workspace.call("read", "lab")
        self.assertEqual(saved["files"]["actions.py"], FILES["actions.py"])
        self.assertEqual(workspace.call("design", "lab")["definition"], definition)
        with self.assertRaises(AuthoringFailure) as stale:
            workspace.call("design_update", "lab", expected_version=1, definition=definition)
        self.assertEqual(stale.exception.code, "conflict")
        definition["workflows"]["fill-plate"]["nodes"]["review"]["components"][1]["next"] = (
            "missing"
        )
        with self.assertRaises(AuthoringFailure):
            workspace.call("design_update", "lab", expected_version=2, definition=definition)
        self.assertEqual(workspace.call("read", "lab"), saved)

    def test_http_authoring_preserves_owned_source_and_preview_names(self):
        with TestClient(
            create_app(self.root / "http", "x" * 32),
            base_url="http://127.0.0.1",
            headers={"Authorization": "Bearer " + "x" * 32},
        ) as client:
            created = client.post(
                "/v1/projects", json={"project_id": "lab", "name": "Lab", "files": FILES}
            )
            self.assertEqual(created.status_code, 201)
            design = client.get("/v1/projects/lab/design").json()
            self.assertEqual(design["definition"]["schema_version"], 3)
            self.assertNotIn("canvas", design["definition"])
            design["definition"]["workflows"]["fill-plate"]["nodes"]["review"]["name"] = (
                "Confirm fill"
            )
            response = client.put(
                "/v1/projects/lab/design",
                json={"expected_version": 1, "definition": design["definition"]},
            )
            self.assertEqual(response.status_code, 200)
            preview = client.get(
                "/v1/projects/lab/preview", params={"page": "fill-plate::review"}
            ).json()
            self.assertEqual(preview["page"], "fill-plate::review")
            self.assertEqual(
                preview["page_names"]["fill-plate::review"], "Fill plate / Confirm fill"
            )
            self.assertFalse(preview["executes_code"])
            self.assertEqual(
                client.get("/v1/projects/lab").json()["files"]["actions.py"], FILES["actions.py"]
            )

    def test_release_execution_recovery_and_fenced_page_position(self):
        release = self.release()
        executor = FixtureExecutor(self.root)
        service = ExecutionService(self.root, executor)
        self.addCleanup(service.close)
        opened = service.invoke(
            release, event_key("tools", "home", "fill-open"), "scope", "open", {}
        )
        self.assertEqual(opened["status"], "succeeded")
        self.assertEqual(executor.calls, [])
        operation = event_key("fill-plate", "configure", "fill-run")
        result = service.invoke(release, operation, "scope", "run", {"fill-plate": "fixture"})
        self.assertEqual(result["status"], "succeeded")
        self.assertEqual(result["result"]["page"], "fill-plate::review")
        self.assertEqual(len(executor.calls), 1)
        with service.db:
            service.db.execute(
                "UPDATE executions SET status='running',result=NULL WHERE id=?", (result["id"],)
            )
            service.db.execute(
                "UPDATE execution_bindings SET version=version-1,state='{}',page='fill-plate::configure',inputs='{}' WHERE id='scope'"
            )
        reopened = ExecutionService(self.root, executor)
        self.addCleanup(reopened.close)
        replay = reopened.invoke(release, operation, "scope", "run", {"fill-plate": "fixture"})
        self.assertEqual(replay["status"], "succeeded")
        self.assertEqual(reopened.binding("scope", load(self.path))["page"], "fill-plate::review")
        self.assertEqual(len(executor.calls), 1)

    def test_worker_cannot_jump_to_another_workflow_or_skip_the_screen_wait(self):
        release = self.release()
        executor = FixtureExecutor(self.root)
        service = ExecutionService(self.root, executor)
        self.addCleanup(service.close)
        operation = event_key("tools", "home", "fill-open")
        service.invoke(release, operation, "scope", "open", {})
        for destination in ["hitpick::review", "fill-plate::configure", None]:
            with self.subTest(destination=destination):
                scope = "scope-" + str(destination)
                service.invoke(release, operation, scope, "open", {})
                with patch.object(
                    executor,
                    "execute",
                    return_value={
                        "result": {
                            "updates": {},
                            "state": {"bad": True},
                            "page": destination,
                            "trace": [],
                            "logs": "",
                        },
                        "elapsed_seconds": 0,
                    },
                ):
                    failed = service.invoke(
                        release,
                        event_key("fill-plate", "configure", "fill-run"),
                        scope,
                        "run",
                        {"fill-plate": "fixture"},
                    )
                self.assertEqual(failed["status"], "interrupted")
                self.assertEqual(
                    service.binding(scope, load(self.path))["page"], "fill-plate::configure"
                )
                self.assertEqual(service.binding(scope, load(self.path))["state"], {})
        with LocalRuntime(self.path) as runtime:
            runtime.dispatch(self.event("fill-open"))
            with patch.object(
                runtime,
                "_execute",
                return_value={"updates": {}, "state": {"bad": True}, "page": "hitpick::review"},
            ):
                with self.assertRaises(ActionError):
                    runtime.dispatch(self.event("fill-run", "bad", {"fill-plate": "fixture"}))
            self.assertEqual(runtime.snapshot("canvas")["state"], {})

    def test_detached_delivery_replay_and_stale_buttons_across_workflows(self):
        release = self.release()
        executor = FixtureExecutor(self.root)
        service = ExecutionService(self.root, executor)
        queue = DispatchQueue(self.root)
        self.addCleanup(service.close)
        self.addCleanup(queue.close)

        class Client:
            base_url = "https://fixture.benchling.com"

            def patch(self, canvas_id, canvas):
                self.last = canvas

        client = Client()
        installation = Installation(
            "tenant", "installation", "definition", client.base_url, ["feature"]
        )
        pipeline = ReleasePipeline(queue, service, client, installation, release, "*")
        event = CanvasEvent(
            "open",
            "interaction",
            "tenant",
            "installation",
            "feature",
            "canvas",
            None,
            "fill-open",
            "user",
        )
        pipeline.accept(event, {})
        pipeline.accept(replace(event, event_id="stale", button_id="hitpick-open"), {})
        for _ in range(12):
            pipeline.deliver_one()
            pipeline.work_one()
        self.assertEqual(
            service.binding(pipeline.scope(event), load(self.path))["page"], "fill-plate::configure"
        )
        self.assertEqual(executor.calls, [])
        pipeline.accept(event, {})
        self.assertEqual(queue.db.execute("SELECT count(*) FROM dispatch_jobs").fetchone()[0], 2)
        run = replace(event, event_id="run", button_id="fill-run")
        pipeline.accept(run, {"fill-plate": "fixture"})
        pipeline.deliver_one()
        with patch.object(queue, "complete", side_effect=RuntimeError("process stopped")):
            with self.assertRaises(RuntimeError):
                pipeline.work_one()
        with queue.db:
            queue.db.execute("UPDATE dispatch_jobs SET status='queued' WHERE status='processing'")
        pipeline.work_one()
        pipeline.deliver_one()
        self.assertEqual(len(executor.calls), 1)
        self.assertIn("fixture", client.last["blocks"][0]["value"])
