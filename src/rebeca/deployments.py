"""Local release deployment policy, operator targets and audited versioned changes.

No app installation, secret provisioning, provider allocation or application import occurs here.
"""

import json
import re
import sqlite3
import time
import uuid
from pathlib import Path

from pydantic import Field, StrictInt

from .authoring_api import AuthoringFailure, AuthoringWorkspace, Inputs
from .canvas_client import validate_origin
from .dispatch import DispatchQueue
from .model import load
from .releases import PROFILE, ReleaseStore, identity, revision_root
from .webhooks import Installation, WebhookError

HASH = r"^[0-9a-f]{64}$"
IDENTITY = r"^[a-zA-Z0-9_-]{1,128}$"


def users(value):
    if value == "*":
        return value
    if (
        not isinstance(value, list)
        or not 1 <= len(value) <= 100
        or any(not isinstance(item, str) or not re.fullmatch(IDENTITY, item) for item in value)
    ):
        raise ValueError("Choose an explicit user allowlist or all users")
    return sorted(set(value))


def permitted(policy, user_id):
    return policy == "*" or user_id in policy


def within_ceiling(policy, ceiling):
    return ceiling == "*" or policy != "*" and set(policy) <= set(ceiling)


def installation_record(value, *, allow_loopback=False):
    if not isinstance(value, dict) or set(value) != {
        "tenant_id",
        "installation_id",
        "app_definition_id",
        "base_url",
        "feature_ids",
    }:
        raise ValueError("Invalid trusted installation record")
    for key in ("tenant_id", "installation_id", "app_definition_id"):
        if not isinstance(value[key], str) or not re.fullmatch(IDENTITY, value[key]):
            raise ValueError("Invalid installation identity")
    if (
        not isinstance(value["feature_ids"], list)
        or not value["feature_ids"]
        or any(
            not isinstance(f, str) or not re.fullmatch(IDENTITY, f) for f in value["feature_ids"]
        )
    ):
        raise ValueError("Configure explicit installation features")
    return Installation(
        **{
            **value,
            "base_url": validate_origin(value["base_url"], allow_loopback),
            "feature_ids": frozenset(value["feature_ids"]),
        }
    )


class ChangeRequest(Inputs):
    request_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,80}$")
    expected_target_version: StrictInt = Field(ge=1)
    expected_deployment_version: StrictInt = Field(ge=0)
    note: str = Field(min_length=1, max_length=500)


class ActivateRequest(ChangeRequest):
    release_id: str = Field(pattern=HASH)
    test_id: str = Field(pattern=r"^rebeca-op-[0-9a-f]{32}$")
    users: str | list[str]


class RollbackRequest(ActivateRequest):
    rollback_to: str = Field(pattern=r"^deployment-[0-9a-f]{32}$")


class DeploymentStore:
    def __init__(self, state_dir, *, db=None):
        self.root = Path(state_dir).resolve()
        self.queue = None
        if db is not None:
            self.db = db
            return
        self.queue = DispatchQueue(self.root)
        self.db = self.queue.db
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS deployment_targets (
                id TEXT PRIMARY KEY, name TEXT NOT NULL, version INTEGER NOT NULL,
                installation TEXT NOT NULL, feature_id TEXT NOT NULL, modal_app TEXT NOT NULL,
                user_ceiling TEXT NOT NULL, event_allowance INTEGER NOT NULL,
                scientific_policy TEXT, enabled INTEGER NOT NULL DEFAULT 1,
                route_key TEXT NOT NULL UNIQUE);
            CREATE TABLE IF NOT EXISTS release_deployments (
                target_id TEXT NOT NULL, project_id TEXT NOT NULL, version INTEGER NOT NULL,
                enabled INTEGER NOT NULL, release_id TEXT NOT NULL, users TEXT NOT NULL,
                test_id TEXT NOT NULL, updated REAL NOT NULL,
                PRIMARY KEY(target_id,project_id));
            CREATE TABLE IF NOT EXISTS deployment_changes (
                id TEXT PRIMARY KEY, target_id TEXT NOT NULL, project_id TEXT NOT NULL,
                request_id TEXT NOT NULL, request_hash TEXT NOT NULL, kind TEXT NOT NULL,
                snapshot TEXT NOT NULL, note TEXT NOT NULL, created REAL NOT NULL,
                UNIQUE(target_id,project_id,request_id));
            CREATE TABLE IF NOT EXISTS deployment_invocations (
                job_id TEXT PRIMARY KEY, target_id TEXT NOT NULL, project_id TEXT NOT NULL,
                created REAL NOT NULL);
            CREATE TABLE IF NOT EXISTS deployment_observations (
                target_id TEXT NOT NULL, kind TEXT NOT NULL, observed REAL NOT NULL,
                PRIMARY KEY(target_id,kind));
        """)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        if self.queue is not None:
            self.queue.close()

    def target(self, target_id, *, db=None, public=False):
        db = db or self.db
        row = db.execute("SELECT * FROM deployment_targets WHERE id=?", (target_id,)).fetchone()
        if row is None:
            raise AuthoringFailure("not_found", "Deployment target not found", 404)
        value = dict(row)
        value["installation"] = json.loads(value["installation"])
        value["user_ceiling"] = json.loads(value["user_ceiling"])
        value["enabled"] = bool(value["enabled"])
        value["events_reserved"] = db.execute(
            "SELECT count(*) FROM deployment_invocations WHERE target_id=?", (target_id,)
        ).fetchone()[0]
        value["events_remaining"] = max(0, value["event_allowance"] - value["events_reserved"])
        value["observations"] = {
            r[0]: r[1]
            for r in db.execute(
                "SELECT kind,observed FROM deployment_observations WHERE target_id=?", (target_id,)
            )
        }
        if public:
            value["scientific_configured"] = value.pop("scientific_policy") is not None
            value.pop("route_key")
        return value

    def targets(self):
        return [
            self.target(r[0], public=True)
            for r in self.db.execute("SELECT id FROM deployment_targets ORDER BY name,id")
        ]

    def configure(
        self,
        target_id,
        name,
        installation,
        feature_id,
        modal_app,
        user_ceiling,
        event_allowance,
        *,
        scientific_policy=None,
        enabled=True,
        allow_loopback=False,
        expected_version=None,
        prepare=None,
    ):
        if (
            not re.fullmatch(IDENTITY, target_id)
            or not isinstance(name, str)
            or not 1 <= len(name.strip()) <= 200
        ):
            raise ValueError("Supply a bounded target ID and display name")
        record = installation_record(installation, allow_loopback=allow_loopback)
        if feature_id not in record.feature_ids or not re.fullmatch(
            r"[a-zA-Z0-9_-]{1,64}", modal_app
        ):
            raise ValueError("Choose a configured feature and Modal app")
        if type(event_allowance) is not int or not 0 <= event_allowance <= 100000:
            raise ValueError("Invocation allowance must be between 0 and 100000")
        ceiling = users(user_ceiling)
        if scientific_policy is not None:
            scientific_policy = str(Path(scientific_policy).resolve(strict=True))
        data = {**installation, "base_url": record.base_url, "feature_ids": [feature_id]}
        key = identity(
            [
                record.tenant_id,
                record.installation_id,
                record.app_definition_id,
                record.base_url,
                feature_id,
            ]
        )
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            old = self.db.execute(
                "SELECT * FROM deployment_targets WHERE id=?", (target_id,)
            ).fetchone()
            if expected_version is not None and expected_version != (old["version"] if old else 0):
                raise AuthoringFailure("conflict", "Connection changed; reload setup", 409)
            if old and (
                old["route_key"] != key
                or old["modal_app"] != modal_app
                or old["scientific_policy"] != scientific_policy
            ):
                raise ValueError(
                    "Installation/feature/Modal identity and policy path are immutable; rotate policy contents in place"
                )
            if self.db.execute(
                "SELECT id FROM deployment_targets WHERE route_key=? AND id<>?", (key, target_id)
            ).fetchone():
                raise ValueError("This installation/feature already belongs to another target")
            reserved = self.db.execute(
                "SELECT count(*) FROM deployment_invocations WHERE target_id=?", (target_id,)
            ).fetchone()[0]
            if event_allowance < reserved:
                raise ValueError("Allowance cannot be lower than existing reservations")
            version = (old["version"] if old else 0) + 1
            self.db.execute(
                "INSERT INTO deployment_targets VALUES (?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name,version=excluded.version,user_ceiling=excluded.user_ceiling,event_allowance=excluded.event_allowance,scientific_policy=excluded.scientific_policy,enabled=excluded.enabled",
                (
                    target_id,
                    name.strip(),
                    version,
                    json.dumps(data),
                    feature_id,
                    modal_app,
                    json.dumps(ceiling),
                    event_allowance,
                    scientific_policy,
                    int(enabled),
                    key,
                ),
            )
            if prepare:
                prepare(self.db)
        return self.target(target_id, public=True)

    def deployment(self, target_id, project_id, *, db=None):
        row = (
            (db or self.db)
            .execute(
                "SELECT * FROM release_deployments WHERE target_id=? AND project_id=?",
                (target_id, project_id),
            )
            .fetchone()
        )
        if row is None:
            return {
                "target_id": target_id,
                "project_id": project_id,
                "version": 0,
                "enabled": False,
                "release_id": None,
                "users": None,
                "test_id": None,
            }
        return {**dict(row), "enabled": bool(row["enabled"]), "users": json.loads(row["users"])}

    def authorize(self, target_id, project_id, user_id, *, db=None):
        target = self.target(target_id, db=db)
        deployment = self.deployment(target_id, project_id, db=db)
        if (
            not target["enabled"]
            or not deployment["enabled"]
            or not permitted(target["user_ceiling"], user_id)
            or not permitted(deployment["users"], user_id)
        ):
            raise WebhookError("Project is disabled or not authorized for this target/user")
        return deployment

    def catalog(self, target_id, user_id):
        target = self.target(target_id)
        if not target["enabled"] or not permitted(target["user_ceiling"], user_id):
            return []
        result = []
        for row in self.db.execute(
            "SELECT project_id FROM release_deployments WHERE target_id=? AND enabled=1 ORDER BY project_id",
            (target_id,),
        ):
            deployment = self.deployment(target_id, row[0])
            if permitted(deployment["users"], user_id):
                result.append(deployment)
        return result

    def observe(self, target_id, kind):
        with self.db:
            self.db.execute(
                "INSERT INTO deployment_observations VALUES (?,?,?) ON CONFLICT(target_id,kind) DO UPDATE SET observed=excluded.observed",
                (target_id, kind, time.time()),
            )


class DeploymentService:
    def __init__(self, state_dir):
        self.root = Path(state_dir).resolve()

    def release(self, project_id, release_id, target):
        from .compute import ComputeService

        release = ReleaseStore(self.root).read(release_id)
        ComputeService(self.root).check_revision(project_id, release["source_revision"])
        if (
            release.get("provider") != "modal"
            or release.get("app") != target["modal_app"]
            or release.get("profile") != PROFILE
        ):
            raise ValueError("Release does not match the target Modal app and resource profile")
        spec = load(revision_root(self.root, release["source_revision"]) / "rebeca.yaml")
        if spec.get("scientific") and not target.get("scientific_policy"):
            raise ValueError(
                "This release requires an operator-configured scientific broker policy"
            )
        return release, spec

    def passed_test(self, project_id, release_id, test_id=None):
        from .fixture_contract import passed_behaviour

        path = self.root / "compute.sqlite3"
        if not path.exists():
            raise ValueError("Run a successful isolated fixture test before deployment")
        with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as db:
            db.row_factory = sqlite3.Row
            rows = db.execute(
                "SELECT id,result,created FROM compute_operations WHERE project_id=? AND release_id=? AND kind='test' AND status='succeeded' AND (? IS NULL OR id=?) ORDER BY created DESC",
                (project_id, release_id, test_id, test_id),
            ).fetchall()
        for row in rows:
            result = json.loads(row["result"]) if row["result"] else {}
            if passed_behaviour(result):
                return {"id": row["id"], "created": row["created"], "events": len(result["events"])}
        raise ValueError(
            "Choose a successful isolated test receipt with assertions and required action execution for this exact release"
        )

    def review(self, project_id, target_id=None):
        draft = AuthoringWorkspace(self.root).call("read", project_id)
        with DeploymentStore(self.root) as store:
            targets = store.targets()
            if not targets:
                return {
                    "project_id": project_id,
                    "targets": [],
                    "releases": [],
                    "history": [],
                    "pins": [],
                }
            target_id = target_id or targets[0]["id"]
            private = store.target(target_id)
            target = store.target(target_id, public=True)
            deployment = store.deployment(target_id, project_id)
            history = [
                {**dict(r), "snapshot": json.loads(r["snapshot"])}
                for r in store.db.execute(
                    "SELECT id,kind,snapshot,note,created FROM deployment_changes WHERE target_id=? AND project_id=? ORDER BY created DESC LIMIT 100",
                    (target_id, project_id),
                )
            ]
            pins = [
                dict(r)
                for r in store.db.execute(
                    "SELECT scope,canvas_id,feature_id,release_id,selected_by,created FROM release_bindings WHERE target_id=? AND project_id=? ORDER BY created DESC LIMIT 100",
                    (target_id, project_id),
                )
            ]
        releases = []
        for path in sorted((self.root / "releases").glob("*.json")):
            try:
                release, spec = self.release(project_id, path.stem, private)
                test = self.passed_test(project_id, path.stem)
                releases.append(
                    {
                        "release_id": path.stem,
                        "manifest": release,
                        "test": test,
                        "scientific": spec.get("scientific"),
                    }
                )
            except (AuthoringFailure, ValueError, OSError, KeyError):
                continue
        return {
            "project_id": project_id,
            "name": draft["name"],
            "targets": targets,
            "target": target,
            "deployment": deployment,
            "releases": releases,
            "history": history,
            "pins": pins,
        }

    def change(self, project_id, target_id, kind, data):
        model = {
            "activate": ActivateRequest,
            "disable": ChangeRequest,
            "rollback": RollbackRequest,
        }.get(kind)
        if model is None:
            raise ValueError("Unknown deployment change")
        data = model(**data).model_dump()
        if not data["note"].strip():
            raise ValueError("Supply a deployment review note")
        digest = identity({"kind": kind, "data": data})
        with DeploymentStore(self.root) as store, store.db:
            store.db.execute("BEGIN IMMEDIATE")
            old = store.db.execute(
                "SELECT request_hash,snapshot,id FROM deployment_changes WHERE target_id=? AND project_id=? AND request_id=?",
                (target_id, project_id, data["request_id"]),
            ).fetchone()
            if old:
                if old["request_hash"] != digest:
                    raise AuthoringFailure(
                        "conflict",
                        "Request ID already identifies a different deployment change",
                        409,
                    )
                return {"change_id": old["id"], "deployment": json.loads(old["snapshot"])}
            target = store.target(target_id)
            current = store.deployment(target_id, project_id)
            if (
                target["version"] != data["expected_target_version"]
                or current["version"] != data["expected_deployment_version"]
            ):
                raise AuthoringFailure(
                    "conflict", "Target or deployment changed; refresh the review", 409
                )
            if kind != "disable":
                if not target["enabled"]:
                    raise ValueError("The operator disabled this target")
                selected_users = users(data["users"])
                if not within_ceiling(selected_users, target["user_ceiling"]):
                    raise ValueError("Users exceed the operator-configured access ceiling")
                self.release(project_id, data["release_id"], target)
                self.passed_test(project_id, data["release_id"], data["test_id"])
                if kind == "rollback":
                    previous = store.db.execute(
                        "SELECT snapshot,kind FROM deployment_changes WHERE id=? AND project_id=? AND target_id=?",
                        (data["rollback_to"], project_id, target_id),
                    ).fetchone()
                    if (
                        previous is None
                        or previous["kind"] not in {"activate", "rollback"}
                        or json.loads(previous["snapshot"])["release_id"] != data["release_id"]
                    ):
                        raise ValueError(
                            "Rollback must select a release previously activated on this project/target"
                        )
            elif current["version"] == 0:
                raise ValueError("No deployment exists to disable")
            else:
                selected_users = current["users"]
            snapshot = {
                "target_id": target_id,
                "project_id": project_id,
                "version": current["version"] + 1,
                "enabled": kind != "disable",
                "release_id": data.get("release_id", current["release_id"]),
                "users": selected_users,
                "test_id": data.get("test_id", current["test_id"]),
                "updated": time.time(),
            }
            store.db.execute(
                "INSERT INTO release_deployments VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(target_id,project_id) DO UPDATE SET version=excluded.version,enabled=excluded.enabled,release_id=excluded.release_id,users=excluded.users,test_id=excluded.test_id,updated=excluded.updated",
                (
                    target_id,
                    project_id,
                    snapshot["version"],
                    int(snapshot["enabled"]),
                    snapshot["release_id"],
                    json.dumps(selected_users),
                    snapshot["test_id"],
                    snapshot["updated"],
                ),
            )
            change_id = "deployment-" + uuid.uuid4().hex
            store.db.execute(
                "INSERT INTO deployment_changes VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    change_id,
                    target_id,
                    project_id,
                    data["request_id"],
                    digest,
                    kind,
                    json.dumps(snapshot),
                    data["note"],
                    time.time(),
                ),
            )
            return {"change_id": change_id, "deployment": snapshot}
