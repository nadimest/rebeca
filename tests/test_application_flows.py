"""Application contract, real worker protocol and durable release routing fixtures.

The subprocess executor below runs trusted fixtures; it is not a Modal/live proof.
"""

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import yaml

from rebeca.authoring import PublicationService, prepare_publication, validate_source
from rebeca.benchling import render
from rebeca.benchling_dispatch import ReleasePipeline
from rebeca.dispatch import DispatchQueue
from rebeca.execution import ExecutionService
from rebeca.flows import equal_json
from rebeca.model import load
from rebeca.releases import ReleaseStore, runtime_fingerprint
from rebeca.runtime import ActionError, LocalRuntime
from rebeca.webhooks import CanvasEvent, Installation

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples/lab-tools"
FILES = {p.name: p.read_text() for p in EXAMPLE.iterdir() if p.is_file()}


class FixtureExecutor:
    def __init__(self, state_dir):
        self.root, self.calls = Path(state_dir), []

    def execute(self, release, request, started):
        self.calls.append(copy.deepcopy(request))
        started("fixture-worker")
        request = {**request, "project": str(self.root / "revisions" / release["source_revision"])}
        completed = subprocess.run(
            [sys.executable, "-I", str(ROOT / "src/rebeca/worker.py")],
            input=json.dumps(request),
            text=True,
            capture_output=True,
            check=True,
        )
        return {"result": json.loads(completed.stdout), "elapsed_seconds": 0.01}


class ApplicationFlowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.path = self.root / "source/rebeca.yaml"
        self.path.parent.mkdir()
        for name, text in FILES.items():
            (self.path.parent / name).write_text(text)

    def event(self, button, event="one", inputs=None):
        return {
            "event_id": event,
            "canvas_id": "canvas",
            "button_id": button,
            "inputs": inputs or {},
        }

    def test_static_design_never_imports_python_and_renders_rich_documented_blocks(self):
        marker = self.root / "must-not-run"
        files = {
            **FILES,
            "actions.py": f"from pathlib import Path\nPath({str(marker)!r}).touch()\ndef summarize(ctx): return {{}}",
        }
        self.assertTrue(validate_source(files)["valid"])
        self.assertFalse(marker.exists())
        snapshot = prepare_publication({**files, "notes.txt": "Exact Git bytes\r\nSecond line\r\n"})
        self.assertEqual(snapshot["files"]["notes.txt"], "Exact Git bytes\r\nSecond line\r\n")
        publisher = PublicationService(self.root / "publication")
        try:
            before = publisher.publish_project(self.path, "lab", "Lab")["revision"]
            (self.path.parent / "rebeca.editor.json").write_text('{"old": "layout"}')
            after = publisher.publish_project(self.path, "lab", "Lab")["revision"]
            self.assertEqual(before, after)
            self.assertFalse(
                (self.root / "publication/revisions" / after / "rebeca.editor.json").exists()
            )
        finally:
            publisher.close()
        spec = load(self.path)
        self.assertEqual(render(spec, page="fill")["blocks"][0]["type"], "SECTION")
        self.assertEqual(
            render(spec, page="hitpick")["blocks"][1]["type"], "SELECTOR_INPUT_MULTIVALUE"
        )
        spec["canvas"]["pages"]["home"]["components"].append(
            {"id": "chip", "type": "chip", "value": "ent_test", "bind": "record"}
        )
        self.assertEqual(
            render(spec, state={"record": "ent_result"})["blocks"][-1]["value"], "ent_result"
        )

    def test_rich_references_and_upload_constraints_are_documented_payloads(self):
        self.assertFalse(equal_json({"value": [True]}, {"value": [1]}))
        self.assertTrue(equal_json([1, 2.0], [1.0, 2]))
        spec = yaml.safe_load(FILES["rebeca.yaml"])
        components = spec["canvas"]["pages"]["home"]["components"]
        components.extend(
            [
                {
                    "id": "dropdown",
                    "type": "dropdown_multi",
                    "label": "Choices",
                    "dropdown_id": "sfs_fixture",
                },
                {
                    "id": "upload",
                    "type": "file_upload",
                    "label": "CSV",
                    "file_types": [".csv"],
                    "max_files": 2,
                },
                {
                    "id": "table",
                    "type": "table",
                    "name": "Results",
                    "data_frame_id": "dset_fixture",
                },
            ]
        )
        files = {**FILES, "rebeca.yaml": yaml.safe_dump(spec)}
        self.assertTrue(validate_source(files)["valid"])
        payload = render(spec)["blocks"]
        self.assertEqual(payload[-3]["type"], "DROPDOWN_MULTIVALUE")
        self.assertEqual(payload[-2]["maxFiles"], 2)
        self.assertEqual(
            payload[-1]["source"], {"type": "DATA_FRAME", "dataFrameId": "dset_fixture"}
        )
        components[-2]["max_files"] = 11
        self.assertFalse(validate_source({**FILES, "rebeca.yaml": yaml.safe_dump(spec)})["valid"])

    def test_dangling_cycles_recursion_contracts_and_malformed_nodes_fail_statically(self):
        base = yaml.safe_load(FILES["rebeca.yaml"])
        cases = []
        spec = copy.deepcopy(base)
        spec["flows"]["open-fill"]["nodes"]["show"]["page"] = "missing"
        cases.append(spec)
        spec = copy.deepcopy(base)
        spec["flows"]["summarize-plate"]["nodes"]["compute"]["next"] = "compute"
        cases.append(spec)
        spec = copy.deepcopy(base)
        spec["flows"]["fill-review"]["nodes"]["summarize"]["inputs"] = {}
        cases.append(spec)
        spec = copy.deepcopy(base)
        spec["flows"]["fill-review"]["nodes"]["summarize"]["flow"] = "fill-review"
        cases.append(spec)
        spec = copy.deepcopy(base)
        spec["flows"]["fill-review"]["nodes"]["check"]["value"] = {"python": "eval('bad')"}
        cases.append(spec)
        spec = copy.deepcopy(base)
        spec["flows"]["open-fill"]["nodes"]["show"]["type"] = []
        cases.append(spec)
        spec = copy.deepcopy(base)
        spec["canvas"]["initial_page"] = []
        cases.append(spec)
        spec = copy.deepcopy(base)
        spec["flows"]["summarize-plate"]["nodes"]["return"]["outputs"] = {}
        cases.append(spec)
        for spec in cases:
            with self.subTest(spec=spec):
                self.assertFalse(
                    validate_source({**FILES, "rebeca.yaml": yaml.safe_dump(spec)})["valid"]
                )

    def test_navigation_does_not_start_worker_or_import_actions(self):
        with (
            LocalRuntime(self.path) as runtime,
            patch(
                "rebeca.runtime.subprocess.run",
                side_effect=AssertionError("No worker for navigation"),
            ),
        ):
            self.assertEqual(runtime.dispatch(self.event("fill-open"))["page"], "fill")

    def test_subflows_branches_saved_inputs_restart_replay_and_stale_buttons(self):
        state_db = self.root / "local.sqlite3"
        with LocalRuntime(self.path, state_db=state_db) as runtime:
            runtime.dispatch(self.event("fill-open"))
            event = self.event(
                "fill-run", "run", {"fill-plate": "plate-fixture", "fill-mode": "Full plate"}
            )
            first = runtime.dispatch(event)
            self.assertEqual(first["page"], "results")
            self.assertEqual(first["state"]["reviews"], 1)
            self.assertEqual(
                first["canvas"]["blocks"][0]["value"], "Fill plate: plate-fixture (simulation)"
            )
            self.assertEqual(len(first["trace"]), 5)
        with LocalRuntime(self.path, state_db=state_db) as runtime:
            self.assertEqual(runtime.snapshot("canvas")["page"], "results")
            self.assertTrue(runtime.dispatch(event)["duplicate"])
            with self.assertRaises(ActionError):
                runtime.dispatch(self.event("fill-run", "stale"))
            runtime.dispatch(self.event("result-home", "home"))
            runtime.dispatch(self.event("hitpick-open", "hitpick"))
            invalid = runtime.dispatch(
                self.event("hitpick-run", "invalid", {"hitpick-plate": "", "hitpick-wells": ["A1"]})
            )
            self.assertEqual(invalid["page"], "invalid")
            self.assertEqual(invalid["state"]["reviews"], 2)
            self.assertEqual(runtime.snapshot("canvas")["inputs"]["fill-plate"], "plate-fixture")

    def test_multivalue_inputs_and_hidden_page_inputs_are_rejected(self):
        with LocalRuntime(self.path) as runtime:
            with self.assertRaises(ActionError):
                runtime.dispatch(self.event("fill-open", inputs={"fill-plate": "hidden"}))
            runtime.dispatch(self.event("hitpick-open", "open"))
            for bad in ("A1", ["unknown"], [123]):
                with self.assertRaises(ActionError):
                    runtime.dispatch(self.event("hitpick-run", "bad", {"hitpick-wells": bad}))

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

    def test_release_worker_protocol_commits_navigation_state_and_recovers_saved_completion(self):
        release = self.release()
        executor = FixtureExecutor(self.root)
        service = ExecutionService(self.root, executor)
        self.addCleanup(service.close)
        self.assertEqual(
            service.invoke(release, "open-fill", "scope", "open", {})["status"], "succeeded"
        )
        self.assertEqual(executor.calls, [])
        result = service.invoke(
            release,
            "fill-review",
            "scope",
            "run",
            {"fill-plate": "plate-fixture", "fill-mode": "Full plate"},
        )
        self.assertEqual(result["status"], "succeeded")
        self.assertEqual(result["result"]["page"], "results")
        self.assertNotIn("_ui", result["result"])
        self.assertEqual(len(executor.calls), 1)
        again = ExecutionService(self.root, executor)
        self.addCleanup(again.close)
        self.assertEqual(again.binding("scope", load(self.path))["page"], "results")
        self.assertEqual(
            again.invoke(
                release,
                "fill-review",
                "scope",
                "run",
                {"fill-plate": "plate-fixture", "fill-mode": "Full plate"},
            ),
            result,
        )
        self.assertEqual(len(executor.calls), 1)
        # A process can stop after saved output and before page/state commit.
        with service.db:
            service.db.execute(
                "UPDATE executions SET status='running',result=NULL WHERE id=?", (result["id"],)
            )
            service.db.execute(
                "UPDATE execution_bindings SET version=version-1,state='{}',page='fill',inputs='{}' WHERE id='scope'"
            )
        replay = again.invoke(
            release,
            "fill-review",
            "scope",
            "run",
            {"fill-plate": "plate-fixture", "fill-mode": "Full plate"},
        )
        self.assertEqual(replay["status"], "succeeded")
        self.assertEqual(again.binding("scope", load(self.path))["page"], "results")
        self.assertEqual(len(executor.calls), 1)

    def test_invalid_flow_output_never_changes_page_or_state(self):
        release = self.release()
        executor = FixtureExecutor(self.root)
        service = ExecutionService(self.root, executor)
        self.addCleanup(service.close)
        service.invoke(release, "open-fill", "scope", "open", {})
        with patch.object(
            executor,
            "execute",
            return_value={
                "result": {
                    "updates": {},
                    "state": {"bad": True},
                    "page": "missing",
                    "trace": [],
                    "logs": "",
                },
                "elapsed_seconds": 0,
            },
        ):
            result = service.invoke(release, "fill-review", "scope", "run", {"fill-plate": "plate"})
        self.assertEqual(result["status"], "interrupted")
        self.assertEqual(service.binding("scope", load(self.path))["page"], "fill")
        self.assertEqual(service.binding("scope", load(self.path))["state"], {})

    def test_detached_navigation_replay_stale_queued_events_and_revision_pins(self):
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
        self.assertEqual(service.binding(pipeline.scope(event), load(self.path))["page"], "fill")
        self.assertEqual(executor.calls, [])
        self.assertEqual(
            queue.db.execute(
                "SELECT count(*) FROM dispatch_jobs WHERE status='completed'"
            ).fetchone()[0],
            2,
        )
        pipeline.accept(event, {})  # Replay after navigation must stay idempotent.
        self.assertEqual(queue.db.execute("SELECT count(*) FROM dispatch_jobs").fetchone()[0], 2)
        # Force a worker retry after execution completed but before dispatch completion.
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
        self.assertEqual(client.last["blocks"][0]["value"], "Fill plate: fixture (simulation)")
