"""Read exact commits from an operator-selected Git checkout. Never checkout or run hooks.

HTTP/MCP can synchronize registered sources but cannot select filesystem paths,
fetch arbitrary URLs, run application code, commit or push.
"""

import difflib
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

from .authoring import DraftError, source_files


class GitAdapter:
    def __init__(self, repository):
        self.repository = Path(repository).resolve()
        if not self.repository.is_dir():
            raise DraftError("invalid_git", "Configured Git checkout is unavailable")

    def command(self, *args, limit=2 * 1024 * 1024):
        env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "TMPDIR") if k in os.environ}
        env.update(GIT_TERMINAL_PROMPT="0", GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        try:
            result = subprocess.run(
                [
                    "git",
                    "-c",
                    "core.hooksPath=" + os.devnull,
                    "-c",
                    "core.fsmonitor=false",
                    "-C",
                    str(self.repository),
                    *args,
                ],
                env=env,
                capture_output=True,
                timeout=20,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise DraftError("git_unavailable", "Git read failed or timed out") from exc
        if result.returncode or len(result.stdout) > limit:
            raise DraftError("invalid_git", "Git object is unavailable or exceeds source limits")
        return result.stdout

    def snapshot(self, ref="HEAD", subdirectory=""):
        if (
            not isinstance(ref, str)
            or not ref
            or len(ref) > 240
            or ref.startswith("-")
            or any(ord(c) < 32 for c in ref)
        ):
            raise DraftError("invalid_git", "Invalid Git ref")
        if not isinstance(subdirectory, str) or (
            subdirectory
            and any(
                p.startswith(".") or not p or ":" in p or "\\" in p for p in subdirectory.split("/")
            )
        ):
            raise DraftError("invalid_git", "Use a relative source subdirectory")
        commit = (
            self.command("rev-parse", "--verify", "--end-of-options", ref + "^{commit}", limit=100)
            .decode()
            .strip()
        )
        if not re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", commit):
            raise DraftError("invalid_git", "Git did not resolve an exact commit")
        tree = commit + (":" + subdirectory if subdirectory else "")
        entries = self.command("ls-tree", "-rz", tree).split(b"\0")
        files = {}
        for entry in entries:
            if not entry:
                continue
            header, raw_name = entry.split(b"\t", 1)
            mode, kind, oid = header.decode().split()
            try:
                name = raw_name.decode("utf-8")
            except UnicodeError as exc:
                raise DraftError("invalid_source", "Git source paths must be UTF-8") from exc
            if any(p.startswith(".") or p == "__pycache__" for p in name.split("/")):
                continue
            if mode not in {"100644", "100755"} or kind != "blob":
                raise DraftError(
                    "invalid_source", "Git source cannot contain symlinks or submodules"
                )
            size = int(self.command("cat-file", "-s", oid, limit=30))
            if size > 262144:
                raise DraftError("source_limit", "Git source file exceeds 256 KiB")
            try:
                files[name] = self.command("cat-file", "blob", oid, limit=262144).decode("utf-8")
            except UnicodeError as exc:
                raise DraftError("invalid_source", "Git source must be UTF-8 text") from exc
            source_files(files)
        if not {"rebeca.yaml", "actions.py", "pyproject.toml"} <= files.keys():
            raise DraftError(
                "invalid_source", "Git source root needs rebeca.yaml, actions.py and pyproject.toml"
            )
        return {"commit": commit, "files": source_files(files)}


def merge_source(base, local, incoming):
    merged, conflicts = {}, []
    for path in sorted(base.keys() | local.keys() | incoming.keys()):
        previous, current, remote = base.get(path), local.get(path), incoming.get(path)
        if current != previous and remote != previous and current != remote:
            conflicts.append(path)
        chosen = current if current != previous else remote
        if chosen is not None:
            merged[path] = chosen
    return source_files(merged), conflicts


def source_diff(before, after):
    lines = []
    for path in sorted(before.keys() | after.keys()):
        if before.get(path) == after.get(path):
            continue
        a, b = (
            json.dumps("a/" + path, ensure_ascii=False),
            json.dumps("b/" + path, ensure_ascii=False),
        )
        lines.append(f"diff --git {a} {b}\n")
        if path not in before:
            lines.append("new file mode 100644\n")
        if path not in after:
            lines.append("deleted file mode 100644\n")
        diff = difflib.unified_diff(
            before.get(path, "").splitlines(keepends=True),
            after.get(path, "").splitlines(keepends=True),
            fromfile=a if path in before else "/dev/null",
            tofile=b if path in after else "/dev/null",
        )
        for line in diff:
            lines.append(line)
            if not line.endswith("\n"):
                lines.append("\n\\ No newline at end of file\n")
    return "".join(lines)


class GitService:
    def __init__(self, store):
        self.store, self.db = store, store.db
        self.db.execute("""CREATE TABLE IF NOT EXISTS git_sources (
            workflow_id TEXT PRIMARY KEY, repository TEXT NOT NULL, subdirectory TEXT NOT NULL,
            ref TEXT NOT NULL, base_commit TEXT NOT NULL, base_files TEXT NOT NULL)""")
        self.db.commit()

    def link(self, workflow_id, expected_version, repository, ref="HEAD", subdirectory=""):
        adapter = GitAdapter(repository)
        snapshot = adapter.snapshot(ref, subdirectory)
        with self.store._edit(workflow_id, expected_version):
            self.db.execute(
                "INSERT OR REPLACE INTO git_sources VALUES (?,?,?,?,?,?)",
                (
                    workflow_id,
                    str(adapter.repository),
                    subdirectory,
                    ref,
                    snapshot["commit"],
                    json.dumps(snapshot["files"]),
                ),
            )
            self.db.execute(
                "UPDATE authoring_drafts SET version=version+1 WHERE workflow_id=?", (workflow_id,)
            )
        return {
            "workflow_id": workflow_id,
            "version": expected_version + 1,
            "commit": snapshot["commit"],
        }

    def source(self, workflow_id):
        row = self.db.execute(
            "SELECT * FROM git_sources WHERE workflow_id=?", (workflow_id,)
        ).fetchone()
        if row is None:
            raise DraftError(
                "not_found", "No Git source registered. Link a checkout with the project CLI first."
            )
        return dict(row)

    def preview(self, workflow_id):
        source = self.source(workflow_id)
        draft = self.store.read(workflow_id)
        incoming = GitAdapter(source["repository"]).snapshot(source["ref"], source["subdirectory"])
        merged, conflicts = merge_source(
            source_files(json.loads(source["base_files"])), draft["files"], incoming["files"]
        )
        return {
            "workflow_id": workflow_id,
            "version": draft["version"],
            "ref": source["ref"],
            "subdirectory": source["subdirectory"],
            "base_commit": source["base_commit"],
            "incoming_commit": incoming["commit"],
            "conflicts": conflicts,
            "local_changes": draft["files"] != source_files(json.loads(source["base_files"])),
            "diff": source_diff(draft["files"], merged),
            "files": merged,
        }

    def sync(self, workflow_id, expected_version, expected_commit):
        if not isinstance(expected_commit, str) or not re.fullmatch(
            r"[a-f0-9]{40}|[a-f0-9]{64}", expected_commit
        ):
            raise DraftError("invalid_git", "Select the exact previewed Git commit")
        # Lock source metadata and draft version together; reads never invoke filters or code.
        with self.store._edit(workflow_id, expected_version):
            preview = self.preview(workflow_id)
            if preview["incoming_commit"] != expected_commit:
                raise DraftError("conflict", "Git ref moved; review the new diff before syncing")
            if preview["conflicts"]:
                raise DraftError(
                    "conflict",
                    "Resolve changes on both sides before syncing: "
                    + ", ".join(preview["conflicts"]),
                )
            source = self.source(workflow_id)
            incoming = GitAdapter(source["repository"]).snapshot(
                expected_commit, source["subdirectory"]
            )
            self.db.execute(
                "UPDATE authoring_drafts SET files=?,version=version+1 WHERE workflow_id=?",
                (json.dumps(preview["files"]), workflow_id),
            )
            self.db.execute(
                "UPDATE git_sources SET base_commit=?,base_files=? WHERE workflow_id=?",
                (expected_commit, json.dumps(incoming["files"]), workflow_id),
            )
        return {**self.store.read(workflow_id), "git_commit": expected_commit}

    def patch(self, workflow_id):
        source = self.source(workflow_id)
        draft = self.store.read(workflow_id)
        # A complete source map is also returned: patch format cannot represent empty files.
        return {
            "version": draft["version"],
            "base_commit": source["base_commit"],
            "patch": source_diff(source_files(json.loads(source["base_files"])), draft["files"]),
            "files": draft["files"],
        }

    def provenance(self, workflow_id):
        row = self.db.execute(
            "SELECT * FROM git_sources WHERE workflow_id=?", (workflow_id,)
        ).fetchone()
        if row is None:
            return None
        draft = self.store.read(workflow_id)
        return {
            "commit": row["base_commit"],
            "subdirectory": row["subdirectory"],
            "source_matches_commit": draft["files"] == source_files(json.loads(row["base_files"])),
            "draft_digest": hashlib.sha256(
                json.dumps(draft["files"], sort_keys=True).encode()
            ).hexdigest(),
        }


def record_origin(publisher, revision, workflow_id, origin):
    with publisher.registry.db:
        publisher.registry.db.execute(
            "CREATE TABLE IF NOT EXISTS source_origins (revision TEXT NOT NULL, workflow_id TEXT NOT NULL, metadata TEXT NOT NULL, PRIMARY KEY(revision,workflow_id))"
        )
        publisher.registry.db.execute(
            "INSERT OR REPLACE INTO source_origins VALUES (?,?,?)",
            (revision, workflow_id, json.dumps(origin)),
        )
