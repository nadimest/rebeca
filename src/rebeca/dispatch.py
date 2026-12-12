"""Local durable dispatch and ordered delivery, with opaque adapter payloads."""

import json
import sqlite3
import time
import uuid
from pathlib import Path

from .model import DefinitionError
from .releases import identity


class DispatchQueue:
    def __init__(self, state_dir, *, clock=time.time):
        self.clock = clock
        Path(state_dir).mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(Path(state_dir) / "dispatch.sqlite3", timeout=10)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS release_bindings (
                scope TEXT PRIMARY KEY, release_id TEXT NOT NULL, updates TEXT NOT NULL DEFAULT '{}');
            CREATE TABLE IF NOT EXISTS dispatch_jobs (
                id TEXT PRIMARY KEY, partition TEXT NOT NULL, scope TEXT NOT NULL,
                payload TEXT NOT NULL, status TEXT NOT NULL, token TEXT, lease REAL DEFAULT 0,
                available REAL DEFAULT 0, error TEXT, execution_id TEXT);
            CREATE TABLE IF NOT EXISTS deliveries (
                id INTEGER PRIMARY KEY, job_id TEXT NOT NULL, phase TEXT NOT NULL,
                partition TEXT NOT NULL, scope TEXT NOT NULL, payload TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'queued', token TEXT, lease REAL DEFAULT 0,
                attempts INTEGER NOT NULL DEFAULT 0, available REAL DEFAULT 0, error TEXT,
                UNIQUE(job_id, phase));
        """)

        if "execution_id" not in {
            r[1] for r in self.db.execute("PRAGMA table_info(dispatch_jobs)")
        }:
            self.db.execute("ALTER TABLE dispatch_jobs ADD COLUMN execution_id TEXT")
            self.db.commit()
        columns = {r[1] for r in self.db.execute("PRAGMA table_info(release_bindings)")}
        for name in ("target_id", "project_id", "canvas_id", "feature_id", "selected_by"):
            if name not in columns:
                self.db.execute(f"ALTER TABLE release_bindings ADD COLUMN {name} TEXT")
        if "created" not in columns:
            self.db.execute("ALTER TABLE release_bindings ADD COLUMN created REAL")
        if "admission_hash" not in {
            r[1] for r in self.db.execute("PRAGMA table_info(dispatch_jobs)")
        }:
            self.db.execute("ALTER TABLE dispatch_jobs ADD COLUMN admission_hash TEXT")
        # Historical timestamps remain unknown; never backfill them with restart time.
        for table in ("dispatch_jobs", "deliveries"):
            columns = {r[1] for r in self.db.execute(f"PRAGMA table_info({table})")}
            for name in ("created", "updated"):
                if name not in columns:
                    self.db.execute(f"ALTER TABLE {table} ADD COLUMN {name} REAL")
        self.db.commit()

    def close(self):
        self.db.close()

    def bind(self, scope, release_id):
        with self.db:
            self.db.execute(
                "INSERT OR IGNORE INTO release_bindings(scope,release_id) VALUES (?,?)",
                (scope, release_id),
            )
        return dict(
            self.db.execute("SELECT * FROM release_bindings WHERE scope=?", (scope,)).fetchone()
        )

    def enqueue(self, partition, scope, event_id, payload, initial_delivery, *, prepare=None):
        job_id = identity([partition, event_id])
        encoded = json.dumps(payload, sort_keys=True)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            existing = self.db.execute(
                "SELECT payload,admission_hash FROM dispatch_jobs WHERE id=?", (job_id,)
            ).fetchone()
            if existing:
                if existing[0] != encoded and existing["admission_hash"] != identity(payload):
                    raise DefinitionError("Dispatch event reused with different input or release")
                return job_id
            admission_hash = identity(payload)
            if prepare is not None:
                # Trusted adapter callback only: policy/reservation/pin and queue admission
                # share this transaction. Never supplied by application source or requests.
                payload = prepare(self.db, payload)
                encoded = json.dumps(payload, sort_keys=True)
            render_only = payload.get("action") is None
            self.db.execute(
                "INSERT INTO dispatch_jobs(id,partition,scope,payload,status,admission_hash,created,updated) VALUES (?,?,?,?,?,?,?,?)",
                (
                    job_id,
                    partition,
                    scope,
                    encoded,
                    "queued",
                    admission_hash,
                    self.clock(),
                    self.clock(),
                ),
            )
            if not render_only:
                self._delivery(job_id, "initial", partition, scope, initial_delivery)
        return job_id

    def event_payload(self, partition, event_id):
        row = self.db.execute(
            "SELECT payload FROM dispatch_jobs WHERE id=?", (identity([partition, event_id]),)
        ).fetchone()
        return json.loads(row["payload"]) if row else None

    def _delivery(self, job_id, phase, partition, scope, payload):
        self.db.execute(
            "INSERT INTO deliveries(job_id,phase,partition,scope,payload,created,updated) VALUES (?,?,?,?,?,?,?)",
            (job_id, phase, partition, scope, json.dumps(payload), self.clock(), self.clock()),
        )

    def claim(self, partition, *, delivery=False, feature_id=None):
        table = "deliveries" if delivery else "dispatch_jobs"
        now, token = self.clock(), uuid.uuid4().hex
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self.db.execute(
                f"UPDATE {table} SET status='queued' WHERE status='processing' AND lease<=?", (now,)
            )
            if delivery:
                row = self.db.execute(
                    """SELECT * FROM deliveries q WHERE partition=?
                    AND status='queued' AND available<=?
                    AND (? IS NULL OR json_extract(q.payload,'$.event.feature_id')=?) AND NOT EXISTS
                    (SELECT 1 FROM dispatch_jobs j WHERE j.scope=q.scope AND j.status!='completed'
                     AND j.rowid<(SELECT rowid FROM dispatch_jobs WHERE id=q.job_id))
                    AND NOT EXISTS
                    (SELECT 1 FROM deliveries e WHERE e.scope=q.scope AND e.status!='delivered' AND (
                      (SELECT rowid FROM dispatch_jobs WHERE id=e.job_id) <
                      (SELECT rowid FROM dispatch_jobs WHERE id=q.job_id) OR
                      (e.job_id=q.job_id AND e.id<q.id))) ORDER BY id LIMIT 1""",
                    (partition, now, feature_id, feature_id),
                ).fetchone()
            else:
                row = self.db.execute(
                    """SELECT q.* FROM dispatch_jobs q WHERE partition=?
                    AND status='queued' AND available<=?
                    AND (? IS NULL OR json_extract(q.payload,'$.event.feature_id')=?)
                    AND (NOT EXISTS (SELECT 1 FROM deliveries d WHERE d.job_id=q.id) OR
                         EXISTS (SELECT 1 FROM deliveries d WHERE d.job_id=q.id AND d.phase='initial'
                                AND d.status='delivered'))
                    AND NOT EXISTS (SELECT 1 FROM dispatch_jobs e WHERE e.scope=q.scope
                        AND e.rowid<q.rowid AND (e.status!='completed' OR EXISTS
                        (SELECT 1 FROM deliveries d WHERE d.job_id=e.id AND d.status!='delivered')))
                    ORDER BY q.rowid LIMIT 1""",
                    (partition, now, feature_id, feature_id),
                ).fetchone()
            if row is None:
                return None
            self.db.execute(
                f"UPDATE {table} SET status='processing',token=?,lease=?,updated=? WHERE id=?",
                (token, now + 120, now, row["id"]),
            )
            if delivery:
                self.db.execute(
                    "UPDATE deliveries SET attempts=attempts+1 WHERE id=?", (row["id"],)
                )
            return {
                **dict(row),
                "token": token,
                "payload": json.loads(row["payload"]),
                "attempts": row["attempts"] + 1 if delivery else 0,
            }

    def _owned(self, table, item):
        if not self.db.execute(
            f"SELECT 1 FROM {table} WHERE id=? AND token=? AND status='processing' AND lease>?",
            (item["id"], item["token"], self.clock()),
        ).fetchone():
            raise DefinitionError("Dispatch/delivery lease lost")

    def record_execution(self, item, execution_id):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self._owned("dispatch_jobs", item)
            self.db.execute(
                "UPDATE dispatch_jobs SET execution_id=? WHERE id=?", (execution_id, item["id"])
            )

    def defer(self, item, error=None):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self._owned("dispatch_jobs", item)
            self.db.execute(
                "UPDATE dispatch_jobs SET status='queued',available=?,error=?,updated=? WHERE id=?",
                (self.clock() + 2, error, self.clock(), item["id"]),
            )

    def complete(self, item, delivery, updates):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self._owned("dispatch_jobs", item)
            self.db.execute(
                "UPDATE release_bindings SET updates=? WHERE scope=?",
                (json.dumps(updates), item["scope"]),
            )
            self.db.execute(
                "UPDATE dispatch_jobs SET status='completed',error=NULL,updated=? WHERE id=?",
                (self.clock(), item["id"]),
            )
            self._delivery(item["id"], "final", item["partition"], item["scope"], delivery)

    def delivered(self, item, *, error=None, retryable=True):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self._owned("deliveries", item)
            status = (
                "delivered"
                if error is None
                else ("queued" if retryable and item["attempts"] < 3 else "failed")
            )
            self.db.execute(
                "UPDATE deliveries SET status=?,available=?,error=?,updated=? WHERE id=?",
                (status, self.clock() + 2 ** item["attempts"], error, self.clock(), item["id"]),
            )

    def job_payload(self, job_id):
        row = self.db.execute("SELECT payload FROM dispatch_jobs WHERE id=?", (job_id,)).fetchone()
        if row is None:
            raise DefinitionError("Dispatch job missing")
        return json.loads(row[0])

    def prepare_delivery(self, item, payload):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self._owned("deliveries", item)
            self.db.execute(
                "UPDATE deliveries SET payload=? WHERE id=?", (json.dumps(payload), item["id"])
            )
        item["payload"] = payload

    def retry_delivery(self, delivery_id):
        with self.db:
            changed = self.db.execute(
                "UPDATE deliveries SET status='queued',attempts=0,available=0,"
                "token=NULL WHERE id=? AND status='failed'",
                (delivery_id,),
            ).rowcount
            if changed != 1:
                raise DefinitionError("Only failed deliveries can be retried manually")

    def inspect(self):
        return {
            "jobs": [
                dict(r)
                for r in self.db.execute(
                    "SELECT id,scope,status,error,execution_id FROM dispatch_jobs ORDER BY rowid"
                )
            ],
            "deliveries": [
                dict(r)
                for r in self.db.execute(
                    "SELECT id,job_id,phase,status,attempts,error FROM deliveries ORDER BY id"
                )
            ],
        }
