"""Single-owner local workflow launcher with installation-scoped, pinned Canvas bindings."""

import hashlib
import json
import os
import shutil
import sqlite3
import threading
import tempfile
from pathlib import Path

import yaml

from .benchling import render
from .model import DefinitionError, UniqueLoader, load
from .runtime import LocalRuntime
from .registry import RegistryStore, SQLiteRegistry
from .webhooks import WebhookError

RUNTIME_VERSION = "0.0.1"
SELECTOR = "rebeca-workflow"
OPEN = "rebeca-open"


def _project_files(root):
    for directory, folders, names in os.walk(root):
        if any((Path(directory) / f).is_symlink() for f in folders):
            raise DefinitionError("Workflow projects cannot contain symlinks")
        folders[:] = sorted(f for f in folders if not f.startswith(".") and f != "__pycache__")
        for name in sorted(names):
            path = Path(directory) / name
            if name.startswith(".") or path.suffix == ".pyc":
                continue
            if path.is_symlink() or any(
                (root / p).is_symlink() for p in path.relative_to(root).parents if p != Path(".")
            ):
                raise DefinitionError("Workflow projects cannot contain symlinks")
            yield path


def _digest(root):
    digest = hashlib.sha256()
    for path in _project_files(root):
        relative = path.relative_to(root).as_posix().encode()
        data = path.read_bytes()
        digest.update(len(relative).to_bytes(8, "big") + relative)
        digest.update(len(data).to_bytes(8, "big") + data)
    return digest.hexdigest()


def _validate_project(path):
    load(path)  # AST validation only; never import action code here.
    from .source_contract import project_files_contract

    project_files_contract(path.parent, _project_files(path.parent))


def publish(path, revisions):
    path = path.resolve()
    if path.name != "rebeca.yaml":
        raise DefinitionError("Workflow source must be named rebeca.yaml")
    _validate_project(path)
    # Ignore the retired layout artifact for new publications, without changing
    # hashing/verification of already published immutable revisions.
    if (path.parent / "rebeca.editor.json").exists():
        with tempfile.TemporaryDirectory(prefix="rebeca-source-") as directory:
            clean = Path(directory)
            for source in _project_files(path.parent):
                relative = source.relative_to(path.parent)
                if relative.as_posix() == "rebeca.editor.json":
                    continue
                target = clean / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
            return publish(clean / "rebeca.yaml", revisions)
    revision = _digest(path.parent)
    target = revisions / revision
    if not target.exists():
        revisions.mkdir(parents=True, exist_ok=True)
        temporary = Path(tempfile.mkdtemp(prefix=".pending-", dir=revisions))
        try:
            for source in _project_files(path.parent):
                destination = temporary / source.relative_to(path.parent)
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, destination)
            if _digest(temporary) != revision:
                raise DefinitionError("Workflow source changed during publication")
            _validate_project(temporary / "rebeca.yaml")
            try:
                temporary.rename(target)
            except OSError:
                if not target.is_dir() or _digest(target) != revision:
                    raise
        finally:
            if temporary.exists():
                shutil.rmtree(temporary)
    if _digest(target) != revision:
        raise DefinitionError("Pinned workflow source was modified")
    return revision


class WorkflowRouter:
    """One trusted installation, one local owner; no hosting dependency."""

    def __init__(self, catalog, installation, state_dir, *, registry: RegistryStore | None = None):
        import fcntl

        self.installation = installation
        self.state_dir = Path(state_dir).resolve()
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.owner = (self.state_dir / "router.owner").open("a")
        try:
            fcntl.flock(self.owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            self.owner.close()
            raise DefinitionError("Workflow router state already has an owner") from None
        self.lock = threading.RLock()
        self.runtimes = {}
        self.db = None
        self.registry = registry
        self.owns_registry = registry is None
        try:
            if self.registry is None:
                self.registry = SQLiteRegistry(self.state_dir / "registry.sqlite3")
            document = (
                yaml.load(Path(catalog).read_text(), Loader=UniqueLoader)
                if catalog is not None
                else {"schema_version": 1, "workflows": []}
            )
            if (
                not isinstance(document, dict)
                or set(document) != {"schema_version", "workflows"}
                or type(document["schema_version"]) is not int
                or document["schema_version"] != 1
                or not isinstance(document["workflows"], list)
            ):
                raise DefinitionError(
                    "Expected workflow catalog schema_version: 1 and workflows list"
                )
            self.revisions = self.state_dir / "revisions"
            self.revisions.mkdir(exist_ok=True)
            imported = {}
            for item in document["workflows"]:
                if (
                    not isinstance(item, dict)
                    or set(item) != {"id", "name", "path", "users", "configuration_version"}
                    or any(
                        not isinstance(item[k], str) or not item[k].strip()
                        for k in ("id", "name", "path", "configuration_version")
                    )
                    or item["id"] in imported
                ):
                    raise DefinitionError("Invalid or duplicate workflow catalog entry")
                users = item["users"]
                if users != "*" and (
                    not isinstance(users, list)
                    or any(not isinstance(u, str) or not u for u in users)
                ):
                    raise DefinitionError("users must be '*' or a list of trusted user IDs")
                revision = publish(Path(catalog).resolve().parent / item["path"], self.revisions)
                imported[item["id"]] = {
                    "workflow_id": item["id"],
                    "name": item["name"],
                    "revision": revision,
                    "runtime_version": RUNTIME_VERSION,
                    "configuration_version": item["configuration_version"],
                    "users": users,
                }
            if len({d["name"] for d in imported.values()}) != len(imported):
                raise DefinitionError("Workflow display names must be unique")
            for deployment in imported.values():
                self.registry.register(
                    deployment["workflow_id"], deployment["name"], deployment["revision"]
                )
                self.registry.deploy(
                    installation.tenant_id,
                    installation.installation_id,
                    installation.app_definition_id,
                    deployment["workflow_id"],
                    deployment["revision"],
                    deployment["users"],
                    deployment["configuration_version"],
                )
            self.db = sqlite3.connect(self.state_dir / "bindings.sqlite3", check_same_thread=False)
            self.db.execute("PRAGMA synchronous=FULL")
            self.db.execute(
                "CREATE TABLE IF NOT EXISTS bindings (scope TEXT PRIMARY KEY, deployment TEXT NOT NULL)"
            )
            self.db.commit()
        except Exception:
            self.close()
            raise

    @property
    def catalog(self):
        i = self.installation
        return self.registry.deployments(i.tenant_id, i.installation_id, i.app_definition_id)

    def close(self):
        for runtime in self.runtimes.values():
            runtime.close()
        self.runtimes.clear()
        if self.db is not None:
            self.db.close()
            self.db = None
        if self.owns_registry and self.registry is not None:
            self.registry.close()
        self.owner.close()

    def _key(self, event):
        i = self.installation
        if (
            (event.tenant_id, event.installation_id) != (i.tenant_id, i.installation_id)
            or event.feature_id not in i.feature_ids
            or not event.canvas_id
        ):
            raise WebhookError("Workflow event does not match the trusted installation/Canvas")
        return json.dumps(
            [
                event.tenant_id,
                event.installation_id,
                i.app_definition_id,
                event.feature_id,
                event.canvas_id,
            ]
        )

    def _allowed(self, deployment, event):
        current = self.catalog.get(deployment["workflow_id"])
        return current is not None and (
            current["users"] == "*" or event.user_id in current["users"]
        )

    def binding(self, event):
        with self.lock:
            row = self.db.execute(
                "SELECT deployment FROM bindings WHERE scope=?", (self._key(event),)
            ).fetchone()
            return json.loads(row[0]) if row else None

    def _runtime(self, event, deployment):
        if not self._allowed(deployment, event):
            raise WebhookError("Workflow is not authorized for this installation/user")
        revision = deployment["revision"]
        if (
            not isinstance(revision, str)
            or len(revision) != 64
            or any(c not in "0123456789abcdef" for c in revision)
            or deployment["runtime_version"] != RUNTIME_VERSION
        ):
            raise DefinitionError("Invalid or unsupported saved workflow revision")
        root = self.revisions / revision
        if not root.exists() or _digest(root) != revision:
            raise DefinitionError("Pinned workflow source is missing or modified")
        key = json.dumps(
            [
                self._key(event),
                revision,
                deployment["runtime_version"],
                deployment["configuration_version"],
            ]
        )
        if key not in self.runtimes:
            state_db = (
                self.state_dir / "runtime" / (hashlib.sha256(key.encode()).hexdigest() + ".sqlite3")
            )
            self.runtimes[key] = LocalRuntime(root / "rebeca.yaml", state_db=state_db)
        return self.runtimes[key]

    def for_event(self, event):
        with self.lock:
            self._key(event)
            bound = self.binding(event)
            if bound:
                return _Bound(self._runtime(event, bound), event)
            return _Launcher(self, event)

    def select(self, event, workflow_id):
        with self.lock:
            deployment = self.catalog.get(workflow_id)
            if deployment is None or not self._allowed(deployment, event):
                raise WebhookError("Workflow is not authorized for this installation/user")
            key = self._key(event)
            old = self.binding(event)
            if old and old["workflow_id"] != workflow_id:
                raise WebhookError("Canvas is already bound to a workflow revision")
            # Verify source and open the runtime before committing the choice.
            runtime = self._runtime(event, old or deployment)
            with self.db:
                self.db.execute(
                    "INSERT OR IGNORE INTO bindings VALUES (?, ?)",
                    (key, json.dumps(old or deployment, sort_keys=True)),
                )
            return runtime.snapshot(event.interaction({})["canvas_id"])


class _Bound:
    def __init__(self, runtime, event):
        self.runtime, self.event, self.spec = runtime, event, runtime.spec

    def initial_canvas(self):
        key = json.dumps([self.event.tenant_id, self.event.installation_id, self.event.canvas_id])
        return self.runtime.snapshot(key)["canvas"]

    def dispatch(self, event):
        return self.runtime.dispatch(event)

    def wait_jobs(self):
        return self.runtime.wait_jobs()

    def snapshot(self, canvas_id):
        return self.runtime.snapshot(canvas_id)


class _Launcher:
    def __init__(self, router, event):
        self.router, self.event = router, event
        # Each launcher is scoped to the authenticated event, never a user-supplied tenant.
        self.choices = {
            d["name"]: d["workflow_id"]
            for d in router.catalog.values()
            if router._allowed(d, event)
        }
        components = [{"id": "rebeca-title", "type": "text", "text": "Choose a REBeCA workflow."}]
        if self.choices:
            components += [
                {
                    "id": SELECTOR,
                    "type": "select",
                    "label": "Workflow",
                    "options": list(self.choices),
                },
                {"id": OPEN, "type": "button", "label": "Open workflow", "action": "open"},
            ]
        else:
            components[0]["text"] = "No workflows are available for this installation/user."
        self.spec = {
            "schema_version": 1,
            "name": "REBeCA workflows",
            "actions": {},
            "canvas": {"components": components},
        }

    def initial_canvas(self):
        return render(self.spec)

    def dispatch(self, event):
        if event["button_id"] != OPEN:
            raise WebhookError("Select and open a workflow before using its actions")
        choice = event["inputs"].get(SELECTOR)
        if not isinstance(choice, str) or choice not in self.choices:
            raise WebhookError("Choose an authorized workflow")
        snapshot = self.router.select(self.event, self.choices[choice])
        return {"canvas": snapshot["canvas"]}
