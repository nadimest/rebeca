"""Read-only local session projections. No provider calls or application imports.

Only allowlisted metadata is returned in lists. Existing input/output/log receipts are
read on detail requests and sensitive field names are masked. No extra payload store,
credentials, signing headers or raw webhook logging is introduced.
"""

import json
import re
import sqlite3
from collections import defaultdict
from pathlib import Path

from .authoring_api import AuthoringFailure
from .flows import requires_actions
from .model import DefinitionError, load
from .releases import identity, revision_root

ATTENTION = {"interrupted", "cancel_requested", "failed"}
SENSITIVE = {"password", "secret", "token", "authorization", "cookie", "credential", "apikey"}


def redact(value):
    if isinstance(value, dict):
        return {
            key: "[redacted]"
            if any(part in re.sub(r"[^a-z]", "", key.lower()) for part in SENSITIVE)
            else redact(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact(item) for item in value]
    if isinstance(value, str):
        value = re.sub(r"(?i)\bbearer\s+[^\s,;]+", "Bearer [redacted]", value)
        return re.sub(
            r"(?i)\b(password|client_secret|api_key|access_token|refresh_token|token)\s*[=:]\s*[^\s,;]+",
            r"\1=[redacted]",
            value,
        )
    return value


def decoded(value, default=None):
    try:
        return json.loads(value) if value else default
    except (ValueError, TypeError):
        return default


def bounds(values, fn):
    known = [v for v in values if isinstance(v, (int, float))]
    return fn(known) if known else None


class Sessions:
    def __init__(self, root):
        self.root = Path(root)
        self.specs = {}

    def rows(self, filename, table, sql, args=()):
        path = self.root / filename
        if not path.exists():
            return []
        with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as db:
            db.row_factory = sqlite3.Row
            if not db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
            ).fetchone():
                return []
            return [dict(row) for row in db.execute(sql, args)]

    def metadata(self, filename, table, fields):
        """Read optional columns from historical schemas without migrating on GET."""
        columns = self.rows(filename, table, f"PRAGMA table_info({table})")
        known = {r["name"] for r in columns}
        if not known:
            return []
        select = ",".join(name if name in known else f"NULL AS {name}" for name in fields)
        return self.rows(filename, table, f"SELECT {select} FROM {table} ORDER BY rowid")

    def spec(self, release_id):
        if release_id not in self.specs:
            spec = None
            try:
                if isinstance(release_id, str) and re.fullmatch(r"[a-f0-9]{64}", release_id):
                    manifest = json.loads(
                        (self.root / "releases" / (release_id + ".json")).read_text()
                    )
                    if identity(manifest) == release_id:
                        spec = load(
                            revision_root(self.root, manifest["source_revision"]) / "rebeca.yaml"
                        )
            except (OSError, ValueError, KeyError, TypeError, DefinitionError):
                pass
            self.specs[release_id] = spec
        return self.specs[release_id]

    def activity_kind(self, execution, action, release_id):
        if execution.get("activity_kind") in {"run", "navigation"}:
            return execution["activity_kind"]
        spec = self.spec(release_id) if action else None
        if spec:
            if action in spec.get("flows", {}):
                return "run" if requires_actions(spec, action) else "navigation"
            if action in spec.get("actions", {}):
                return "run"
        if execution.get("provider_id"):
            return "run"
        # Absence of a provider ID alone doesn't establish navigation or compute.
        return "interaction"

    def snapshot(self):
        executions = self.metadata(
            "executions.sqlite3",
            "executions",
            (
                "id",
                "binding_id",
                "event_id",
                "status",
                "elapsed",
                "created",
                "provider_id",
                "action",
                "activity_kind",
            ),
        )
        execution_map = {(e["binding_id"], e["event_id"]): e for e in executions}
        bindings = {
            b["scope"]: b
            for b in self.metadata(
                "dispatch.sqlite3",
                "release_bindings",
                (
                    "scope",
                    "release_id",
                    "target_id",
                    "project_id",
                    "canvas_id",
                    "feature_id",
                    "created",
                ),
            )
        }
        target_rows = self.metadata(
            "dispatch.sqlite3",
            "deployment_targets",
            (
                "id",
                "name",
                "installation",
                "feature_id",
            ),
        )
        targets = {r["id"]: r["name"] for r in target_rows}
        routes = {}
        for target in target_rows:
            installation = decoded(target["installation"], {})
            if all(
                installation.get(k)
                for k in ("tenant_id", "installation_id", "app_definition_id", "base_url")
            ):
                partition = identity(
                    [
                        installation[k]
                        for k in ("tenant_id", "installation_id", "app_definition_id", "base_url")
                    ]
                )
                routes[(partition, target["feature_id"])] = target["id"]
        projects = {
            r["workflow_id"]: r["name"]
            for r in self.metadata("drafts.sqlite3", "authoring_drafts", ("workflow_id", "name"))
        }
        deliveries = defaultdict(list)
        for row in self.metadata(
            "dispatch.sqlite3",
            "deliveries",
            (
                "id",
                "job_id",
                "phase",
                "status",
                "attempts",
                "created",
                "updated",
            ),
        ):
            deliveries[row.pop("job_id")].append(row)
        jobs = self.metadata(
            "dispatch.sqlite3",
            "dispatch_jobs",
            (
                "id",
                "scope",
                "partition",
                "status",
                "execution_id",
                "error",
                "created",
                "updated",
            ),
        )
        # Payloads are adapter-normalized internal records. Extract metadata only;
        # never send full queued payloads, Canvas blocks or scientific inputs in lists.
        details = (
            self.rows(
                "dispatch.sqlite3",
                "dispatch_jobs",
                """SELECT id,
            json_extract(payload,'$.event.canvas_id') AS canvas_id,
            json_extract(payload,'$.event.feature_id') AS feature_id,
            json_extract(payload,'$.event.event_id') AS event_id,
            json_extract(payload,'$.event.kind') AS event_kind,
            json_extract(payload,'$.event.user_id') AS user_id,
            json_extract(payload,'$.event.button_id') AS button_id,
            json_extract(payload,'$.action') AS action,
            json_extract(payload,'$.project_id') AS project_id,
            json_extract(payload,'$.release_id') AS release_id,
            json_extract(payload,'$.launcher') AS launcher,
            json_extract(payload,'$.quota_notice') AS quota_notice
            FROM dispatch_jobs ORDER BY rowid""",
            )
            if jobs
            else []
        )
        details = {r["id"]: r for r in details}
        grouped, linked = defaultdict(list), set()
        for job in jobs:
            data = details[job["id"]]
            if not data["canvas_id"]:
                continue
            execution = execution_map.get((job["scope"], data["event_id"]), {})
            if execution:
                linked.add(execution["id"])
            kind = (
                ("selection" if data["project_id"] else "created")
                if data["launcher"]
                else ("created" if data["event_kind"] == "created" else "render")
            )
            if data["action"]:
                kind = self.activity_kind(execution, data["action"], data["release_id"])
                if job["status"] == "completed" and not execution:
                    # A stale-page action may be rejected without ever invoking Python.
                    kind = "interaction"
            if data["quota_notice"]:
                kind = "limit"
            grouped[job["scope"]].append(
                {
                    **job,
                    **data,
                    "kind": kind,
                    "dispatch_status": job["status"],
                    "awaiting_review": bool(job.get("error")),
                    "execution_id": execution.get("id"),
                    "status": execution.get("status", job["status"]),
                    "created": job["created"] or execution.get("created"),
                    "elapsed": execution.get("elapsed"),
                    "deliveries": deliveries[job["id"]],
                }
            )
            # The timeline exposes a fixed review flag, not machine exception text.
            grouped[job["scope"]][-1].pop("error", None)
        summaries = []
        for scope in bindings.keys() | grouped.keys():
            binding, events = bindings.get(scope, {}), grouped[scope]
            canvas_id = binding.get("canvas_id") or next((e["canvas_id"] for e in events), None)
            if not canvas_id:
                continue
            project = binding.get("project_id") or next(
                (e["project_id"] for e in events if e["project_id"]), None
            )
            target_id = binding.get("target_id") or next(
                (
                    routes.get((e["partition"], e["feature_id"]))
                    for e in events
                    if (e["partition"], e["feature_id"]) in routes
                ),
                None,
            )
            runs = [e for e in events if e["kind"] == "run"]
            attention = any(
                e["status"] in ATTENTION
                or e["awaiting_review"]
                or any(d["status"] == "failed" for d in e["deliveries"])
                for e in events
            )
            running = any(
                e["status"] in {"queued", "processing", "running"}
                or e["dispatch_status"] in {"queued", "processing"}
                or any(d["status"] in {"queued", "processing"} for d in e["deliveries"])
                for e in events
            )
            times = [binding.get("created")] + [e["created"] for e in events]
            updated = (
                times
                + [e["updated"] for e in events]
                + [d["updated"] for e in events for d in e["deliveries"]]
            )
            summaries.append(
                {
                    "id": scope,
                    "canvas_id": canvas_id,
                    "feature_id": binding.get("feature_id")
                    or (events[0]["feature_id"] if events else None),
                    "project_id": project,
                    "project_name": projects.get(project, project),
                    "target_id": target_id,
                    "connection_name": targets.get(target_id),
                    "release_id": binding.get("release_id")
                    or next((e["release_id"] for e in events if e["release_id"]), None),
                    "first_activity": bounds(times, min),
                    "last_activity": bounds(updated, max),
                    "status": "needs_attention" if attention else "running" if running else "idle",
                    "run_count": len(runs),
                    "failed_count": sum(e["status"] in ATTENTION for e in runs),
                    "running_count": sum(
                        e["status"] in {"running", "queued", "processing"} for e in runs
                    ),
                    "activity_count": len(events),
                    "unclassified_count": sum(e["kind"] == "interaction" for e in events),
                }
            )
        return summaries, grouped, executions, linked, projects

    def list(self, *, query="", status="all", offset=0, limit=50):
        summaries, _, _, _, _ = self.snapshot()
        counts = {
            "sessions": len(summaries),
            "runs": sum(s["run_count"] for s in summaries),
            "attention": sum(s["status"] == "needs_attention" for s in summaries),
        }
        summaries = [
            s
            for s in summaries
            if (status == "all" or s["status"] == status)
            and query.casefold()
            in " ".join(
                str(s.get(k) or "")
                for k in (
                    "canvas_id",
                    "project_name",
                    "project_id",
                    "connection_name",
                    "release_id",
                    "id",
                )
            ).casefold()
        ]
        summaries.sort(key=lambda s: (s["last_activity"] or 0, s["id"]), reverse=True)
        return {
            "sessions": summaries[offset : offset + limit],
            "total": len(summaries),
            "offset": offset,
            "limit": limit,
            "counts": counts,
        }

    def read(self, session_id, *, offset=0, limit=50):
        summaries, events, _, _, _ = self.snapshot()
        summary = next((s for s in summaries if s["id"] == session_id), None)
        if summary is None:
            raise AuthoringFailure("not_found", "Canvas session not found", 404)
        timeline = events[session_id]
        # Admission order is durable even when historical wall-clock times are unknown.
        return {
            **summary,
            "activity": timeline[offset : offset + limit],
            "total": len(timeline),
            "offset": offset,
            "limit": limit,
        }

    def other(self, *, offset=0, limit=50):
        _, _, executions, linked, projects = self.snapshot()
        fixtures = {
            r["id"]: r
            for r in self.metadata(
                "compute.sqlite3",
                "compute_operations",
                (
                    "id",
                    "project_id",
                    "kind",
                ),
            )
            if r["kind"] == "test"
        }
        bindings = {
            r["id"]: r
            for r in self.metadata(
                "executions.sqlite3",
                "execution_bindings",
                (
                    "id",
                    "release_id",
                ),
            )
        }
        other = []
        for e in executions:
            if e["id"] in linked:
                continue
            fixture = fixtures.get(e["binding_id"])
            project = fixture["project_id"] if fixture else None
            release = bindings.get(e["binding_id"], {}).get("release_id")
            other.append(
                {
                    **{k: e[k] for k in ("id", "status", "created", "elapsed", "action")},
                    "kind": self.activity_kind(e, e["action"], release),
                    "source": "fixture" if fixture else "other",
                    "project_id": project,
                    "project_name": projects.get(project, project),
                    "operation_id": fixture["id"] if fixture else None,
                }
            )
        other.sort(key=lambda e: (e["created"] or 0, e["id"]), reverse=True)
        return {
            "executions": other[offset : offset + limit],
            "total": len(other),
            "offset": offset,
            "limit": limit,
        }

    def run(self, execution_id):
        rows = self.rows(
            "executions.sqlite3",
            "executions",
            "SELECT * FROM executions WHERE id=?",
            (execution_id,),
        )
        if not rows:
            raise AuthoringFailure("not_found", "Run not found", 404)
        raw = rows[0]
        result = decoded(raw.get("result"), {})
        ui = result.get("_ui", {})
        sessions, grouped, _, _, _ = self.snapshot()
        event = next(
            (e for events in grouped.values() for e in events if e["execution_id"] == execution_id),
            None,
        )
        session = next((s for s in sessions if event and s["id"] == event["scope"]), None)
        inputs = ui.get("inputs")
        if inputs is None:
            completion = self.rows(
                "executions.sqlite3",
                "execution_completion",
                "SELECT json_extract(result,'$._ui.inputs') AS inputs FROM execution_completion WHERE id=?",
                (execution_id,),
            )
            inputs = decoded(completion[0]["inputs"]) if completion else None
        if event:
            payload = self.rows(
                "dispatch.sqlite3",
                "dispatch_jobs",
                "SELECT json_extract(payload,'$.inputs') AS inputs FROM dispatch_jobs WHERE id=?",
                (event["id"],),
            )
            inputs = inputs if inputs is not None else decoded(payload[0]["inputs"])
        fixture = self.rows(
            "compute.sqlite3",
            "compute_operations",
            "SELECT project_id,payload FROM compute_operations WHERE id=? AND kind='test'",
            (raw["binding_id"],),
        )
        if fixture and inputs is None:
            request = decoded(fixture[0]["payload"], {})
            inputs = next(
                (
                    e.get("inputs")
                    for e in request.get("events", [])
                    if e["event_id"] == raw["event_id"]
                ),
                None,
            )
        binding = self.rows(
            "executions.sqlite3",
            "execution_bindings",
            "SELECT release_id FROM execution_bindings WHERE id=?",
            (raw["binding_id"],),
        )
        release = binding[0]["release_id"] if binding else None
        action = raw.get("action") or (event["action"] if event else None)
        operations = self.rows(
            "executions.sqlite3",
            "execution_operations",
            "SELECT operation,note,created FROM execution_operations WHERE execution_id=? ORDER BY id",
            (execution_id,),
        )
        return redact(
            {
                **{
                    k: raw.get(k)
                    for k in (
                        "id",
                        "binding_id",
                        "event_id",
                        "status",
                        "elapsed",
                        "created",
                        "error",
                    )
                },
                "action": action,
                "kind": self.activity_kind(raw, action, release),
                "release_id": release,
                "session_id": session["id"] if session else None,
                "project_id": session["project_id"]
                if session
                else fixture[0]["project_id"]
                if fixture
                else None,
                "source": "canvas" if session else "fixture" if fixture else "other",
                "inputs": inputs,
                "result": result,
                "operations": operations,
            }
        )
