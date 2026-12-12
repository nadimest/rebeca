"""Local durable invocation records, deduplication and per-binding state commits.

This coordinates one workspace. It is not a hosted queue or distributed scheduler.
"""

import copy
import asyncio
import json
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Protocol

from .model import (
    DefinitionError,
    all_components,
    flatten,
    flow_result_pages,
    initial_page,
    load,
    page_components,
    validate_inputs,
)
from .releases import ReleaseStore, identity, revision_root
from .flows import requires_actions, run_flow


class Executor(Protocol):
    def execute(self, release: dict, request: dict, started) -> dict: ...
    def reconcile(
        self, release: dict, execution_id: str, provider_id: str | None, *, terminate: bool = False
    ) -> dict: ...


def json_value(value, limit=262144):
    encoded = json.dumps(value, allow_nan=False)
    if len(encoded.encode()) > limit:
        raise DefinitionError("Invocation state/inputs exceed 256 KiB")
    return json.loads(encoded)


class ExecutionService:
    def __init__(self, state_dir, executor: Executor, *, scientific=None):
        self.state_dir = Path(state_dir)
        self.releases = ReleaseStore(state_dir)
        self.executor = executor
        self.scientific = scientific
        self.db = sqlite3.connect(self.state_dir / "executions.sqlite3", timeout=10)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS execution_bindings (
                id TEXT PRIMARY KEY, release_id TEXT NOT NULL, version INTEGER NOT NULL,
                state TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS execution_operations (
                id INTEGER PRIMARY KEY, execution_id TEXT NOT NULL, operation TEXT NOT NULL,
                note TEXT NOT NULL, created REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS execution_completion (
                id TEXT PRIMARY KEY, result TEXT NOT NULL, elapsed REAL NOT NULL,
                version INTEGER NOT NULL, prepared TEXT);
            CREATE TABLE IF NOT EXISTS executions (
                id TEXT PRIMARY KEY, binding_id TEXT NOT NULL, event_id TEXT NOT NULL,
                request_hash TEXT NOT NULL, status TEXT NOT NULL, provider_id TEXT,
                result TEXT, error TEXT, elapsed REAL, created REAL NOT NULL,
                UNIQUE(binding_id, event_id));
        """)

        columns = {r[1] for r in self.db.execute("PRAGMA table_info(execution_bindings)")}
        for name, definition in (("page", "TEXT"), ("inputs", "TEXT NOT NULL DEFAULT '{}'")):
            if name not in columns:
                self.db.execute(f"ALTER TABLE execution_bindings ADD COLUMN {name} {definition}")
        columns = {r[1] for r in self.db.execute("PRAGMA table_info(executions)")}
        for name in ("action", "activity_kind"):
            if name not in columns:
                self.db.execute(f"ALTER TABLE executions ADD COLUMN {name} TEXT")
        self.db.commit()

    def binding(self, binding_id, spec):
        row = self.db.execute(
            "SELECT * FROM execution_bindings WHERE id=?", (binding_id,)
        ).fetchone()
        return {
            "page": (row["page"] if row else None) or initial_page(spec),
            "state": json.loads(row["state"]) if row else {},
            "inputs": json.loads(row["inputs"]) if row else {},
        }

    def close(self):
        self.db.close()

    def remember_inputs(self, binding_id, release_id, spec, inputs):
        """Save validated UI edits without invoking code or changing application state."""
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            row = self.db.execute(
                "SELECT release_id FROM execution_bindings WHERE id=?", (binding_id,)
            ).fetchone()
            if row and row[0] != release_id:
                raise DefinitionError("Binding is pinned to another release")
            if self.db.execute(
                "SELECT 1 FROM executions WHERE binding_id=? AND status IN ('running', 'interrupted', 'cancel_requested')",
                (binding_id,),
            ).fetchone():
                raise DefinitionError("Binding has unresolved execution")
            ui = self.binding(binding_id, spec)
            validate_inputs(list(flatten(page_components(spec, ui["page"]))), inputs)
            merged = json_value({**ui["inputs"], **inputs})
            self.db.execute(
                "INSERT INTO execution_bindings(id,release_id,version,state,inputs) VALUES (?,?,0,'{}',?) "
                "ON CONFLICT(id) DO UPDATE SET inputs=excluded.inputs",
                (binding_id, release_id, json.dumps(merged)),
            )

    def inspect(self, execution_id):
        row = self.db.execute("SELECT * FROM executions WHERE id=?", (execution_id,)).fetchone()
        if row is None:
            raise DefinitionError("Execution not found")
        value = dict(row)
        value["result"] = json.loads(value["result"]) if value["result"] else None
        value["operations"] = [
            dict(r)
            for r in self.db.execute(
                "SELECT operation, note, created FROM execution_operations WHERE execution_id=? ORDER BY id",
                (execution_id,),
            )
        ]
        return value

    def existing(self, binding_id, event_id):
        row = self.db.execute(
            "SELECT id FROM executions WHERE binding_id=? AND event_id=?", (binding_id, event_id)
        ).fetchone()
        return self.inspect(row["id"]) if row else None

    def invoke(self, release_id, action, binding_id, event_id, inputs, *, principal=None):
        for value in (action, binding_id, event_id):
            if not isinstance(value, str) or not value.strip() or len(value) > 128:
                raise DefinitionError(
                    "Action, binding and event IDs must be nonempty bounded strings"
                )
        release = self.releases.read(release_id)
        root = revision_root(self.state_dir, release["source_revision"])
        spec = load(root / "rebeca.yaml")
        is_flow = action in spec.get("flows", {})
        if action not in spec["actions"] and not is_flow:
            raise DefinitionError("Action is not declared in this release")
        if not isinstance(inputs, dict):
            raise DefinitionError("Inputs must be an object")
        inputs = json_value(inputs)
        has_science = spec.get("scientific", {}).get("action") == action
        if has_science:
            if self.scientific is None or principal is None or principal.release != release_id:
                raise DefinitionError("Configure a scientific broker and trusted release principal")

        if has_science:
            self.scientific.authorize(
                spec, action, {**self.binding(binding_id, spec)["inputs"], **inputs}, principal
            )
        request_identity = {"release": release_id, "action": action, "inputs": inputs}
        if has_science:
            request_identity["principal"] = principal.__dict__
        request_hash = identity(request_identity)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            existing = self.db.execute(
                "SELECT id, request_hash FROM executions WHERE binding_id=? AND event_id=?",
                (binding_id, event_id),
            ).fetchone()
            if existing:
                if existing["request_hash"] != request_hash:
                    raise DefinitionError("Event ID already identifies a different invocation")
                saved_id = existing["id"]
                # Completion is durable before external effects. Replaying a saved
                # result resumes delivery only, never the action.
                if (
                    self.inspect(saved_id)["status"] == "running"
                    and self.db.execute(
                        "SELECT 1 FROM execution_completion WHERE id=?", (saved_id,)
                    ).fetchone()
                ):
                    return self._finish(saved_id, spec)
                return self.inspect(saved_id)
            binding = self.db.execute(
                "SELECT * FROM execution_bindings WHERE id=?", (binding_id,)
            ).fetchone()
            if binding and binding["release_id"] != release_id:
                raise DefinitionError("Binding is pinned to another release; choose a new binding")
            if self.db.execute(
                "SELECT 1 FROM executions WHERE binding_id=? AND status IN ('running', 'interrupted', 'cancel_requested')",
                (binding_id,),
            ).fetchone():
                raise DefinitionError(
                    "Binding has unresolved execution; inspect before invoking again"
                )
            if binding is None:
                self.db.execute(
                    "INSERT INTO execution_bindings(id,release_id,version,state) VALUES (?, ?, 0, '{}')",
                    (binding_id, release_id),
                )
                state, version = {}, 0
            else:
                state, version = json.loads(binding["state"]), binding["version"]
            ui = self.binding(binding_id, spec)
            validate_inputs(list(flatten(page_components(spec, ui["page"]))), inputs)
            merged_inputs = {**ui["inputs"], **inputs}
            if has_science:
                self.scientific.authorize(spec, action, merged_inputs, principal)
            execution_id = "rebeca-" + uuid.uuid4().hex
            self.db.execute(
                "INSERT INTO executions (id, binding_id, event_id, request_hash, status, "
                "created, action, activity_kind) VALUES (?, ?, ?, ?, 'running', ?, ?, ?)",
                (
                    execution_id,
                    binding_id,
                    event_id,
                    request_hash,
                    time.time(),
                    action,
                    "navigation" if is_flow and not requires_actions(spec, action) else "run",
                ),
            )

        def started(provider_id):
            with self.db:
                self.db.execute(
                    "UPDATE executions SET provider_id=? WHERE id=?", (provider_id, execution_id)
                )
            if self.inspect(execution_id)["status"] != "running":
                raise DefinitionError("Cancellation requested before action start")

        request = {
            "execution_id": execution_id,
            "handler": spec["actions"][action][8:] if not is_flow else None,
            "handlers": [binding[8:] for binding in spec["actions"].values()],
            "context": {
                "inputs": merged_inputs,
                "state": copy.deepcopy(state),
                "canvas_id": binding_id,
                "event_id": event_id,
            },
        }
        if is_flow:
            request.update(
                flow=action, flow_spec={"actions": spec["actions"], "flows": spec["flows"]}
            )
        try:
            prepared = (
                self.scientific.prepare(spec, action, merged_inputs, principal, execution_id)
                if has_science
                else None
            )
            if prepared is not None:
                request["context"]["records"] = {"record": json_value(prepared["snapshot"])}
            if self.inspect(execution_id)["status"] != "running":
                return self.inspect(execution_id)
            if is_flow and not requires_actions(spec, action):
                from .sdk import Context

                context = Context(**request["context"])
                output = asyncio.run(run_flow(spec, action, context, None))
                outcome = {
                    "result": {**output, "state": context.state, "logs": ""},
                    "elapsed_seconds": 0,
                }
            else:
                outcome = self.executor.execute(release, request, started)
            result = outcome["result"]
            if not isinstance(result, dict):
                raise DefinitionError("Invalid sandbox result")
            if "error" in result:
                if (
                    set(result) == {"error", "logs"}
                    and isinstance(result["error"], str)
                    and isinstance(result["logs"], str)
                    and len(result["error"]) <= 2000
                    and len(result["logs"]) <= 8000
                ):
                    with self.db:
                        self.db.execute(
                            "UPDATE executions SET result=? WHERE id=? AND status='running'",
                            (json.dumps(result), execution_id),
                        )
                raise DefinitionError(str(result["error"])[:2000])
            expected_fields = {"state", "updates", "logs"} | (
                {"page", "trace"} if is_flow else set()
            )
            if set(result) != expected_fields or not isinstance(result["state"], dict):
                raise DefinitionError("Invalid sandbox state/result fields")
            if is_flow:
                if result["page"] not in flow_result_pages(spec, action):
                    raise DefinitionError("Result screen is outside the selected interaction")
                if not isinstance(result["trace"], list) or len(result["trace"]) > 500:
                    raise DefinitionError("Invalid flow trace")
                for step in result["trace"]:
                    if (
                        not isinstance(step, dict)
                        or set(step) != {"flow", "node"}
                        or step["flow"] not in spec["flows"]
                        or step["node"] not in spec["flows"][step["flow"]]["nodes"]
                    ):
                        raise DefinitionError("Invalid flow trace node")
            text_ids = {c["id"] for c in all_components(spec) if c["type"] == "text"}
            if not isinstance(result["updates"], dict) or any(
                k not in text_ids or not isinstance(v, str) for k, v in result["updates"].items()
            ):
                raise DefinitionError("Updates must target declared text components")
            if not isinstance(result["logs"], str) or len(result["logs"]) > 8000:
                raise DefinitionError("Invalid action logs")
            result = json_value(result)
            saved_result = {
                **result,
                "_ui": {"page": result.get("page") or ui["page"], "inputs": merged_inputs},
            }
            with self.db:
                self.db.execute("BEGIN IMMEDIATE")
                if self.inspect(execution_id)["status"] != "running":
                    return self.inspect(execution_id)
                self.db.execute(
                    "INSERT INTO execution_completion VALUES (?, ?, ?, ?, ?)",
                    (
                        execution_id,
                        json.dumps(saved_result),
                        outcome["elapsed_seconds"],
                        version,
                        json.dumps(prepared),
                    ),
                )
            return self._finish(execution_id, spec)
        except Exception as exc:
            # Never retry code after an ambiguous external effect or provider error.
            # Keep the binding blocked until an operator reconciles the provider execution.
            with self.db:
                self.db.execute(
                    "UPDATE executions SET status='interrupted', error=? WHERE id=? AND status='running'",
                    (f"{type(exc).__name__}: {exc}"[:2000], execution_id),
                )
            return self.inspect(execution_id)
        return self.inspect(execution_id)

    def _finish(self, execution_id, spec):
        # A replay may enter here from the admission read transaction. It has made
        # no mutations; release it before starting completion's own transaction.
        if self.db.in_transaction:
            self.db.commit()
        try:
            return self._commit_completion(execution_id, spec)
        except Exception:
            with self.db:
                self.db.execute(
                    "UPDATE executions SET status='interrupted', error=? WHERE id=? AND status='running'",
                    ("Saved completion requires scientific/operator review", execution_id),
                )
            return self.inspect(execution_id)

    def _commit_completion(self, execution_id, spec):
        # The local write transaction serializes cancellation and completion, including
        # bounded broker HTTP calls. This is not a distributed cancellation protocol.
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            current = self.inspect(execution_id)
            if current["status"] != "running":
                return current
            saved = self.db.execute(
                "SELECT * FROM execution_completion WHERE id=?", (execution_id,)
            ).fetchone()
            result = json.loads(saved["result"])
            ui = result.pop("_ui", None)
            prepared = json.loads(saved["prepared"])
            binding = self.db.execute(
                "SELECT version FROM execution_bindings WHERE id=?", (current["binding_id"],)
            ).fetchone()
            if binding is None or binding["version"] != saved["version"]:
                raise DefinitionError("Binding state changed before scientific completion")
            if prepared is not None:
                if self.scientific is None:
                    raise DefinitionError("Scientific broker required for saved completion")
                self.scientific.apply(spec, prepared, result, execution_id)
            updated = self.db.execute(
                "UPDATE execution_bindings SET state=?, version=version+1 WHERE id=? AND version=?",
                (json.dumps(result["state"]), current["binding_id"], saved["version"]),
            )
            if updated.rowcount != 1:
                raise DefinitionError("Binding state changed during execution")
            if ui is not None:
                self.db.execute(
                    "UPDATE execution_bindings SET page=?,inputs=? WHERE id=?",
                    (ui["page"], json.dumps(ui["inputs"]), current["binding_id"]),
                )
            self.db.execute(
                "UPDATE executions SET status='succeeded', result=?, elapsed=? WHERE id=?",
                (json.dumps(result), saved["elapsed"], execution_id),
            )
        return self.inspect(execution_id)

    def _operation(self, execution_id, operation, note):
        self.db.execute(
            "INSERT INTO execution_operations (execution_id, operation, note, created) "
            "VALUES (?, ?, ?, ?)",
            (execution_id, operation, note, time.time()),
        )

    def recover(self, execution_id, *, cancel=False, acknowledge_effects=False, note):
        """Fence cancellation, confirm provider termination, then explicitly resolve.

        An unknown provider lookup cannot release a binding. Recovery never reruns
        code, adopts unverified output or modifies committed scientific state.
        """
        if not isinstance(note, str) or not note.strip() or len(note) > 2000:
            raise DefinitionError("Recovery requires a nonempty note of at most 2000 characters")
        if not cancel and not acknowledge_effects:
            raise DefinitionError(
                "Reconciliation requires explicit acknowledgement of external effects"
            )
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            execution = self.inspect(execution_id)
            if execution["status"] in {"succeeded", "cancelled", "resolved"}:
                return execution
            if cancel:
                self.db.execute(
                    "UPDATE executions SET status='cancel_requested' WHERE id=?", (execution_id,)
                )
            self._operation(
                execution_id, "cancel_requested" if cancel else "reconcile_requested", note
            )
            binding = self.db.execute(
                "SELECT release_id FROM execution_bindings WHERE id=?", (execution["binding_id"],)
            ).fetchone()
        # Cleanup must remain possible after a runtime upgrade or local source loss.
        release = self.releases.read(binding["release_id"], verify_execution=False)
        try:
            provider = self.executor.reconcile(
                release, execution_id, execution["provider_id"], terminate=cancel
            )
        except Exception as exc:
            with self.db:
                self._operation(execution_id, "provider_unavailable", type(exc).__name__)
            raise DefinitionError(
                "Provider reconciliation failed; binding remains blocked"
            ) from exc
        if not isinstance(provider, dict) or provider.get("terminal") is not True:
            with self.db:
                self._operation(execution_id, "provider_unresolved", "Termination not confirmed")
            return self.inspect(execution_id)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            current = self.inspect(execution_id)
            if current["status"] in {"succeeded", "cancelled", "resolved"}:
                return current
            status = "cancelled" if current["status"] == "cancel_requested" else "resolved"
            self.db.execute(
                "UPDATE executions SET status=?, provider_id=COALESCE(?, provider_id) WHERE id=?",
                (status, provider.get("provider_id"), execution_id),
            )
            self._operation(execution_id, status, note)
        return self.inspect(execution_id)
