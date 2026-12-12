"""Workflow management storage; no application code is imported here."""

import json
import sqlite3
from pathlib import Path
from typing import Protocol

from .model import DefinitionError


class RegistryStore(Protocol):
    def register(self, workflow_id: str, name: str, revision: str) -> None: ...
    def deploy(
        self,
        tenant_id: str,
        installation_id: str,
        app_definition_id: str,
        workflow_id: str,
        revision: str,
        users,
        configuration_version: str,
    ) -> None: ...
    def deployments(self, tenant_id: str, installation_id: str, app_definition_id: str) -> dict: ...
    def inventory(self, installation_id: str | None = None) -> dict: ...
    def close(self) -> None: ...


def required(value):
    if not isinstance(value, str) or not value.strip():
        raise DefinitionError("Registry identities and versions must be nonempty strings")


class SQLiteRegistry:
    """Short transactions allow a publisher alongside the single-owner local router."""

    def __init__(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, timeout=10, check_same_thread=False)
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS workflows (
                id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE);
            CREATE TABLE IF NOT EXISTS revisions (
                workflow_id TEXT NOT NULL REFERENCES workflows(id), revision TEXT NOT NULL,
                PRIMARY KEY(workflow_id, revision));
            CREATE TABLE IF NOT EXISTS deployments (
                tenant_id TEXT NOT NULL, installation_id TEXT NOT NULL,
                app_definition_id TEXT NOT NULL, workflow_id TEXT NOT NULL,
                revision TEXT NOT NULL, users TEXT NOT NULL,
                configuration_version TEXT NOT NULL, runtime_version TEXT NOT NULL,
                PRIMARY KEY(tenant_id, installation_id, app_definition_id, workflow_id),
                FOREIGN KEY(workflow_id, revision) REFERENCES revisions(workflow_id, revision));
        """)

    def register(self, workflow_id, name, revision):
        for value in (workflow_id, name, revision):
            required(value)
        try:
            with self.db:
                self.db.execute(
                    "INSERT INTO workflows VALUES (?, ?) ON CONFLICT(id) DO UPDATE SET name=excluded.name",
                    (workflow_id, name),
                )
                self.db.execute(
                    "INSERT OR IGNORE INTO revisions VALUES (?, ?)", (workflow_id, revision)
                )
        except sqlite3.IntegrityError as exc:
            raise DefinitionError("Workflow display names must be unique") from exc

    def deploy(
        self,
        tenant_id,
        installation_id,
        app_definition_id,
        workflow_id,
        revision,
        users="*",
        configuration_version="1",
    ):
        from .workflows import RUNTIME_VERSION

        for value in (
            tenant_id,
            installation_id,
            app_definition_id,
            workflow_id,
            revision,
            configuration_version,
        ):
            required(value)
        if users != "*" and (
            not isinstance(users, list)
            or any(not isinstance(u, str) or not u.strip() for u in users)
        ):
            raise DefinitionError("users must be '*' or a list of trusted user IDs")
        try:
            with self.db:
                self.db.execute(
                    """INSERT INTO deployments VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(tenant_id, installation_id, app_definition_id, workflow_id)
                    DO UPDATE SET revision=excluded.revision, users=excluded.users,
                    configuration_version=excluded.configuration_version,
                    runtime_version=excluded.runtime_version""",
                    (
                        tenant_id,
                        installation_id,
                        app_definition_id,
                        workflow_id,
                        revision,
                        json.dumps(users),
                        configuration_version,
                        RUNTIME_VERSION,
                    ),
                )
        except sqlite3.IntegrityError as exc:
            raise DefinitionError("Publish the workflow revision before deploying it") from exc

    def deployments(self, tenant_id, installation_id, app_definition_id):
        rows = self.db.execute(
            """SELECT w.id, w.name, d.revision, d.users,
            d.configuration_version, d.runtime_version FROM deployments d
            JOIN workflows w ON w.id=d.workflow_id
            WHERE tenant_id=? AND installation_id=? AND app_definition_id=? ORDER BY d.rowid""",
            (tenant_id, installation_id, app_definition_id),
        ).fetchall()
        return {
            r[0]: dict(
                workflow_id=r[0],
                name=r[1],
                revision=r[2],
                users=json.loads(r[3]),
                configuration_version=r[4],
                runtime_version=r[5],
            )
            for r in rows
        }

    def inventory(self, installation_id=None):
        revisions = self.db.execute(
            "SELECT workflow_id, revision FROM revisions ORDER BY workflow_id, revision"
        ).fetchall()
        cursor = self.db.execute(
            """SELECT * FROM deployments
            WHERE (? IS NULL OR installation_id=?) ORDER BY rowid""",
            (installation_id, installation_id),
        )
        columns = [column[0] for column in cursor.description]
        deployments = [dict(zip(columns, row)) for row in cursor.fetchall()]
        for deployment in deployments:
            deployment["users"] = json.loads(deployment["users"])
        return {
            "revisions": [dict(workflow_id=w, revision=r) for w, r in revisions],
            "deployments": deployments,
        }

    def close(self):
        self.db.close()
