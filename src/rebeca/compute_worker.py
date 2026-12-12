"""Single-owner local compute worker; never replays abandoned provider allocations."""

import contextlib
import json
import os
import sqlite3
import threading
import time
from pathlib import Path

from .compute import OperationStore, ComputeService
from .execution import ExecutionService
from .model import DefinitionError, flatten, load, page_components, validate_inputs
from .flows import equal_json
from .fixture_contract import assertion_count
from .releases import PROFILE, ReleaseStore, runtime_fingerprint


class Cancelled(Exception):
    pass


class FixtureFailure(Exception):
    pass


@contextlib.contextmanager
def worker_lock(root):
    path = Path(root) / "compute-worker.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as handle:
        if os.name == "nt":
            import msvcrt

            handle.write(b"0")
            handle.flush()
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def modal_factory(app):
    from .modal_adapter import ModalAdapter

    return ModalAdapter(app)


class FixtureScience:
    """Synthetic records only. Never instantiates a broker or connection adapter."""

    def __init__(self, records):
        self.records = records

    def authorize(self, spec, action, inputs, principal):
        if not isinstance(self.records.get("record"), dict):
            raise DefinitionError("Supply records.record with synthetic scientific fixture data")

    def prepare(self, spec, action, inputs, principal, execution_id):
        return {"snapshot": self.records["record"]}

    def apply(self, spec, prepared, result, execution_id):
        pass  # Assignments remain assertions against the private fixture state.


class FixtureExecutor:
    def __init__(self, executor, records):
        self.executor, self.records = executor, records

    def execute(self, release, request, started):
        request["context"]["records"] = self.records
        return self.executor.execute(release, request, started)

    def reconcile(self, *args, **kwargs):
        return self.executor.reconcile(*args, **kwargs)


class Control:
    def __init__(self, root, operation, executor):
        self.root, self.operation_id, self.executor = root, operation["id"], executor
        self.stopped = threading.Event()
        self.monitor = threading.Thread(target=self.watch, daemon=True)

    def check(self):
        with OperationStore(self.root) as store:
            value = store.read(self.operation_id)
        if value["status"] != "running":
            raise Cancelled()

    def phase(self, name, **details):
        # Persist allocation handles even when cancellation arrived during allocation.
        with OperationStore(self.root) as store:
            store.phase(self.operation_id, name, **details)
        self.check()

    def stop_resources(self, operation):
        if operation["kind"] == "build":
            if operation["phase"] in {"allocating_resolver", "resolving_dependencies"}:
                self.executor.cancel_build(
                    self.operation_id, operation["details"].get("provider_id")
                )
            return
        path = Path(self.root) / "executions.sqlite3"
        if not path.exists():
            return
        with sqlite3.connect(path) as db:
            rows = db.execute(
                "SELECT id FROM executions WHERE binding_id=? AND status IN ('running','interrupted','cancel_requested')",
                (self.operation_id,),
            ).fetchall()
        if rows:
            service = ExecutionService(self.root, self.executor)
            try:
                for row in rows:
                    service.recover(row[0], cancel=True, note="Fixture operation cancellation")
            finally:
                service.close()

    def watch(self):
        while not self.stopped.wait(0.5):
            try:
                with OperationStore(self.root) as store:
                    operation = store.read(self.operation_id)
                if operation["status"] == "cancel_requested":
                    self.stop_resources(operation)
            except Exception:
                # Provider errors are not evidence of termination; the worker retains ambiguity.
                continue


class ComputeWorker:
    def __init__(self, root, *, executor_factory=modal_factory):
        self.root = Path(root).resolve()
        self.executor_factory = executor_factory
        self.stopped = threading.Event()
        self.thread = None

    def start(self):
        self.thread = threading.Thread(target=self.run, daemon=True, name="rebeca-compute")
        self.thread.start()

    def stop(self):
        self.stopped.set()
        if self.thread:
            self.thread.join(timeout=2)

    def run(self):
        while not self.stopped.is_set():
            try:
                with worker_lock(self.root):
                    with OperationStore(self.root) as store:
                        store.interrupt_abandoned()
                    while not self.stopped.is_set():
                        with OperationStore(self.root) as store:
                            operation = store.claim() if store.policy()["enabled"] else None
                        if operation:
                            self.work(operation)
                        else:
                            self.stopped.wait(0.5)
            except (BlockingIOError, PermissionError):
                # Another process owns the queue. Take over only after its OS lock is released.
                self.stopped.wait(1)

    def work(self, operation):
        control = None
        try:
            if operation["runtime"] != runtime_fingerprint():
                raise DefinitionError(
                    "Runtime changed after review. Create a new reviewed request."
                )
            root = ComputeService(self.root).check_revision(
                operation["project_id"], operation["revision"]
            )
            executor = self.executor_factory(operation["app"])
            control = Control(self.root, operation, executor)
            control.check()
            control.monitor.start()
            if operation["kind"] == "build":
                manifest = executor.build(self.root, operation["revision"], control=control)
                control.check()
                if (
                    manifest.get("source_revision") != operation["revision"]
                    or manifest.get("runtime") != operation["runtime"]
                    or manifest.get("provider") != "modal"
                    or manifest.get("app") != operation["app"]
                    or manifest.get("protocol") != 1
                    or manifest.get("profile") != PROFILE
                    or manifest.get("python") != "3.12"
                    or not isinstance(manifest.get("image_id"), str)
                    or not manifest["image_id"]
                    or not isinstance(manifest.get("requirements_lock"), str)
                ):
                    raise DefinitionError(
                        "Builder returned a different source/runtime/provider identity"
                    )
                release_id = ReleaseStore(self.root).save(manifest)
                with OperationStore(self.root) as store:
                    store.finish(
                        operation["id"],
                        "succeeded",
                        result={"release_id": release_id, "manifest": manifest},
                        release_id=release_id,
                    )
            else:
                self.test(operation, executor, control, load(root / "rebeca.yaml"))
        except Cancelled:
            with OperationStore(self.root) as store:
                store.finish(operation["id"], "cancelled")
        except FixtureFailure as exc:
            with OperationStore(self.root) as store:
                store.finish(operation["id"], "failed", error=str(exc))
        except Exception as exc:
            with OperationStore(self.root) as store:
                current = store.read(operation["id"])
                uncertain = current["phase"] not in {"starting", "checking_source"}
                status = "interrupted" if uncertain else "failed"
                # Provider exceptions may contain private configuration. Show type + durable phase.
                message = (
                    str(exc)[:2000]
                    if isinstance(exc, DefinitionError)
                    else f"{type(exc).__name__} during {current['phase']}. Inspect provider resources before retrying."
                )
                store.finish(operation["id"], status, error=message)
        finally:
            if control:
                control.stopped.set()
                if control.monitor.ident:
                    control.monitor.join(timeout=2)

    def test(self, operation, executor, control, spec):
        from .connections import Principal

        events = operation["payload"]["events"]
        result = {
            "events": [],
            "fixture_only": True,
            "checks": {
                "structure": {
                    "status": "passed",
                    "message": "The pinned source passed static project checks.",
                },
                "execution": {"status": "not_run", "action_events": 0},
                "behaviour": {
                    "status": "not_run",
                    "assertions": sum(assertion_count(e) for e in events),
                    "checked_assertions": 0,
                },
            },
            "coverage": {"completed_actions": [], "unexecuted_actions": sorted(spec["actions"])},
        }
        completed_actions = set()

        def save_result():
            with OperationStore(self.root) as store, store.db:
                store.db.execute(
                    "UPDATE compute_operations SET result=?,updated=? WHERE id=?",
                    (json.dumps(result), time.time(), operation["id"]),
                )

        save_result()
        for index, event in enumerate(events):
            control.phase("testing_event", event_index=index, event_id=event["event_id"])
            service = ExecutionService(
                self.root,
                FixtureExecutor(executor, event["records"]),
                scientific=FixtureScience(event["records"]),
            )
            try:
                ui = service.binding(operation["id"], spec)
                button = next(
                    (
                        c
                        for c in flatten(page_components(spec, ui["page"]))
                        if c["id"] == event["button_id"] and c["type"] == "button"
                    ),
                    None,
                )
                if button is None:
                    raise FixtureFailure(
                        f"Event {index + 1}: button {event['button_id']} is unavailable on page {ui['page']}"
                    )
                try:
                    validate_inputs(
                        list(flatten(page_components(spec, ui["page"]))), event["inputs"]
                    )
                    action = button.get("flow", button.get("action"))
                    if spec.get("scientific", {}).get("action") == action:
                        FixtureScience(event["records"]).authorize(
                            spec, action, event["inputs"], None
                        )
                except DefinitionError as exc:
                    raise FixtureFailure(f"Event {index + 1}: {exc}") from exc
                receipt = service.invoke(
                    operation["release_id"],
                    button.get("flow", button.get("action")),
                    operation["id"],
                    event["event_id"],
                    event["inputs"],
                    principal=Principal("fixture", operation["release_id"], "fixture"),
                )
                with OperationStore(self.root) as store:
                    store.phase(
                        operation["id"], "checking_event_result", execution_id=receipt["id"]
                    )
                after = service.binding(operation["id"], spec)
                output = receipt["result"] or {}
                execution_failures, assertion_failures = [], []
                if receipt["status"] != "succeeded":
                    execution_failures.append(receipt.get("error") or "Execution did not succeed")
                    if receipt["status"] in {"running", "interrupted", "cancel_requested"}:
                        cleanup = service.recover(
                            receipt["id"],
                            cancel=True,
                            note="Stop unsuccessful isolated fixture execution",
                        )
                        if cleanup["status"] != "cancelled":
                            raise DefinitionError(
                                "Fixture execution termination is unresolved; inspect its receipt"
                            )
                if event.get("expect_page") is not None and after["page"] != event["expect_page"]:
                    assertion_failures.append(
                        f"Expected page {event['expect_page']}; got {after['page']}"
                    )
                for kind, actual in (
                    ("expect_updates", output.get("updates", {})),
                    ("expect_state", after["state"]),
                ):
                    for key, expected in event[kind].items():
                        if key not in actual or not equal_json(actual[key], expected):
                            assertion_failures.append(
                                f"{kind}.{key}: expected {json.dumps(expected)[:500]}; got {json.dumps(actual.get(key))[:500]}"
                            )
                failures = execution_failures + assertion_failures
                execution = result["checks"]["execution"]
                if receipt.get("activity_kind") == "run":
                    execution["action_events"] += 1
                    execution["status"] = "failed" if execution_failures else "passed"
                elif execution_failures:
                    execution["status"] = "failed"
                behaviour = result["checks"]["behaviour"]
                if not execution_failures:
                    behaviour["checked_assertions"] += assertion_count(event)
                if execution_failures:
                    behaviour["status"] = "blocked"
                elif assertion_failures:
                    behaviour["status"] = "failed"
                elif index == len(events) - 1 and behaviour["assertions"]:
                    behaviour["status"] = "passed"
                if receipt["status"] == "succeeded":
                    if action in spec["actions"]:
                        completed_actions.add(action)
                    for step in output.get("trace", []):
                        step_node = (
                            spec.get("flows", {})
                            .get(step["flow"], {})
                            .get("nodes", {})
                            .get(step["node"], {})
                        )
                        if step_node.get("type") == "action":
                            completed_actions.add(step_node["action"])
                result["coverage"] = {
                    "completed_actions": sorted(completed_actions),
                    "unexecuted_actions": sorted(set(spec["actions"]) - completed_actions),
                }
                result["events"].append(
                    {
                        "index": index,
                        "event_id": event["event_id"],
                        "button_id": event["button_id"],
                        "execution_id": receipt["id"],
                        "status": "failed" if failures else "succeeded",
                        "page": after["page"],
                        "state": after["state"],
                        "updates": output.get("updates", {}),
                        "logs": output.get("logs", ""),
                        "trace": output.get("trace", []),
                        "failures": failures,
                        "execution_failures": execution_failures,
                        "assertion_failures": assertion_failures,
                    }
                )
                save_result()
                control.check()
                if failures:
                    raise FixtureFailure(
                        f"Event {index + 1} ({event['event_id']}) failed: " + "; ".join(failures)
                    )
            finally:
                service.close()
        with OperationStore(self.root) as store:
            store.finish(operation["id"], "succeeded", result=result)
