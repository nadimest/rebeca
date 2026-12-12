"""Resumable exact-commit CI releases using the normal compute/deployment services."""

import json
from contextlib import closing
import sqlite3
import time
from pathlib import Path

from .authoring import DraftError, DraftStore, PublicationService, validate_source
from .git_adapter import GitAdapter, GitService, record_origin
from .model import load
from .authoring import materialize
from .releases import identity, runtime_fingerprint
from .service import process_lock


def import_commit(root, project_id, name, tags, repository, subdirectory, snapshot):
    """CI refuses to overwrite a draft changed independently of its Git base."""
    with closing(DraftStore(root / "drafts.sqlite3")) as store:
        git = GitService(store)
        try:
            draft = store.read(project_id)
        except DraftError as exc:
            if exc.code != "not_found":
                raise
            draft = store.create(project_id, name, snapshot["files"], tags)
        with store._edit(project_id, draft["version"]):
            row = store.db.execute(
                "SELECT * FROM git_sources WHERE workflow_id=?", (project_id,)
            ).fetchone()
            if row and (
                Path(row["repository"]).resolve() != Path(repository).resolve()
                or row["subdirectory"] != subdirectory
            ):
                raise ValueError("CI checkout differs from the project's registered Git source")
            base = json.loads(row["base_files"]) if row else None
            if draft["files"] != snapshot["files"] and (base is None or draft["files"] != base):
                raise ValueError(
                    "Draft has independent changes; commit or reconcile them before CI"
                )
            store.db.execute(
                "UPDATE authoring_drafts SET files=?,version=version+1 WHERE workflow_id=?",
                (json.dumps(snapshot["files"]), project_id),
            )
            store.db.execute(
                "INSERT OR REPLACE INTO git_sources VALUES (?,?,?,?,?,?)",
                (
                    project_id,
                    str(Path(repository).resolve()),
                    subdirectory,
                    snapshot["commit"],
                    snapshot["commit"],
                    json.dumps(snapshot["files"]),
                ),
            )
        draft = store.read(project_id)
        origin = git.provenance(project_id)
        publisher = PublicationService(root)
        try:
            publication = store.publish(project_id, draft["version"], publisher)
            record_origin(publisher, publication["revision"], project_id, origin)
        finally:
            publisher.close()
        return {**publication, "version": draft["version"], "git": origin}


def run_pipeline(args, *, executor_factory=None):
    root = Path(args.state_dir).resolve()
    snapshot = GitAdapter(args.repository).snapshot(args.ref, args.subdirectory)
    validation = validate_source(snapshot["files"])
    if not validation["valid"]:
        return {"status": "invalid", "validation": validation}
    events = json.loads(args.events.read_text()) if args.events else None
    if events:
        from .compute import validate_events

        with materialize(snapshot["files"]) as path:
            events = validate_events(events, load(path))
    if args.events and (not args.build or not events):
        raise ValueError("Fixture tests require --build and nonempty synthetic events")
    if args.deploy and (not args.build or not events):
        raise ValueError("Deployment requires --build and --events")
    if args.deploy and any(
        v is None for v in (args.target_version, args.deployment_version, args.users, args.note)
    ):
        raise ValueError("Deployment requires reviewed target/deployment versions, users and note")
    request_id = args.request_id or "ci-" + snapshot["commit"][:24]
    import re

    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", request_id):
        raise ValueError("Use a request ID of 1–64 letters, numbers, underscores or hyphens")
    if not 1 <= args.timeout <= 86400:
        raise ValueError("Pipeline timeout must be between 1 and 86400 seconds")
    root.mkdir(parents=True, exist_ok=True)
    digest = identity(
        {
            "commit": snapshot["commit"],
            "project": args.project_id,
            "repository": str(Path(args.repository).resolve()),
            "subdirectory": args.subdirectory,
            "publish": args.publish,
            "build": args.build,
            "events": events,
            "target": args.deploy,
            "target_version": args.target_version,
            "deployment_version": args.deployment_version,
            "users": args.users,
            "note": args.note,
            "app": args.app,
        }
    )
    db = sqlite3.connect(root / "pipelines.sqlite3", timeout=10)
    db.execute(
        "CREATE TABLE IF NOT EXISTS pipelines (project TEXT, request TEXT, digest TEXT, receipt TEXT, PRIMARY KEY(project,request))"
    )
    db.commit()
    worker = None
    try:
        with process_lock(root, "pipeline-" + identity(args.project_id)):
            row = db.execute(
                "SELECT digest,receipt FROM pipelines WHERE project=? AND request=?",
                (args.project_id, request_id),
            ).fetchone()
            if row and row[0] != digest:
                raise ValueError("Pipeline request ID already identifies different inputs")
            receipt = (
                json.loads(row[1])
                if row
                else {
                    "project_id": args.project_id,
                    "request_id": request_id,
                    "commit": snapshot["commit"],
                    "validation": validation,
                    "status": "validated",
                }
            )

            def save():
                with db:
                    db.execute(
                        "INSERT OR REPLACE INTO pipelines VALUES (?,?,?,?)",
                        (args.project_id, request_id, digest, json.dumps(receipt)),
                    )
                if args.output:
                    output = Path(args.output)
                    temporary = output.with_name(output.name + ".tmp")
                    temporary.write_text(json.dumps(receipt, indent=2) + "\n")
                    temporary.replace(output)

            save()
            if receipt["status"] in {"succeeded", "failed", "interrupted", "cancelled"}:
                return receipt
            if args.deploy and not receipt.get("deployment_preflight"):
                from .deployments import DeploymentStore, ChangeRequest, users, within_ceiling

                ChangeRequest(
                    request_id=request_id,
                    expected_target_version=args.target_version,
                    expected_deployment_version=args.deployment_version,
                    note=args.note,
                )
                with DeploymentStore(root) as targets:
                    target = targets.target(args.deploy)
                    current = targets.deployment(args.deploy, args.project_id)
                if (
                    not target["enabled"]
                    or target["modal_app"] != args.app
                    or target["version"] != args.target_version
                    or current["version"] != args.deployment_version
                    or not within_ceiling(users(args.users), target["user_ceiling"])
                    or not args.note.strip()
                ):
                    raise ValueError(
                        "Deployment review is stale or exceeds target access/provider policy"
                    )
                receipt["deployment_preflight"] = True
                save()
            if not (args.publish or args.build):
                receipt["status"] = "succeeded"
                save()
                return receipt
            if "revision" not in receipt:
                receipt.update(
                    import_commit(
                        root,
                        args.project_id,
                        args.name,
                        args.tag,
                        args.repository,
                        args.subdirectory,
                        snapshot,
                    )
                )
                receipt["status"] = "published"
                save()
            if args.build:
                from .compute import ComputeService, OperationStore
                from .compute_worker import ComputeWorker

                service = ComputeService(root)
                with OperationStore(root) as store:
                    policy = store.policy()
                if not policy["enabled"] or policy["app"] != args.app:
                    raise ValueError(
                        "Configure workspace compute allowances for this Modal app before CI"
                    )
                worker = ComputeWorker(
                    root, **({"executor_factory": executor_factory} if executor_factory else {})
                )
                worker.start()
                deadline = time.monotonic() + args.timeout

                def compute(kind, payload):
                    key = kind + "_operation"
                    if key not in receipt:
                        operation = service.submit(
                            args.project_id,
                            kind,
                            {
                                "request_id": request_id + "-" + kind,
                                "expected_runtime": runtime_fingerprint(),
                                "expected_policy_version": policy["version"],
                                "acknowledge_compute": True,
                                **payload,
                            },
                        )
                        receipt[key] = operation["id"]
                        save()
                    while True:
                        operation = service.read(args.project_id, receipt[key])
                        if operation["status"] not in {"queued", "running", "cancel_requested"}:
                            receipt[kind] = operation
                            if operation["status"] != "succeeded":
                                receipt["status"] = operation["status"]
                            save()
                            return operation
                        if time.monotonic() >= deadline:
                            receipt["status"] = "waiting"
                            save()
                            raise ValueError(
                                "Pipeline wait timed out; inspect the saved operation IDs before retrying"
                            )
                        time.sleep(0.2)

                built = compute("build", {"revision": receipt["revision"]})
                if built["status"] != "succeeded":
                    return receipt
                receipt["release_id"] = built["release_id"]
                save()
                if events:
                    tested = compute(
                        "test", {"release_id": receipt["release_id"], "events": events}
                    )
                    if tested["status"] != "succeeded":
                        return receipt
                    receipt["test_id"] = tested["id"]
                    save()
            if args.deploy:
                from .deployments import DeploymentService

                receipt["deployment"] = DeploymentService(root).change(
                    args.project_id,
                    args.deploy,
                    "activate",
                    {
                        "request_id": request_id,
                        "expected_target_version": args.target_version,
                        "expected_deployment_version": args.deployment_version,
                        "note": args.note,
                        "release_id": receipt["release_id"],
                        "test_id": receipt["test_id"],
                        "users": args.users,
                    },
                )
            receipt["status"] = "succeeded"
            save()
            return receipt
    finally:
        if worker:
            worker.stop()
        db.close()
