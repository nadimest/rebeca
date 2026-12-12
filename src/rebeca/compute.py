"""Durable local build/fixture queue. Source validation never executes Python.

No provider SDK is imported until an explicitly admitted operation is worked.
Cloud may wrap the service with its own authorization/storage; this is one local workspace.
"""

import json
import re
import sqlite3
import time
import uuid
from pathlib import Path

from pydantic import Field, StrictInt

from .authoring_api import AuthoringFailure, AuthoringWorkspace, Inputs
from .fixture_contract import validate_events
from .model import all_components, load
from .releases import (
    PROFILE,
    ReleaseStore,
    dependencies,
    identity,
    revision_root,
    runtime_fingerprint,
)

HASH = r"^[0-9a-f]{64}$"
ACTIVE = ("queued", "running", "cancel_requested", "interrupted")
TERMINAL = ("succeeded", "failed", "cancelled", "resolved")


class FixtureEvent(Inputs):
    event_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,80}$")
    button_id: str = Field(min_length=1, max_length=128)
    inputs: dict = Field(default_factory=dict)
    records: dict = Field(default_factory=dict)
    expect_page: str | None = Field(default=None, min_length=1, max_length=128)
    expect_updates: dict[str, str] = Field(default_factory=dict)
    expect_state: dict = Field(default_factory=dict)


class ComputeRequest(Inputs):
    request_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,80}$")
    expected_runtime: str = Field(pattern=HASH)
    expected_policy_version: StrictInt = Field(ge=1)
    acknowledge_compute: bool


class BuildRequest(ComputeRequest):
    revision: str = Field(pattern=HASH)


class TestRequest(ComputeRequest):
    release_id: str = Field(pattern=HASH)
    events: list[FixtureEvent] = Field(min_length=1, max_length=20)


class ReviewResolution(Inputs):
    note: str = Field(min_length=1, max_length=500)
    acknowledge_provider_review: bool


class OperationStore:
    def __init__(self, state_dir):
        self.root = Path(state_dir).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.root / "compute.sqlite3", timeout=10)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS compute_policy (
                id INTEGER PRIMARY KEY CHECK(id=1), version INTEGER NOT NULL,
                app TEXT NOT NULL, builds INTEGER NOT NULL, events INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS compute_operations (
                id TEXT PRIMARY KEY, project_id TEXT NOT NULL, request_id TEXT NOT NULL,
                request_hash TEXT NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL,
                status TEXT NOT NULL, phase TEXT NOT NULL, revision TEXT NOT NULL,
                runtime TEXT NOT NULL, app TEXT NOT NULL, policy_version INTEGER NOT NULL,
                reserved_builds INTEGER NOT NULL, reserved_events INTEGER NOT NULL,
                release_id TEXT, details TEXT NOT NULL DEFAULT '{}', result TEXT,
                error TEXT, created REAL NOT NULL, updated REAL NOT NULL,
                UNIQUE(project_id,request_id));
            CREATE TABLE IF NOT EXISTS compute_progress (
                id INTEGER PRIMARY KEY, operation_id TEXT NOT NULL,
                phase TEXT NOT NULL, message TEXT NOT NULL, created REAL NOT NULL);
        """)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.db.close()

    def policy(self):
        row = self.db.execute("SELECT * FROM compute_policy WHERE id=1").fetchone()
        counts = self.db.execute(
            "SELECT COALESCE(SUM(reserved_builds),0),COALESCE(SUM(reserved_events),0) FROM compute_operations"
        ).fetchone()
        return {
            "enabled": row is not None,
            "version": row["version"] if row else 0,
            "app": row["app"] if row else None,
            "build_allowance": row["builds"] if row else 0,
            "event_allowance": row["events"] if row else 0,
            "builds_reserved": counts[0],
            "events_reserved": counts[1],
            "builds_remaining": max(0, (row["builds"] if row else 0) - counts[0]),
            "events_remaining": max(0, (row["events"] if row else 0) - counts[1]),
        }

    def configure(self, app, builds, events):
        if (
            not isinstance(app, str)
            or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", app)
            or any(type(v) is not int or not 0 <= v <= 10000 for v in (builds, events))
        ):
            raise ValueError("Supply a Modal app and nonnegative allowances up to 10000")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            old = self.policy()
            if builds < old["builds_reserved"] or events < old["events_reserved"]:
                raise ValueError("Allowances cannot be lower than existing reservations")
            if (
                old["app"] != app
                and self.db.execute(
                    "SELECT 1 FROM compute_operations WHERE status IN ('queued','running','cancel_requested','interrupted')"
                ).fetchone()
            ):
                raise ValueError("Resolve active operations before changing the Modal app")
            if (old["app"], old["build_allowance"], old["event_allowance"]) != (
                app,
                builds,
                events,
            ):
                self.db.execute(
                    "INSERT INTO compute_policy VALUES (1,?,?,?,?) ON CONFLICT(id) DO UPDATE SET version=excluded.version,app=excluded.app,builds=excluded.builds,events=excluded.events",
                    (old["version"] + 1, app, builds, events),
                )
        return self.policy()

    def read(self, operation_id):
        row = self.db.execute(
            "SELECT * FROM compute_operations WHERE id=?", (operation_id,)
        ).fetchone()
        if row is None:
            raise AuthoringFailure("not_found", "Build/test operation not found", 404)
        value = dict(row)
        for key in ("payload", "details", "result"):
            value[key] = json.loads(value[key]) if value[key] else None
        value["progress"] = [
            dict(r)
            for r in self.db.execute(
                "SELECT phase,message,created FROM compute_progress WHERE operation_id=? ORDER BY id DESC LIMIT 100",
                (operation_id,),
            )
        ][::-1]
        return value

    def list(self, project_id):
        return [
            self.read(r[0])
            for r in self.db.execute(
                "SELECT id FROM compute_operations WHERE project_id=? ORDER BY created DESC LIMIT 50",
                (project_id,),
            )
        ]

    def log(self, operation_id, phase, message):
        self.db.execute(
            "INSERT INTO compute_progress(operation_id,phase,message,created) VALUES (?,?,?,?)",
            (operation_id, phase, message[:2000], time.time()),
        )

    def phase(self, operation_id, phase, **details):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            value = self.read(operation_id)
            self.db.execute(
                "UPDATE compute_operations SET phase=?,details=?,updated=? WHERE id=?",
                (phase, json.dumps({**value["details"], **details}), time.time(), operation_id),
            )
            self.log(operation_id, phase, phase.replace("_", " "))

    def finish(self, operation_id, status, *, result=None, error=None, release_id=None):
        error = error[:4000] if error else None
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            current = self.read(operation_id)
            if current["status"] in TERMINAL:
                return current
            if current["status"] == "interrupted":
                return current
            if current["status"] == "cancel_requested" and status in {"succeeded", "failed"}:
                status = "cancelled"
            self.db.execute(
                "UPDATE compute_operations SET status=?,phase=?,result=COALESCE(?,result),error=?,release_id=COALESCE(?,release_id),updated=? WHERE id=?",
                (
                    status,
                    status,
                    json.dumps(result) if result is not None else None,
                    error,
                    release_id,
                    time.time(),
                    operation_id,
                ),
            )
            self.log(operation_id, status, error or status)
        return self.read(operation_id)

    def cancel(self, operation_id):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            current = self.read(operation_id)
            if current["status"] in TERMINAL or current["status"] == "interrupted":
                return current
            status = "cancelled" if current["status"] == "queued" else "cancel_requested"
            self.db.execute(
                "UPDATE compute_operations SET status=?,updated=? WHERE id=?",
                (status, time.time(), operation_id),
            )
            self.log(
                operation_id,
                status,
                "Cancellation recorded; active image layers may finish before acknowledgement",
            )
        return self.read(operation_id)

    def interrupt_abandoned(self):
        """Only called after acquiring the exclusive worker process lock."""
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            for row in self.db.execute(
                "SELECT id FROM compute_operations WHERE status IN ('running','cancel_requested')"
            ).fetchall():
                self.db.execute(
                    "UPDATE compute_operations SET status='interrupted',error=?,updated=? WHERE id=?",
                    (
                        "Worker stopped before completion. Review provider resources before resolving; this request will not rerun.",
                        time.time(),
                        row[0],
                    ),
                )
                self.log(
                    row[0],
                    "interrupted",
                    "Previous worker stopped; automatic execution is disabled",
                )

    def claim(self):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            row = self.db.execute(
                "SELECT id FROM compute_operations WHERE status='queued' ORDER BY created LIMIT 1"
            ).fetchone()
            if not row:
                return None
            self.db.execute(
                "UPDATE compute_operations SET status='running',phase='starting',updated=? WHERE id=?",
                (time.time(), row[0]),
            )
            self.log(row[0], "starting", "Worker claimed request")
        return self.read(row[0])


class ComputeService:
    def __init__(self, state_dir):
        self.root = Path(state_dir).resolve()

    def check_revision(self, project_id, revision):
        AuthoringWorkspace(self.root).call("read", project_id)
        path = self.root / "registry.sqlite3"
        if not path.exists():
            raise AuthoringFailure("not_found", "Publish source before building", 404)
        with sqlite3.connect(path) as db:
            registered = db.execute(
                "SELECT 1 FROM revisions WHERE workflow_id=? AND revision=?", (project_id, revision)
            ).fetchone()
        if not registered:
            raise AuthoringFailure(
                "not_found", "Source revision does not belong to this project", 404
            )
        return revision_root(self.root, revision)

    def review(self, project_id, revision):
        from .test_guidance import test_plan

        root = self.check_revision(project_id, revision)
        spec = load(root / "rebeca.yaml")
        plan = test_plan(root, spec)
        fixtures = []
        fixtures_source = "generated"
        if plan["status"] == "ready":
            fixtures = validate_events(json.loads((root / "ci-events.json").read_text()), spec)
            fixtures_source = "ci-events.json"
        elif plan["status"] == "invalid":
            fixtures_source = "invalid"
        else:
            button = next((c for c in all_components(spec) if c["type"] == "button"), None)
            if button:
                fixtures = [{"event_id": "fixture-1", "button_id": button["id"], "inputs": {}}]
        with OperationStore(self.root) as store:
            policy = store.policy()
            operations = store.list(project_id)
        releases = []
        registry = ReleaseStore(self.root)
        for path in sorted(registry.directory.glob("*.json")):
            try:
                value = registry.read(path.stem)
                if (
                    value["source_revision"] == revision
                    and value.get("provider") == "modal"
                    and value.get("app") == policy["app"]
                ):
                    releases.append({"release_id": path.stem, **value})
            except (ValueError, OSError):
                continue
        return {
            "project_id": project_id,
            "revision": revision,
            "runtime": runtime_fingerprint(),
            "dependencies": dependencies(root),
            "profile": dict(PROFILE),
            "policy": policy,
            "fixtures": fixtures,
            "fixtures_source": fixtures_source,
            "test_plan": plan,
            "releases": releases,
            "operations": operations,
            "isolation": "network-blocked action sandboxes; synthetic scientific records only",
        }

    def submit(self, project_id, kind, data):
        if kind not in {"build", "test"}:
            raise AuthoringFailure("invalid_request", "Unknown compute operation", 422)
        payload = (BuildRequest if kind == "build" else TestRequest)(**data).model_dump()
        digest = identity({"kind": kind, "payload": payload})
        # A retry returns the original receipt even after source/runtime/policy changes.
        with OperationStore(self.root) as store:
            existing = store.db.execute(
                "SELECT id,request_hash FROM compute_operations WHERE project_id=? AND request_id=?",
                (project_id, payload["request_id"]),
            ).fetchone()
            if existing:
                if existing["request_hash"] != digest:
                    raise AuthoringFailure(
                        "conflict", "Request ID already identifies different work", 409
                    )
                return store.read(existing["id"])
        if payload["acknowledge_compute"] is not True:
            raise AuthoringFailure(
                "compute_acknowledgement", "Review and acknowledge compute before submitting", 422
            )
        if kind == "build":
            revision = payload["revision"]
        else:
            release = ReleaseStore(self.root).read(payload["release_id"])
            revision = release["source_revision"]
        root = self.check_revision(project_id, revision)
        dependencies(root)
        if payload["expected_runtime"] != runtime_fingerprint():
            raise AuthoringFailure(
                "conflict", "Runtime changed; refresh the build/test review", 409
            )
        if kind == "test":
            payload["events"] = validate_events(payload["events"], load(root / "rebeca.yaml"))
        builds, events = (1, 0) if kind == "build" else (0, len(payload["events"]))
        with OperationStore(self.root) as store, store.db:
            store.db.execute("BEGIN IMMEDIATE")
            # Recheck after serialization so concurrent duplicates reserve only once.
            existing = store.db.execute(
                "SELECT id,request_hash FROM compute_operations WHERE project_id=? AND request_id=?",
                (project_id, payload["request_id"]),
            ).fetchone()
            if existing:
                if existing["request_hash"] != digest:
                    raise AuthoringFailure(
                        "conflict", "Request ID already identifies different work", 409
                    )
                return store.read(existing["id"])
            policy = store.policy()
            if not policy["enabled"]:
                raise AuthoringFailure(
                    "compute_disabled", "The operator has not configured compute allowances", 409
                )
            if policy["version"] != payload["expected_policy_version"]:
                raise AuthoringFailure(
                    "conflict", "Compute policy changed; refresh the review", 409
                )
            if kind == "test" and (
                release.get("provider") != "modal"
                or release.get("app") != policy["app"]
                or release.get("profile") != PROFILE
            ):
                raise AuthoringFailure(
                    "invalid_release",
                    "Release does not match the configured Modal app/profile",
                    422,
                )
            if store.db.execute(
                "SELECT 1 FROM compute_operations WHERE project_id=? AND status IN ('queued','running','cancel_requested','interrupted')",
                (project_id,),
            ).fetchone():
                raise AuthoringFailure(
                    "operation_active",
                    "Inspect the active or interrupted operation before starting another",
                    409,
                )
            if builds > policy["builds_remaining"] or events > policy["events_remaining"]:
                raise AuthoringFailure(
                    "allowance_exceeded", "Operator compute allowance is exhausted", 409
                )
            operation_id = "rebeca-op-" + uuid.uuid4().hex
            now = time.time()
            store.db.execute(
                "INSERT INTO compute_operations(id,project_id,request_id,request_hash,kind,payload,status,phase,revision,runtime,app,policy_version,reserved_builds,reserved_events,release_id,created,updated) VALUES (?,?,?,?,?,?,'queued','queued',?,?,?,?,?,?,?,?,?)",
                (
                    operation_id,
                    project_id,
                    payload["request_id"],
                    digest,
                    kind,
                    json.dumps(payload),
                    revision,
                    payload["expected_runtime"],
                    policy["app"],
                    policy["version"],
                    builds,
                    events,
                    payload.get("release_id"),
                    now,
                    now,
                ),
            )
            store.log(operation_id, "queued", "Compute allowance reserved; request queued")
            return store.read(operation_id)

    def read(self, project_id, operation_id):
        with OperationStore(self.root) as store:
            value = store.read(operation_id)
        if value["project_id"] != project_id:
            raise AuthoringFailure("not_found", "Operation not found in this project", 404)
        return value

    def cancel(self, project_id, operation_id):
        self.read(project_id, operation_id)
        with OperationStore(self.root) as store:
            return store.cancel(operation_id)

    def resolve(self, project_id, operation_id, data):
        value = ReviewResolution(**data)
        if not value.acknowledge_provider_review or not value.note.strip():
            raise AuthoringFailure(
                "review_required", "Review provider resources and supply a resolution note", 422
            )
        self.read(project_id, operation_id)
        with OperationStore(self.root) as store, store.db:
            store.db.execute("BEGIN IMMEDIATE")
            current = store.read(operation_id)
            if current["status"] != "interrupted":
                raise AuthoringFailure(
                    "conflict", "Only interrupted operations can be resolved", 409
                )
            store.db.execute(
                "UPDATE compute_operations SET status='resolved',updated=? WHERE id=?",
                (time.time(), operation_id),
            )
            store.log(operation_id, "resolved", value.note)
            return store.read(operation_id)
