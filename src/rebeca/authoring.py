"""Local authoring services shared by future transports; never execute project code."""

import json
import sqlite3
import tempfile
from contextlib import contextmanager
from pathlib import Path, PurePosixPath

import yaml

from .model import DefinitionError
from .registry import SQLiteRegistry, required
from .workflows import _digest, _validate_project, publish


class DraftError(DefinitionError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def project_tags(values):
    """Flat workspace labels; never paths or application source."""
    if not isinstance(values, list) or len(values) > 20:
        raise DraftError("invalid_tags", "Supply up to 20 tags")
    tags, seen = [], set()
    for value in values:
        if (
            not isinstance(value, str)
            or not 1 <= len(value.strip()) <= 40
            or any(ord(c) < 32 or ord(c) == 127 for c in value)
            or "," in value
        ):
            raise DraftError("invalid_tags", "Tags use 1–40 characters without commas or controls")
        value = value.strip()
        if value.casefold() not in seen:
            tags.append(value)
            seen.add(value.casefold())
    return tags


def source_files(files):
    """Accept a bounded text-only project, without filesystem paths from callers."""
    if not isinstance(files, dict) or not files or len(files) > 100:
        raise DraftError("invalid_source", "Supply between 1 and 100 source files")
    # Layout is a browser preference, never application source. Discard the old artifact.
    files = {name: content for name, content in files.items() if name != "rebeca.editor.json"}
    if not files:
        raise DraftError("invalid_source", "Supply application source files")
    total = 0
    for name, content in files.items():
        if not isinstance(name, str) or not name or len(name) > 240:
            raise DraftError("invalid_path", "Invalid source path")
        parts = name.split("/")
        if (
            PurePosixPath(name).is_absolute()
            or "\\" in name
            or ":" in name
            or any(p in {"", ".", "..", "__pycache__"} or p.startswith(".") for p in parts)
            or any(ord(c) < 32 for c in name)
        ):
            raise DraftError("invalid_path", f"Unsupported source path: {name}")
        if not isinstance(content, str):
            raise DraftError("invalid_source", "Source contents must be text")
        try:
            size = len(content.encode("utf-8"))
        except UnicodeError as exc:
            raise DraftError("invalid_source", "Source must be valid UTF-8") from exc
        if size > 256 * 1024:
            raise DraftError("source_limit", "A source file exceeds 256 KiB")
        total += size
        if any("/".join(parts[:i]) in files for i in range(1, len(parts))):
            raise DraftError("invalid_path", "A source file cannot also be a directory")
    if total > 1024 * 1024:
        raise DraftError("source_limit", "Project exceeds 1 MiB")
    return dict(files)


@contextmanager
def materialize(files):
    files = source_files(files)
    with tempfile.TemporaryDirectory(prefix="rebeca-draft-") as directory:
        root = Path(directory)
        for name, content in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        yield root / "rebeca.yaml"


def validate_source(files):
    """Structural diagnostics only: package builds and Python imports never run."""
    try:
        with materialize(files) as path:
            _validate_project(path)
            from .model import load
            from .test_guidance import test_plan

            plan = test_plan(path.parent, load(path))
    except (ValueError, TypeError, SyntaxError, OSError, yaml.YAMLError) as exc:
        file = getattr(exc, "file", None)
        line = getattr(exc, "line", None)
        column = getattr(exc, "column", None)
        if isinstance(exc, SyntaxError):
            file, line, column = exc.filename or "actions.py", exc.lineno, exc.offset
        elif isinstance(exc, yaml.YAMLError):
            file = "rebeca.yaml"
            mark = getattr(exc, "problem_mark", None)
            if mark:
                line, column = mark.line + 1, mark.column + 1
        elif isinstance(exc, FileNotFoundError):
            file = Path(exc.filename).name
        elif isinstance(exc, DefinitionError) and file is None:
            file = "rebeca.yaml"
        return {
            "valid": False,
            "checks": [
                {
                    "id": "structure",
                    "status": "failed",
                    "message": "Repair the static diagnostics before building or running.",
                },
                {
                    "id": "execution",
                    "status": "not_run",
                    "message": "Python has not been imported or executed.",
                },
                {
                    "id": "behaviour",
                    "status": "not_run",
                    "message": "Expected results have not been tested.",
                },
            ],
            "diagnostics": [
                {
                    "code": getattr(exc, "code", "invalid_structure"),
                    "message": str(exc),
                    "file": file,
                    "line": line,
                    "column": column,
                }
            ],
        }
    return {
        "valid": True,
        "diagnostics": [],
        "checks": [
            {
                "id": "structure",
                "status": "passed",
                "message": "Declaration, Python syntax/handler contracts and dependency metadata passed static checks.",
            },
            {
                "id": "execution",
                "status": "not_run",
                "message": "Build and run a release in the isolated test runner to check imports, runtime bindings and output contracts.",
            },
            {
                "id": "behaviour",
                "status": "not_run",
                "message": "Run reviewed scenarios with independently chosen expected results. Static validity does not establish numerical correctness.",
            },
        ],
        "test_plan": plan,
    }


def prepare_publication(files):
    """Return the canonical immutable source and its existing runtime revision hash.

    Storage adapters can persist this snapshot without copying publication rules
    or importing application Python. The local publication path remains unchanged.
    """
    with materialize(files) as path, tempfile.TemporaryDirectory(prefix="rebeca-source-") as root:
        revision = publish(path, Path(root))
        snapshot = Path(root) / revision
        return {
            "revision": revision,
            "files": {
                item.relative_to(snapshot).as_posix(): item.read_bytes().decode("utf-8")
                for item in sorted(snapshot.rglob("*"))
                if item.is_file()
            },
        }


class PublicationService:
    """Existing local registry/publication behavior, independent of CLI parsing."""

    def __init__(self, state_dir):
        self.state_dir = Path(state_dir)
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.registry = SQLiteRegistry(self.state_dir / "registry.sqlite3")

    def close(self):
        self.registry.close()

    def publish_project(self, path, workflow_id, name):
        required(workflow_id)
        required(name)
        path = Path(path)
        revision = publish(
            path / "rebeca.yaml" if path.is_dir() else path, self.state_dir / "revisions"
        )
        self.registry.register(workflow_id, name, revision)
        return {"workflow_id": workflow_id, "revision": revision}

    def deploy(
        self,
        workflow_id,
        revision,
        tenant_id,
        installation_id,
        app_definition_id,
        users,
        configuration_version="1",
    ):
        if len(revision) != 64 or any(c not in "0123456789abcdef" for c in revision):
            raise DefinitionError("Invalid source revision")
        root = self.state_dir / "revisions" / revision
        if not root.is_dir() or _digest(root) != revision:
            raise DefinitionError("Published source is missing or modified")
        self.registry.deploy(
            tenant_id,
            installation_id,
            app_definition_id,
            workflow_id,
            revision,
            users,
            configuration_version,
        )


class DraftStore:
    """Single-workspace SQLite drafts. This is not a hosted authorization boundary.

    Updates replace the full text project atomically. Archived drafts retain source;
    publication and deployments remain in the existing registry. No delete API exists.
    """

    def __init__(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, timeout=10)
        self.db.row_factory = sqlite3.Row
        self.db.execute("""CREATE TABLE IF NOT EXISTS authoring_drafts (
            workflow_id TEXT PRIMARY KEY, name TEXT NOT NULL, version INTEGER NOT NULL,
            archived INTEGER NOT NULL DEFAULT 0, files TEXT NOT NULL)""")
        if "tags" not in {row[1] for row in self.db.execute("PRAGMA table_info(authoring_drafts)")}:
            self.db.execute(
                "ALTER TABLE authoring_drafts ADD COLUMN tags TEXT NOT NULL DEFAULT '[]'"
            )
        self.db.commit()

    def close(self):
        self.db.close()

    def create(self, workflow_id, name, files, tags=None):
        required(workflow_id)
        required(name)
        files = source_files(files)
        tags = project_tags([] if tags is None else tags)
        try:
            with self.db:
                self.db.execute(
                    "INSERT INTO authoring_drafts (workflow_id,name,version,archived,files,tags) VALUES (?, ?, 1, 0, ?, ?)",
                    (workflow_id, name, json.dumps(files), json.dumps(tags)),
                )
        except sqlite3.IntegrityError as exc:
            raise DraftError("already_exists", "Workflow draft already exists") from exc
        return self.read(workflow_id)

    def read(self, workflow_id):
        row = self.db.execute(
            "SELECT * FROM authoring_drafts WHERE workflow_id=?", (workflow_id,)
        ).fetchone()
        if row is None:
            raise DraftError("not_found", "Workflow draft not found")
        return {
            **dict(row),
            "archived": bool(row["archived"]),
            "files": source_files(json.loads(row["files"])),
            "tags": json.loads(row["tags"]),
        }

    def list(self, include_archived=False):
        rows = self.db.execute(
            "SELECT workflow_id, name, version, archived, tags FROM authoring_drafts "
            "WHERE archived=0 OR ? ORDER BY workflow_id",
            (include_archived,),
        )
        return [
            {**dict(row), "archived": bool(row["archived"]), "tags": json.loads(row["tags"])}
            for row in rows
        ]

    @contextmanager
    def _edit(self, workflow_id, expected_version):
        if type(expected_version) is not int or expected_version < 1:
            raise DraftError("invalid_version", "Expected version must be a positive integer")
        # Serializes independent connections before checking the version, avoiding lost updates.
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            draft = self.read(workflow_id)
            if draft["version"] != expected_version:
                raise DraftError("conflict", "Draft changed; reload before editing or publishing")
            if draft["archived"]:
                raise DraftError("archived", "Archived drafts cannot be edited or published")
            yield draft

    def update(self, workflow_id, expected_version, *, name=None, files=None, tags=None):
        if name is not None:
            required(name)
        if files is not None:
            files = source_files(files)
        if tags is not None:
            tags = project_tags(tags)
        with self._edit(workflow_id, expected_version) as draft:
            self.db.execute(
                "UPDATE authoring_drafts SET name=?, files=?, tags=?, version=version+1 "
                "WHERE workflow_id=?",
                (
                    name if name is not None else draft["name"],
                    json.dumps(files if files is not None else draft["files"]),
                    json.dumps(tags if tags is not None else draft["tags"]),
                    workflow_id,
                ),
            )
        return self.read(workflow_id)

    def archive(self, workflow_id, expected_version):
        with self._edit(workflow_id, expected_version):
            self.db.execute(
                "UPDATE authoring_drafts SET archived=1, version=version+1 WHERE workflow_id=?",
                (workflow_id,),
            )
        return self.read(workflow_id)

    def export(self, workflow_id):
        return self.read(workflow_id)["files"]

    def validate(self, workflow_id):
        draft = self.read(workflow_id)
        return {"version": draft["version"], **validate_source(draft["files"])}

    def publish(self, workflow_id, expected_version, service):
        # Hold the draft transaction through registration so edits cannot race publication.
        # Artifact creation/registration is idempotent; a crash may leave a safe unreferenced artifact.
        with self._edit(workflow_id, expected_version) as draft:
            with materialize(draft["files"]) as path:
                return {
                    **service.publish_project(path, workflow_id, draft["name"]),
                    "draft_version": draft["version"],
                }
