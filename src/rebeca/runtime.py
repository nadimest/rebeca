"""Local simulator with optional development persistence; no authenticated webhooks."""

import copy
import asyncio
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from .benchling import render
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
from .storage import MemoryStore, SQLiteStore, StateStore


class ActionError(ValueError):
    pass


class LocalRuntime:
    def __init__(
        self,
        path: Path,
        timeout=5,
        *,
        store: StateStore | None = None,
        state_db: Path | None = None,
    ):
        self.path = path.resolve()
        self.spec = load(self.path)
        self.timeout = timeout
        if store is not None and state_db is not None:
            raise ActionError("Choose store or state_db, not both")
        identity = hashlib.sha256(
            (str(self.path) + json.dumps(self.spec, sort_keys=True)).encode()
        ).hexdigest()
        self.store = store or (SQLiteStore(state_db, identity) if state_db else MemoryStore())
        try:
            saved = self.store.load()
        except Exception:
            self.store.close()
            raise
        self.sessions = saved["sessions"]
        self.lock = threading.Lock()
        self.jobs = saved["jobs"]
        self.closed = False
        self.threads = []
        self.storage_error = None
        for job in self.jobs.values():
            if job["phase"] in {"queued", "running"}:
                job.update(
                    phase="interrupted",
                    error="Runtime stopped before job completion; inspect external effects before submitting a new event",
                )
                self._session(job["canvas_id"])["updates"][job["status_component"]] = (
                    "Analysis interrupted by runtime restart."
                )
        try:
            self._persist()
        except Exception:
            self.store.close()
            raise

    def _persist(self):
        try:
            self.store.save({"sessions": self.sessions, "jobs": self.jobs})
            self.storage_error = None
        except Exception as exc:
            self.storage_error = str(exc)
            previous = self.store.load()
            self.sessions, self.jobs = previous["sessions"], previous["jobs"]
            raise

    def close(self):
        with self.lock:
            self.closed = True
        for thread in self.threads:
            thread.join()
        self.store.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def _session(self, canvas_id):
        session = self.sessions.setdefault(
            canvas_id, {"state": {}, "inputs": {}, "updates": {}, "events": {}}
        )
        session.setdefault("page", initial_page(self.spec))
        return session

    def snapshot(self, canvas_id="local"):
        with self.lock:
            session = self._session(canvas_id)
            return {
                "name": self.spec["name"],
                "components": copy.deepcopy(page_components(self.spec, session["page"])),
                "page": session["page"],
                "state": copy.deepcopy(session["state"]),
                "storage_error": self.storage_error,
                "inputs": copy.deepcopy(session["inputs"]),
                "canvas": render(
                    self.spec,
                    session["inputs"],
                    session["updates"],
                    page=session["page"],
                    state=session["state"],
                ),
                "jobs": copy.deepcopy(
                    [j for j in self.jobs.values() if j["canvas_id"] == canvas_id]
                ),
            }

    def _execute(self, handler, context, flow=None):
        if flow is not None:
            from .flows import requires_actions, run_flow

            if not requires_actions(self.spec, flow):
                from .sdk import Context

                ctx = Context(**copy.deepcopy(context))
                return {
                    **asyncio.run(run_flow(self.spec, flow, ctx, None)),
                    "state": ctx.state,
                    "logs": "",
                }
        request = {"project": str(self.path.parent), "handler": handler, "context": context}
        if flow is not None:
            request.update(
                flow=flow, flow_spec={"actions": self.spec["actions"], "flows": self.spec["flows"]}
            )
        env = {
            key: os.environ[key] for key in ("PATH", "SYSTEMROOT", "TMPDIR") if key in os.environ
        }
        try:
            proc = subprocess.run(
                [sys.executable, "-I", str(Path(__file__).with_name("worker.py"))],
                input=json.dumps(request),
                text=True,
                capture_output=True,
                cwd=self.path.parent,
                env=env,
                timeout=self.timeout,
            )
            result = json.loads(proc.stdout)
        except subprocess.TimeoutExpired as exc:
            raise ActionError(f"Action exceeded {self.timeout:g}s") from exc
        except (json.JSONDecodeError, OSError) as exc:
            raise ActionError("Action worker failed to return a valid result") from exc
        if not isinstance(result, dict) or "error" in result:
            raise ActionError(
                result.get("error", "Invalid worker response")
                if isinstance(result, dict)
                else "Invalid worker response"
            )
        return result

    def _validate_updates(self, updates):
        text_ids = {c["id"] for c in all_components(self.spec) if c["type"] == "text"}
        if not isinstance(updates, dict) or any(
            k not in text_ids or not isinstance(v, str) for k, v in updates.items()
        ):
            raise ActionError("Action must return text updates keyed by text component IDs")

    def _run_job(self, job_id, context):
        try:
            with self.lock:
                job = self.jobs[job_id]
                job["phase"] = "running"
                session = self._session(job["canvas_id"])
                session["updates"][job["status_component"]] = "Analysis running."
                self._persist()
            result = self._execute(job["handler"], context)
            self._validate_updates(result.get("updates"))
            if result.get("state") != context["state"]:
                raise ActionError("Background jobs may not mutate Canvas state")
            with self.lock:
                result["updates"].setdefault(job["status_component"], "Analysis completed.")
                session["updates"].update(result["updates"])
                job.update(phase="completed", logs=result.get("logs", ""))
                self._persist()
        except Exception as exc:
            with self.lock:
                job = self.jobs[job_id]
                session = self._session(job["canvas_id"])
                job.update(phase="failed", error=str(exc))
                session["updates"][job["status_component"]] = f"Analysis failed: {exc}"
                try:
                    self._persist()
                except Exception:
                    # The checkpoint error is exposed in snapshots and wait_jobs.
                    pass

    def wait_jobs(self, timeout=30):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            with self.lock:
                if self.storage_error:
                    raise ActionError(f"Local storage failed: {self.storage_error}")
                if all(
                    j["phase"] in {"completed", "failed", "interrupted"} for j in self.jobs.values()
                ):
                    return
            time.sleep(0.01)
        raise ActionError("Timed out waiting for local jobs")

    def dispatch(self, event):
        if not isinstance(event, dict) or set(event) != {
            "event_id",
            "canvas_id",
            "button_id",
            "inputs",
        }:
            raise ActionError("Event requires event_id, canvas_id, button_id, inputs")
        for key in ("event_id", "canvas_id", "button_id"):
            if not isinstance(event[key], str) or not event[key].strip():
                raise ActionError(f"{key} must be a nonempty string")
        if not isinstance(event["inputs"], dict):
            raise ActionError("inputs must be a mapping")
        fingerprint = json.dumps(event, sort_keys=True, allow_nan=False)
        with self.lock:
            if self.closed:
                raise ActionError("Runtime is closed")
            session = self._session(event["canvas_id"])
            cached = session["events"].get(event["event_id"])
            if cached:
                if cached[0] != fingerprint:
                    raise ActionError("Event ID reused with a different payload")
                return dict(copy.deepcopy(cached[1]), duplicate=True)
            components = list(flatten(page_components(self.spec, session["page"])))
            button = next(
                (c for c in components if c["id"] == event["button_id"] and c["type"] == "button"),
                None,
            )
            if button is None:
                raise ActionError("Unknown button")
            inputs = dict(session["inputs"])
            try:
                validate_inputs(components, event["inputs"])
            except DefinitionError as exc:
                raise ActionError(str(exc)) from exc
            inputs.update(event["inputs"])
            if any(
                j["canvas_id"] == event["canvas_id"] and j["phase"] in {"queued", "running"}
                for j in self.jobs.values()
            ):
                raise ActionError(
                    "Wait for the active job to finish before submitting another action"
                )
            context = {
                "inputs": inputs,
                "state": session["state"],
                "canvas_id": event["canvas_id"],
                "event_id": event["event_id"],
            }
            result = (
                self._execute(None, context, flow=button["flow"])
                if "flow" in button
                else self._execute(self.spec["actions"][button["action"]][8:], context)
            )
            job = result.get("job")
            if job is not None:
                if (
                    not isinstance(job, dict)
                    or set(job) != {"handler", "status_component", "message"}
                    or not isinstance(job["handler"], str)
                    or not job["handler"].isidentifier()
                ):
                    raise ActionError("Invalid job definition")
                updates = {job["status_component"]: job["message"]}
            else:
                updates = result.get("updates")
            self._validate_updates(updates)
            if not isinstance(result.get("state"), dict):
                raise ActionError("Action state must be a JSON object")
            if "flow" in button and result.get("page") not in flow_result_pages(
                self.spec, button["flow"]
            ):
                raise ActionError("Result screen is outside the selected interaction")
            page = result.get("page") or session["page"]
            if self.spec["schema_version"] == 2 and page not in self.spec["canvas"]["pages"]:
                raise ActionError("Unknown result page")
            session["page"] = page
            session["state"], session["inputs"] = result["state"], inputs
            session["updates"].update(updates)
            response = {
                "event_id": event["event_id"],
                "duplicate": False,
                "logs": result.get("logs", ""),
                "state": copy.deepcopy(session["state"]),
                "canvas": render(
                    self.spec,
                    inputs,
                    session["updates"],
                    page=session["page"],
                    state=session["state"],
                ),
                "page": session["page"],
                "trace": result.get("trace", []),
            }
            session["events"][event["event_id"]] = (fingerprint, copy.deepcopy(response))
            if job is not None:
                job_id = str(uuid.uuid4())
                self.jobs[job_id] = {
                    **job,
                    "id": job_id,
                    "canvas_id": event["canvas_id"],
                    "phase": "queued",
                    "logs": "",
                }
                response["job_id"] = job_id
                session["events"][event["event_id"]] = (fingerprint, copy.deepcopy(response))
                context["state"] = copy.deepcopy(session["state"])
                self._persist()
                thread = threading.Thread(
                    target=self._run_job, args=(job_id, copy.deepcopy(context)), daemon=True
                )
                self.threads.append(thread)
                thread.start()
            else:
                self._persist()
            return response
