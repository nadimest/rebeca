"""SQLite durable ingress queue with leases and conservative invocation recovery."""

import hashlib
import json
import sqlite3
import threading
import time
from dataclasses import asdict

from .webhooks import WebhookError


class Inbox:
    def __init__(self, path, *, clock=time.time):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS inbox (key TEXT PRIMARY KEY, scope TEXT NOT NULL, fingerprint TEXT NOT NULL, status TEXT NOT NULL, stage TEXT NOT NULL, data TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, available REAL NOT NULL DEFAULT 0, lease REAL NOT NULL DEFAULT 0, error TEXT)"
        )
        self.db.commit()
        self.clock = clock
        self.lock = threading.Lock()

    def enqueue(self, event, body):
        key = json.dumps([event.tenant_id, event.installation_id, event.event_id])
        digest = hashlib.sha256(body).hexdigest()
        with self.lock, self.db:
            scope = json.dumps(
                [event.tenant_id, event.installation_id, event.canvas_id or event.resource_id]
            )
            self.db.execute(
                "INSERT OR IGNORE INTO inbox(key,scope,fingerprint,status,stage,data) VALUES (?,?,?,'queued','accepted',?)",
                (key, scope, digest, json.dumps({"event": asdict(event)})),
            )
            existing = self.db.execute(
                "SELECT fingerprint FROM inbox WHERE key=?", (key,)
            ).fetchone()[0]
            if existing != digest:
                raise WebhookError("Webhook ID reused with a different body")
        return key

    def claim(self):
        now = self.clock()
        with self.lock, self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self.db.execute(
                "UPDATE inbox SET status=CASE WHEN stage='invoking' THEN 'interrupted' ELSE 'queued' END, error='Worker lease expired' WHERE status='processing' AND lease<=?",
                (now,),
            )
            row = self.db.execute(
                "SELECT key,data,stage,attempts FROM inbox AS q WHERE status='queued' AND available<=? AND NOT EXISTS (SELECT 1 FROM inbox AS earlier WHERE earlier.scope=q.scope AND earlier.rowid<q.rowid AND earlier.status IN ('queued','processing')) ORDER BY rowid LIMIT 1",
                (now,),
            ).fetchone()
            if row is None:
                return None
            self.db.execute(
                "UPDATE inbox SET status='processing', lease=?, attempts=attempts+1 WHERE key=?",
                (now + 60, row[0]),
            )
            return {
                "key": row[0],
                "data": json.loads(row[1]),
                "stage": row[2],
                "attempts": row[3] + 1,
            }

    def checkpoint(self, item, stage):
        with self.lock, self.db:
            changed = self.db.execute(
                "UPDATE inbox SET stage=?,data=? WHERE key=? AND status='processing' AND attempts=? AND lease>?",
                (stage, json.dumps(item["data"]), item["key"], item["attempts"], self.clock()),
            ).rowcount
            if changed != 1:
                raise WebhookError("Worker lease no longer owns the inbox item")
        item["stage"] = stage

    def finish(self, item, status="completed", error=None):
        with self.lock, self.db:
            self.db.execute(
                "UPDATE inbox SET status=?,error=? WHERE key=? AND status='processing' AND attempts=?",
                (status, error, item["key"], item["attempts"]),
            )

    def retry(self, item, error):
        with self.lock, self.db:
            self.db.execute(
                "UPDATE inbox SET status=?,error=?,available=? WHERE key=? AND status='processing' AND attempts=?",
                (
                    "queued" if item["attempts"] < 3 else "failed",
                    error,
                    self.clock() + 2 ** item["attempts"],
                    item["key"],
                    item["attempts"],
                ),
            )

    def inspect(self, key):
        with self.lock:
            row = self.db.execute(
                "SELECT status,stage,attempts,error FROM inbox WHERE key=?", (key,)
            ).fetchone()
        return dict(zip(("status", "stage", "attempts", "error"), row))

    def close(self):
        self.db.close()
