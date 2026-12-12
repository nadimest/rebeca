"""Single-owner development stores. Hosted storage will use a separate adapter."""

import copy
import json
import sqlite3
from pathlib import Path
from typing import Protocol


class StorageError(ValueError):
    pass


class StateStore(Protocol):
    def load(self) -> dict: ...
    def save(self, value: dict) -> None: ...
    def close(self) -> None: ...


class MemoryStore:
    def __init__(self):
        self.value = {"sessions": {}, "jobs": {}}

    def load(self):
        return copy.deepcopy(self.value)

    def save(self, value):
        self.value = copy.deepcopy(value)

    def close(self):
        pass


class SQLiteStore:
    """One app per database, one runtime owner, atomic full-state checkpoints."""

    def __init__(self, path: Path, app_identity: str):
        try:
            import fcntl
        except ImportError as exc:
            raise StorageError(
                "SQLite development persistence currently requires macOS or Linux"
            ) from exc
        path = path.resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        self.owner = path.with_suffix(path.suffix + ".owner").open("a")
        self.connection = None
        try:
            fcntl.flock(self.owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            self.owner.close()
            raise StorageError("State database is already owned by another runtime") from exc
        try:
            self.connection = sqlite3.connect(path, check_same_thread=False)
            self.connection.execute("PRAGMA synchronous=FULL")
            self.connection.execute(
                "CREATE TABLE IF NOT EXISTS runtime_state (id INTEGER PRIMARY KEY CHECK(id=1), version INTEGER NOT NULL, app TEXT NOT NULL, payload TEXT NOT NULL)"
            )
            row = self.connection.execute(
                "SELECT version, app FROM runtime_state WHERE id=1"
            ).fetchone()
            if row and row != (1, app_identity):
                raise StorageError(
                    "State database belongs to a different app definition or schema version; use a new database"
                )
            self.app_identity = app_identity
            if row is None:
                self.save({"sessions": {}, "jobs": {}})
        except Exception:
            self.close()
            raise

    def load(self):
        row = self.connection.execute("SELECT payload FROM runtime_state WHERE id=1").fetchone()
        try:
            value = json.loads(row[0])
            if (
                not isinstance(value, dict)
                or set(value) != {"sessions", "jobs"}
                or not all(isinstance(value[k], dict) for k in ("sessions", "jobs"))
            ):
                raise ValueError("Invalid runtime checkpoint")
            return value
        except (ValueError, TypeError) as exc:
            raise StorageError("Cannot decode state checkpoint") from exc

    def save(self, value):
        payload = json.dumps(value, allow_nan=False)
        try:
            with self.connection:
                self.connection.execute(
                    "INSERT INTO runtime_state VALUES (1, 1, ?, ?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload",
                    (self.app_identity, payload),
                )
        except sqlite3.Error as exc:
            raise StorageError(f"Could not commit local state: {exc}") from exc

    def close(self):
        if self.connection is not None:
            self.connection.close()
            self.connection = None
        if not self.owner.closed:
            self.owner.close()
