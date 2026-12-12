"""Canvas history projections over real local services and synthetic provider fixtures."""

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import test_deployments as fixtures
from rebeca.dispatch import DispatchQueue
from rebeca.execution import ExecutionService
from rebeca.panel import create_app
from rebeca.sessions import Sessions
from rebeca.authoring_api import AuthoringWorkspace, reference
from rebeca.releases import ReleaseStore


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.f = fixtures.DeploymentTests("test_shared_catalog_and_selection_execute_no_python")
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.f.activate()
        self.f.pipeline.accept(self.f.event("created"), {})
        self.f.drain()
        self.f.select()
        self.root = self.f.root
        self.scope = self.f.pipeline.scope(self.f.event("created"))

    def navigate_and_run(self):
        f = self.f
        f.pipeline.accept(f.event("navigate", button="fill-open"), {})
        f.drain()
        event = f.event("compute", button="fill-run")
        inputs = {"fill-plate": "plate-fixture", "fill-mode": "Full plate"}
        f.pipeline.accept(event, inputs)
        f.drain()
        return event, inputs

    def test_navigation_is_activity_and_replay_restart_keep_one_run_in_one_session(self):
        event, inputs = self.navigate_and_run()
        before = Sessions(self.root).list()
        session = before["sessions"][0]
        self.assertEqual(before["counts"], {"sessions": 1, "runs": 1, "attention": 0})
        self.assertEqual(
            (session["project_name"], session["connection_name"]), ("Lab", "Development")
        )
        self.assertEqual(session["release_id"], self.f.release)
        self.assertEqual(session["status"], "idle")
        self.assertEqual(session["activity_count"], 4)
        self.assertIsNotNone(session["first_activity"])
        timeline = Sessions(self.root).read(self.scope)["activity"]
        self.assertEqual(
            [e["kind"] for e in timeline], ["created", "selection", "navigation", "run"]
        )
        self.assertEqual(timeline[-1]["action"], "fill-review")
        self.assertTrue(all(d["status"] == "delivered" for e in timeline for d in e["deliveries"]))
        self.f.pipeline.accept(event, inputs)
        self.f.drain()
        self.assertEqual(Sessions(self.root).list(), before)
        with patch(
            "rebeca.sessions.load", side_effect=AssertionError("New receipts need no source")
        ):
            self.assertEqual(Sessions(self.root).list(), before)
        queue = DispatchQueue(self.root)
        queue.close()
        self.assertEqual(Sessions(self.root).list(), before)
        self.assertEqual(len(self.f.fake.calls), 1)
        other = Sessions(self.root).other()
        self.assertEqual(other["total"], 5)  # Fixture events are separate from live sessions.
        self.assertTrue(all(e["source"] == "fixture" for e in other["executions"]))
        detail = Sessions(self.root).run(timeline[-1]["execution_id"])
        self.assertEqual(detail["source"], "canvas")
        self.assertEqual(detail["session_id"], self.scope)
        self.assertEqual(detail["inputs"]["fill-plate"], "plate-fixture")
        self.assertIn("summary", detail["result"]["state"])
        fixture = Sessions(self.root).run(other["executions"][0]["id"])
        self.assertEqual(fixture["source"], "fixture")
        self.assertIsNone(fixture["session_id"])

    def test_same_canvas_id_in_another_partition_never_merges_history_or_details(self):
        f = self.f
        event = f.event("foreign")
        foreign_scope = "another-trusted-installation-scope"
        f.queue.enqueue(
            "another-partition",
            foreign_scope,
            event.event_id,
            {
                "event": {
                    **event.__dict__,
                    "tenant_id": "ten_other",
                    "installation_id": "app_other",
                },
                "release_id": None,
                "action": None,
                "inputs": {"secret": "not-in-timeline"},
            },
            {},
        )
        sessions = Sessions(self.root).list()["sessions"]
        self.assertEqual(len(sessions), 2)
        self.assertEqual({s["canvas_id"] for s in sessions}, {"cnvs_one"})
        self.assertEqual(len(Sessions(self.root).read(self.scope)["activity"]), 2)
        foreign = Sessions(self.root).read(foreign_scope)
        self.assertEqual(len(foreign["activity"]), 1)
        self.assertIsNone(foreign["project_id"])
        self.assertNotIn("not-in-timeline", json.dumps(foreign))

    def test_stale_page_click_without_execution_does_not_inflate_run_counts(self):
        f = self.f
        f.pipeline.accept(f.event("navigate", button="fill-open"), {})
        f.drain()
        inputs = {"fill-plate": "plate-fixture", "fill-mode": "Full plate"}
        f.pipeline.accept(f.event("first", button="fill-run"), inputs)
        f.pipeline.accept(f.event("stale", button="fill-run"), inputs)
        f.drain()
        detail = Sessions(self.root).read(self.scope)
        self.assertEqual(detail["run_count"], 1)
        self.assertEqual(detail["activity"][-1]["kind"], "interaction")
        self.assertIsNone(detail["activity"][-1]["execution_id"])
        self.assertEqual(len(f.fake.calls), 1)

    def test_attention_from_failed_delivery_and_interrupted_execution_are_distinct(self):
        self.navigate_and_run()
        with self.f.queue.db:
            self.f.queue.db.execute(
                "UPDATE deliveries SET status='failed' WHERE id=(SELECT MAX(id) FROM deliveries)"
            )
        summary = Sessions(self.root).list()["sessions"][0]
        self.assertEqual(summary["status"], "needs_attention")
        self.assertEqual(summary["failed_count"], 0)
        with self.f.queue.db:
            self.f.queue.db.execute("UPDATE deliveries SET status='delivered'")
        self.f.pipeline.accept(self.f.event("home", button="result-home"), {})
        self.f.drain()
        self.f.pipeline.accept(self.f.event("open-again", button="fill-open"), {})
        self.f.drain()
        self.f.fake.action_error = "Synthetic action failed"
        self.f.pipeline.accept(
            self.f.event("failure", button="fill-run"),
            {"fill-plate": "plate-fixture", "fill-mode": "Full plate"},
        )
        self.f.drain()
        summary = Sessions(self.root).list()["sessions"][0]
        self.assertEqual(summary["run_count"], 2)
        self.assertEqual(summary["failed_count"], 1)
        self.assertEqual(summary["status"], "needs_attention")
        event = Sessions(self.root).read(self.scope)["activity"][-1]
        detail = Sessions(self.root).run(event["execution_id"])
        self.assertEqual(detail["status"], "interrupted")
        self.assertEqual(detail["result"]["logs"], "logged before failing")
        self.assertIn("Synthetic action failed", detail["error"])
        self.assertIsNotNone(detail["inputs"])

    def test_list_and_timeline_pagination_do_not_truncate_history_at_100_receipts(self):
        f = self.f
        for i in range(105):
            event = f.event(f"open-{i}")
            f.pipeline.accept(event, {})
        for i in range(55):
            f.pipeline.accept(f.event(f"new-{i}", canvas=f"cnvs_extra_{i}"), {})
        reader = Sessions(self.root)
        first = reader.list(limit=25)
        self.assertEqual(first["total"], 56)
        self.assertEqual(len(first["sessions"]), 25)
        self.assertFalse(
            {s["id"] for s in first["sessions"]}
            & {s["id"] for s in reader.list(offset=25, limit=25)["sessions"]}
        )
        page = reader.read(self.scope, offset=100, limit=10)
        self.assertEqual(page["total"], 107)
        self.assertEqual(len(page["activity"]), 7)
        self.assertEqual(reader.list(query="cnvs_extra_54")["total"], 1)
        self.assertEqual(reader.list(status="needs_attention")["total"], 0)

    def test_legacy_classification_uses_pinned_static_source_and_missing_source_stays_unknown(self):
        self.navigate_and_run()
        with self.f.execution.db:
            self.f.execution.db.execute("UPDATE executions SET action=NULL,activity_kind=NULL")
        with self.f.queue.db:
            self.f.queue.db.execute("UPDATE dispatch_jobs SET created=NULL,updated=NULL")
            self.f.queue.db.execute("UPDATE deliveries SET created=NULL,updated=NULL")
        summary = Sessions(self.root).list()["sessions"][0]
        self.assertEqual(summary["run_count"], 1)
        self.assertEqual(summary["unclassified_count"], 0)
        timeline = Sessions(self.root).read(self.scope)["activity"]
        self.assertIsNone(timeline[0]["created"])
        self.assertEqual(timeline[2]["kind"], "navigation")
        (self.root / "releases" / (self.f.release + ".json")).unlink()
        summary = Sessions(self.root).list()["sessions"][0]
        self.assertEqual(summary["run_count"], 1)  # Provider receipt establishes compute.
        self.assertEqual(summary["unclassified_count"], 1)

    def test_private_browser_routes_redact_detail_and_do_not_initialize_providers(self):
        self.navigate_and_run()
        timeline = Sessions(self.root).read(self.scope)["activity"]
        execution_id = timeline[-1]["execution_id"]
        with self.f.execution.db:
            row = self.f.execution.db.execute(
                "SELECT result FROM executions WHERE id=?", (execution_id,)
            ).fetchone()
            result = json.loads(row[0])
            result["state"]["nested"] = {"client_secret": "must-not-show"}
            self.f.execution.db.execute(
                "UPDATE executions SET result=? WHERE id=?", (json.dumps(result), execution_id)
            )
            row = self.f.execution.db.execute(
                "SELECT result FROM execution_completion WHERE id=?", (execution_id,)
            ).fetchone()
            result = json.loads(row[0])
            result["_ui"]["inputs"]["api_key"] = "must-not-show-either"
            self.f.execution.db.execute(
                "UPDATE execution_completion SET result=? WHERE id=?",
                (json.dumps(result), execution_id),
            )
        origin = "http://127.0.0.1:8769"
        with patch(
            "rebeca.compute_worker.ComputeWorker.start",
            side_effect=AssertionError("Read allocated worker"),
        ):
            client = TestClient(
                create_app(self.root, origin=origin, external_worker=True), base_url=origin
            )
            self.addCleanup(client.close)
            for route in (
                "/operations/sessions",
                f"/operations/sessions/{self.scope}",
                "/operations/executions",
                f"/operations/runs/{execution_id}",
            ):
                self.assertEqual(client.get(route).status_code, 401)
            home = client.get("/")
            self.assertIn('data-view="sessions"', home.text)
            self.assertNotIn('data-view="runs"', home.text)
            self.assertEqual(client.get("/assets/sessions.js").status_code, 200)
            self.assertEqual(client.get("/operations/sessions").json()["total"], 1)
            detail = client.get(f"/operations/runs/{execution_id}")
            self.assertEqual(detail.status_code, 200, detail.text)
            self.assertNotIn("must-not-show", detail.text)
            self.assertEqual(detail.json()["inputs"]["api_key"], "[redacted]")
            self.assertNotIn(
                "inputs", json.dumps(client.get(f"/operations/sessions/{self.scope}").json())
            )
            self.assertEqual(client.get("/operations/sessions/missing").status_code, 404)
            self.assertEqual(client.get("/operations/sessions?limit=101").status_code, 422)
            self.assertEqual(client.get("/operations/sessions?offset=-1").status_code, 422)
            self.assertEqual(
                client.get(
                    "/operations/sessions", headers={"Origin": "https://foreign.invalid"}
                ).status_code,
                403,
            )


class EmptyAndHistoricalSessionTests(unittest.TestCase):
    def test_historical_classification_never_imports_application_python(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            marker = root / "must-not-import"
            files = {
                **reference()["example_files"],
                "actions.py": f"from pathlib import Path\nPath({str(marker)!r}).touch()\ndef greet(ctx): return {{}}\n",
            }
            authoring = AuthoringWorkspace(root)
            authoring.call("create", "hello", name="Hello", files=files)
            revision = authoring.call("publish", "hello", expected_version=1)["revision"]
            release = ReleaseStore(root).save({"protocol": 1, "source_revision": revision})
            queue = DispatchQueue(root)
            self.addCleanup(queue.close)
            queue.bind("scope", release)
            queue.enqueue(
                "partition",
                "scope",
                "event",
                {
                    "event": {
                        "event_id": "event",
                        "canvas_id": "cnvs_fixture",
                        "kind": "interaction",
                    },
                    "release_id": release,
                    "action": "greet",
                    "inputs": {},
                },
                {},
            )
            self.assertEqual(Sessions(root).list()["counts"]["runs"], 1)
            self.assertFalse(marker.exists())

    def test_additive_timestamp_migration_keeps_unknown_history_and_replay_creation_time(self):
        with tempfile.TemporaryDirectory() as directory:
            queue = DispatchQueue(directory, clock=lambda: 10)
            payload = {
                "event": {"event_id": "old", "canvas_id": "cnvs_fixture", "kind": "created"},
                "action": None,
            }
            old = queue.enqueue("partition", "scope", "old", payload, {})
            for table in ("dispatch_jobs", "deliveries"):
                for column in ("created", "updated"):
                    queue.db.execute(f"ALTER TABLE {table} DROP COLUMN {column}")
            queue.db.commit()
            queue.close()
            self.assertIsNone(Sessions(directory).read("scope")["first_activity"])
            queue = DispatchQueue(directory, clock=lambda: 100)
            self.addCleanup(queue.close)
            self.assertIsNone(
                queue.db.execute("SELECT created FROM dispatch_jobs WHERE id=?", (old,)).fetchone()[
                    0
                ]
            )
            new_payload = {**payload, "event": {**payload["event"], "event_id": "new"}}
            new = queue.enqueue("partition", "scope", "new", new_payload, {})
            queue.clock = lambda: 200
            queue.enqueue("partition", "scope", "new", new_payload, {})
            self.assertEqual(
                queue.db.execute(
                    "SELECT created,updated FROM dispatch_jobs WHERE id=?", (new,)
                ).fetchone()[:],
                (100, 100),
            )

    def test_empty_inspection_creates_no_workspace_or_database(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "missing"
            reader = Sessions(root)
            self.assertEqual(reader.list()["total"], 0)
            self.assertEqual(reader.other()["total"], 0)
            self.assertFalse(root.exists())

    def test_old_schema_stays_read_only_and_direct_execution_remains_inspectable(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with sqlite3.connect(root / "executions.sqlite3") as db:
                db.execute(
                    "CREATE TABLE executions (id TEXT, binding_id TEXT, event_id TEXT, status TEXT, elapsed REAL, created REAL, error TEXT, result TEXT)"
                )
                db.execute(
                    "INSERT INTO executions VALUES ('old','cli-binding','event','succeeded',0.1,10,NULL,'{}')"
                )
            with patch.object(
                ExecutionService, "__init__", side_effect=AssertionError("Must remain read-only")
            ):
                self.assertEqual(Sessions(root).list()["total"], 0)
                self.assertEqual(Sessions(root).other()["executions"][0]["source"], "other")
                self.assertEqual(Sessions(root).run("old")["source"], "other")
            with sqlite3.connect(root / "executions.sqlite3") as db:
                self.assertNotIn(
                    "activity_kind", {r[1] for r in db.execute("PRAGMA table_info(executions)")}
                )
            self.assertEqual({p.name for p in root.iterdir()}, {"executions.sqlite3"})


if __name__ == "__main__":
    unittest.main()
