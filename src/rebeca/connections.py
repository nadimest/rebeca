"""Local operator connection policy and durable scientific-operation receipts.

This broker is a trusted service, never a sandbox credential or arbitrary HTTP proxy.
"""

import json
import os
import re
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .releases import identity


class ConnectionError(ValueError):
    pass


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", value):
        raise ConnectionError("Invalid connection operation identifier")
    return value


def bounded(value):
    try:
        data = json.dumps(value, allow_nan=False)
    except (ValueError, TypeError) as exc:
        raise ConnectionError("Connection values must be finite JSON") from exc
    if len(data.encode()) > 65536:
        raise ConnectionError("Connection values exceed 64 KiB")
    return json.loads(data)


@dataclass(frozen=True)
class Principal:
    """Resolved by the trusted caller, never taken from customer action output."""

    installation: str
    release: str
    user: str


class EntityAdapter(Protocol):
    base_url: str

    def read(self, entity_id: str) -> dict: ...
    def write(self, entity_id: str, fields: dict) -> dict: ...


class ConnectionBroker:
    def __init__(self, state_dir, policy_provider, adapter: EntityAdapter):
        self.policy_provider, self.adapter = policy_provider, adapter
        directory = Path(state_dir)
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / "connections.sqlite3"
        descriptor = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
        os.close(descriptor)
        self.db = sqlite3.connect(path, timeout=10)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS connection_operations (
                connection TEXT NOT NULL, operation TEXT NOT NULL, request_hash TEXT NOT NULL,
                entity TEXT NOT NULL, kind TEXT NOT NULL, status TEXT NOT NULL,
                result TEXT, created REAL NOT NULL, note TEXT,
                PRIMARY KEY(connection, operation));
        """)

    def close(self):
        self.db.close()

    def authorize(self, principal, entity_id, fields, *, write=False):
        # Reload on every admission/replay and again before network write. Revocation
        # cannot recall an HTTP request already in flight.
        p = self.policy_provider()
        required = {
            "id",
            "origin",
            "installation",
            "release",
            "users",
            "enabled",
            "access_mode",
            "entities",
            "read_fields",
            "write_fields",
        }
        if not isinstance(p, dict) or set(p) != required:
            raise ConnectionError("Invalid connection policy")
        identifier(p["id"])
        for key in ("users", "entities", "read_fields", "write_fields"):
            if (
                not isinstance(p[key], list)
                or any(not isinstance(v, str) or not v for v in p[key])
                or len(set(p[key])) != len(p[key])
            ):
                raise ConnectionError("Connection grants must be explicit string lists")
        if not set(p["write_fields"]) <= set(p["read_fields"]):
            raise ConnectionError("Writable fields must also be readable")
        if (
            p["enabled"] is not True
            or p["access_mode"] != "app"
            or p["origin"] != self.adapter.base_url
            or (p["installation"], p["release"]) != (principal.installation, principal.release)
            or principal.user not in p["users"]
            or entity_id not in p["entities"]
            or not set(fields) <= set(p["write_fields" if write else "read_fields"])
        ):
            raise ConnectionError("Connection access denied")
        return p

    def inspect(self, connection, operation):
        row = self.db.execute(
            "SELECT * FROM connection_operations WHERE connection=? AND operation=?",
            (identifier(connection), identifier(operation)),
        ).fetchone()
        if row is None:
            raise ConnectionError("Connection operation not found")
        value = dict(row)
        value["result"] = json.loads(value["result"]) if value["result"] else None
        return value

    def _project(self, response, entity_id, fields):
        if (
            not isinstance(response, dict)
            or response.get("id") != entity_id
            or not isinstance(response.get("modified_at"), str)
            or not response["modified_at"]
            or not isinstance(response.get("fields"), dict)
            or not set(fields) <= response["fields"].keys()
        ):
            raise ConnectionError("Invalid scientific adapter result")
        return bounded(
            {
                "id": entity_id,
                "modified_at": response["modified_at"],
                "fields": {k: response["fields"][k] for k in fields},
            }
        )

    def perform(self, principal, operation, entity_id, fields, *, values=None, expected=None):
        """Read a snapshot or assign approved scalar schema fields; never retry a write.

        expected is the read's modified_at. The preflight is not a remote atomic CAS.
        """
        identifier(operation)
        identifier(entity_id)
        if (
            not isinstance(fields, list)
            or not fields
            or any(not isinstance(k, str) or not k for k in fields)
            or len(set(fields)) != len(fields)
        ):
            raise ConnectionError("Select explicit unique fields")
        write = values is not None
        if write:
            if not isinstance(values, dict) or set(values) != set(fields):
                raise ConnectionError("Write values must match selected fields")
            if any(
                v is not None and type(v) not in (str, int, float, bool) for v in values.values()
            ):
                raise ConnectionError("Only scalar schema field assignments are supported")
            values = bounded(values)
            if not isinstance(expected, str) or not expected.strip():
                raise ConnectionError("Writes require the observed modification timestamp")
        elif expected is not None:
            raise ConnectionError("Read operations do not accept a modification timestamp")
        policy = self.authorize(principal, entity_id, fields, write=write)
        request_hash = identity(
            {
                "principal": principal.__dict__,
                "policy": policy,
                "entity": entity_id,
                "fields": fields,
                "values": values,
                "expected": expected,
            }
        )
        connection = policy["id"]
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            prior = self.db.execute(
                "SELECT request_hash FROM connection_operations WHERE connection=? AND operation=?",
                (connection, operation),
            ).fetchone()
            if prior:
                if prior["request_hash"] != request_hash:
                    raise ConnectionError("Operation ID belongs to another request or policy")
                return self.inspect(connection, operation)
            if (
                write
                and self.db.execute(
                    "SELECT 1 FROM connection_operations WHERE connection=? AND entity=? "
                    "AND kind='write' AND status IN ('pending', 'uncertain')",
                    (connection, entity_id),
                ).fetchone()
            ):
                raise ConnectionError("Entity has an unresolved write; reconcile before writing")
            self.db.execute(
                "INSERT INTO connection_operations VALUES (?, ?, ?, ?, ?, 'pending', NULL, ?, NULL)",
                (
                    connection,
                    operation,
                    request_hash,
                    entity_id,
                    "write" if write else "read",
                    time.time(),
                ),
            )
        attempted = False
        try:
            response = self.adapter.read(entity_id)
            result = self._project(response, entity_id, fields)
            if write:
                if result["modified_at"] != expected:
                    raise ConnectionError("Entity changed since the observed snapshot")
                if self.authorize(principal, entity_id, fields, write=True) != policy:
                    raise ConnectionError("Connection policy changed before write")
                attempted = True
                response = self.adapter.write(entity_id, values)
                result = self._project(response, entity_id, fields)
            with self.db:
                self.db.execute(
                    "UPDATE connection_operations SET status='succeeded', result=? "
                    "WHERE connection=? AND operation=?",
                    (json.dumps(result), connection, operation),
                )
        except Exception:
            # Response bodies and arbitrary transport exceptions can contain credentials
            # or scientific data. Keep only a fixed diagnostic in durable receipts.
            with self.db:
                self.db.execute(
                    "UPDATE connection_operations SET status=?, note=? WHERE connection=? AND operation=?",
                    (
                        "uncertain" if attempted else "failed",
                        "Remote write requires reconciliation"
                        if attempted
                        else "Read or preflight failed",
                        connection,
                        operation,
                    ),
                )
        return self.inspect(connection, operation)

    def resolve(
        self,
        connection,
        operation,
        *,
        note,
        acknowledge_effects=False,
        confirm_worker_stopped=False,
    ):
        """Operator acknowledgement only: never resubmit or adopt a remote result."""
        if (
            acknowledge_effects is not True
            or confirm_worker_stopped is not True
            or not isinstance(note, str)
            or not note.strip()
            or len(note) > 2000
        ):
            raise ConnectionError(
                "Reconciliation requires acknowledgement and a bounded operator note"
            )
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            row = self.inspect(connection, operation)
            if row["kind"] != "write" or row["status"] not in {"pending", "uncertain"}:
                raise ConnectionError("Only unresolved writes can be reconciled")
            self.db.execute(
                "UPDATE connection_operations SET status='resolved', note=? WHERE connection=? AND operation=?",
                (note, connection, operation),
            )
        return self.inspect(connection, operation)
