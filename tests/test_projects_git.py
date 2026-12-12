"""Real disposable Git repos and shared authoring HTTP/MCP boundaries; no network."""

import asyncio
import copy
import sys
import io
import json
import subprocess
import sqlite3
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path

from fastapi.testclient import TestClient

from rebeca.authoring import DraftError, DraftStore
from rebeca.authoring_api import AuthoringWorkspace, reference
from rebeca.git_adapter import GitAdapter, GitService, source_diff
from rebeca.http_api import create_app
from rebeca.project_cli import main
from rebeca.projects import ProjectService
from test_application_flows import FILES


class ProjectGitTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.command("init", "-b", "main")
        self.app = self.repo / "apps/lab"
        self.app.mkdir(parents=True)
        for name, content in FILES.items():
            (self.app / name).write_text(content)
        self.commit()
        self.store = DraftStore(self.root / "workspace/drafts.sqlite3")
        self.addCleanup(self.store.close)
        self.projects = ProjectService(self.store)
        self.git = GitService(self.store)
        self.store.create("lab", "Lab", FILES)
        self.git.link("lab", 1, self.repo, "main", "apps/lab")

    def command(self, *args, **kwargs):
        return subprocess.run(
            [
                "git",
                "-c",
                "user.name=Fixture",
                "-c",
                "user.email=fixture@example.invalid",
                "-c",
                "core.hooksPath=/dev/null",
                "-C",
                str(self.repo),
                *args,
            ],
            capture_output=True,
            check=True,
            **kwargs,
        ).stdout

    def commit(self):
        self.command("add", ".")
        self.command("commit", "-m", "Synthetic fixture")

    def test_projects_are_applications_and_tags_share_source_versions(self):
        before = self.git.provenance("lab")
        draft = self.projects.update("lab", 2, tags=[" plates ", "Analysis", "PLATES"])
        self.assertEqual(draft["project_id"], "lab")
        self.assertEqual(draft["tags"], ["plates", "Analysis"])
        self.assertEqual(draft["files"], FILES)
        self.assertEqual(self.projects.list()[0]["project_id"], "lab")
        self.assertEqual(self.store.read("lab")["tags"], draft["tags"])
        self.assertEqual(self.git.provenance("lab"), before)
        with self.assertRaises(DraftError):
            self.projects.update("lab", 2, tags=["stale"])
        with self.assertRaises(DraftError):
            self.store.update("lab", 2, files={**FILES, "notes.txt": "stale"})
        self.assertEqual(self.projects.read("lab")["version"], 3)
        draft = self.projects.update("lab", 3, name="Plate tools", tags=[])
        self.assertEqual(draft["tags"], [])
        self.assertEqual(draft["name"], "Plate tools")
        self.store.archive("lab", draft["version"])
        self.assertEqual(self.projects.list(), [])
        self.assertEqual(len(self.projects.list(include_archived=True)), 1)
        with self.assertRaises(DraftError):
            self.projects.update("lab", 5, tags=["archived"])

    def test_cli_creates_and_edits_the_application_with_flat_tags(self):
        directory = self.root / "cli-tags"
        prefix = ["--state-dir", str(directory)]
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(
                main(prefix + ["create", "plates", "--name", "Plate tools", "--tag", "research"]), 0
            )
        created = json.loads(output.getvalue())
        self.assertEqual(created["project_id"], "plates")
        self.assertEqual(created["tags"], ["research"])
        self.assertIn("rebeca.yaml", created["files"])
        with redirect_stdout(io.StringIO()):
            self.assertEqual(
                main(
                    prefix
                    + ["edit", "plates", "--version", "1", "--tag", "analysis", "--tag", "ANALYSIS"]
                ),
                0,
            )
        workspace = AuthoringWorkspace(directory)
        self.assertEqual(workspace.call("read", "plates")["tags"], ["analysis"])
        with redirect_stdout(io.StringIO()):
            self.assertEqual(main(prefix + ["edit", "plates", "--version", "2", "--clear-tags"]), 0)
        project = workspace.call("read", "plates")
        self.assertEqual(project["tags"], [])
        self.assertEqual(project["files"], created["files"])
        self.assertEqual(project["version"], 3)
        self.assertEqual(len(workspace.call("project_list")["projects"]), 1)

    def test_existing_drafts_gain_tags_without_creating_container_projects(self):
        path = self.root / "old.sqlite3"
        db = sqlite3.connect(path)
        db.execute(
            "CREATE TABLE authoring_drafts (workflow_id TEXT PRIMARY KEY, name TEXT NOT NULL, version INTEGER NOT NULL, archived INTEGER NOT NULL DEFAULT 0, files TEXT NOT NULL)"
        )
        db.execute(
            "INSERT INTO authoring_drafts VALUES ('existing','Existing',7,0,?)",
            (json.dumps(FILES),),
        )
        # Abandoned experimental grouping metadata must not become applications.
        db.execute(
            "CREATE TABLE authoring_projects (project_id TEXT PRIMARY KEY, name TEXT, folder TEXT, version INTEGER)"
        )
        db.execute(
            "INSERT INTO authoring_projects VALUES ('group','Old container','Research/Plates',1)"
        )
        db.commit()
        db.close()
        store = DraftStore(path)
        try:
            projects = ProjectService(store)
            self.assertEqual([p["project_id"] for p in projects.list()], ["existing"])
            original = projects.read("existing")
            self.assertEqual(original["version"], 7)
            self.assertEqual(original["tags"], [])
            self.assertEqual(original["files"], FILES)
            projects.update("existing", 7, tags=["plates"])
        finally:
            store.close()
        reopened = DraftStore(path)
        try:
            self.assertEqual(reopened.read("existing")["tags"], ["plates"])
            self.assertEqual(reopened.read("existing")["files"], FILES)
        finally:
            reopened.close()

    def test_invalid_tags_cannot_create_or_modify_a_project(self):
        for tags in ([""], ["a" * 41], ["line\nbreak"], ["comma,tag"], ["x"] * 21, "plates"):
            with self.subTest(tags=tags), self.assertRaises(DraftError):
                self.projects.update("lab", 2, name="Must not change", tags=tags)
            self.assertEqual(self.projects.read("lab")["version"], 2)
            self.assertEqual(self.projects.read("lab")["name"], "Lab")
        with self.assertRaises(DraftError):
            self.projects.create("invalid", "Invalid", FILES, tags=[""])
        self.assertEqual(len(self.projects.list()), 1)

    def test_snapshot_is_commit_pinned_without_checkout_hooks_or_action_imports(self):
        marker = self.root / "must-not-run"
        (self.app / "actions.py").write_text(
            f"from pathlib import Path\nPath({str(marker)!r}).touch()\ndef summarize(ctx): return {{}}\n"
        )
        (self.app / "rebeca.editor.json").write_text('{"positions": "old layout"}')
        self.commit()
        hook = self.repo / ".git/hooks/post-checkout"
        hook.write_text(f'#!/bin/sh\ntouch "{marker}"\n')
        hook.chmod(0o755)
        before = self.command("rev-parse", "HEAD")
        snapshot = GitAdapter(self.repo).snapshot("main", "apps/lab")
        self.assertEqual(snapshot["commit"], before.decode().strip())
        self.assertIn("must-not-run", snapshot["files"]["actions.py"])
        self.assertNotIn("rebeca.editor.json", snapshot["files"])
        self.assertFalse(marker.exists())
        self.assertEqual(self.command("rev-parse", "HEAD"), before)
        # Uncommitted working-tree edits must never enter a commit import.
        (self.app / "actions.py").write_text("uncommitted")
        self.assertNotEqual(
            GitAdapter(self.repo).snapshot("main", "apps/lab")["files"]["actions.py"], "uncommitted"
        )

    def test_sync_merges_different_files_and_retains_local_edits(self):
        local = {**FILES, "actions.py": FILES["actions.py"] + "\n# Local edit\n"}
        self.store.update("lab", 2, files=local)
        (self.app / "rebeca.yaml").write_text(
            FILES["rebeca.yaml"].replace("name: Lab tools", "name: Incoming tools")
        )
        self.commit()
        preview = self.git.preview("lab")
        self.assertTrue(preview["local_changes"])
        self.assertEqual(preview["conflicts"], [])
        self.assertIn("Incoming tools", preview["diff"])
        saved = self.git.sync("lab", 3, preview["incoming_commit"])
        self.assertIn("Local edit", saved["files"]["actions.py"])
        self.assertIn("Incoming tools", saved["files"]["rebeca.yaml"])
        self.assertFalse(self.git.provenance("lab")["source_matches_commit"])
        self.assertNotIn(str(self.repo), json.dumps(preview))

    def test_external_python_edit_is_checked_then_design_export_preserves_it(self):
        workspace = AuthoringWorkspace(self.root / "workspace")
        marker = self.root / "must-not-import"
        python = (
            FILES["actions.py"] + f"\nfrom pathlib import Path\nPath({str(marker)!r}).touch()\n"
        )
        (self.app / "actions.py").write_text(python)
        (self.app / "helpers.py").write_text("def broken(:")
        self.commit()
        incoming = self.git.preview("lab")
        self.git.sync("lab", 2, incoming["incoming_commit"])
        invalid = workspace.call("validate", "lab")
        self.assertFalse(invalid["valid"])
        self.assertEqual(invalid["diagnostics"][0]["file"], "helpers.py")
        from rebeca.authoring_api import AuthoringFailure

        with self.assertRaises(AuthoringFailure):
            workspace.call("publish", "lab", expected_version=3)
        (self.app / "helpers.py").write_text("VALUE = 42\n")
        self.commit()
        incoming = self.git.preview("lab")
        self.git.sync("lab", 3, incoming["incoming_commit"])
        self.assertTrue(workspace.call("validate", "lab")["valid"])
        design = workspace.call("design", "lab")
        design["definition"]["name"] = "Edited after external validation"
        saved = workspace.call(
            "design_update", "lab", expected_version=4, definition=design["definition"]
        )
        exported = workspace.call("export", "lab")
        self.assertEqual(exported["files"]["actions.py"], python)
        self.assertEqual(exported["files"]["helpers.py"], "VALUE = 42\n")
        self.assertEqual(saved["files"], exported["files"])
        patch = self.git.patch("lab")
        self.command("apply", "--check", "--directory=apps/lab", "-", input=patch["patch"].encode())
        self.command("apply", "--directory=apps/lab", "-", input=patch["patch"].encode())
        self.assertEqual((self.app / "rebeca.yaml").read_text(), exported["files"]["rebeca.yaml"])
        self.assertEqual((self.app / "actions.py").read_text(), python)
        self.commit()
        self.assertFalse(marker.exists())

    def test_conflicts_stale_draft_and_moved_refs_cannot_overwrite(self):
        local = {**FILES, "actions.py": FILES["actions.py"] + "\n# Local\n"}
        self.store.update("lab", 2, files=local)
        (self.app / "actions.py").write_text(FILES["actions.py"] + "\n# Remote\n")
        self.commit()
        preview = self.git.preview("lab")
        self.assertEqual(preview["conflicts"], ["actions.py"])
        with self.assertRaises(DraftError):
            self.git.sync("lab", 3, preview["incoming_commit"])
        self.assertEqual(self.store.read("lab")["files"], local)
        with self.assertRaises(DraftError):
            self.git.sync("lab", 2, preview["incoming_commit"])
        (self.app / "notes.txt").write_text("Another commit\n")
        self.commit()
        with self.assertRaises(DraftError):
            self.git.sync("lab", 3, preview["incoming_commit"])

    def test_patch_applies_to_the_base_commit_including_new_deleted_and_no_newline_files(self):
        before = {"actions.py": "one", "deleted.txt": "delete\n", "empty.txt": ""}
        after = {"actions.py": "two", "new file.txt": "new", "new-empty.txt": ""}
        checkout = self.root / "patch"
        checkout.mkdir()
        for name, contents in before.items():
            (checkout / name).write_text(contents)
        patch = source_diff(before, after)
        subprocess.run(
            ["git", "apply", "--unsafe-paths", "-"],
            cwd=checkout,
            input=patch.encode(),
            capture_output=True,
            check=True,
        )
        actual = {p.name: p.read_text() for p in checkout.iterdir()}
        self.assertEqual(actual, after)

    def test_symlinks_invalid_refs_and_source_escape_are_rejected(self):
        (self.app / "bad.py").symlink_to("actions.py")
        self.commit()
        with self.assertRaises(DraftError):
            GitAdapter(self.repo).snapshot("main", "apps/lab")
        for ref, directory in [("--help", ""), ("HEAD", "../outside"), ("HEAD", "apps//lab")]:
            with self.assertRaises(DraftError):
                GitAdapter(self.repo).snapshot(ref, directory)

    def test_http_projects_design_and_git_share_service_versions_without_executing(self):
        workspace = AuthoringWorkspace(self.root / "workspace")
        client = TestClient(
            create_app(self.root / "workspace", "x" * 32),
            base_url="http://127.0.0.1",
            headers={"Authorization": "Bearer " + "x" * 32},
        )
        self.addCleanup(client.close)
        project = client.post(
            "/v1/projects",
            json={"project_id": "plates", "name": "Plates", "files": FILES, "tags": ["research"]},
        )
        self.assertEqual(project.status_code, 201)
        self.assertEqual(
            client.put(
                "/v1/projects/lab", json={"expected_version": 2, "tags": ["plates"]}
            ).status_code,
            200,
        )
        draft = workspace.call("read", "lab")
        self.assertEqual(draft["project_id"], "lab")
        self.assertEqual(draft["tags"], ["plates"])
        self.assertEqual(len(client.get("/v1/projects").json()["projects"]), 2)
        self.assertEqual(
            client.post(
                "/v1/projects",
                json={"project_id": "bad", "name": "Bad", "files": FILES, "folder": "Research"},
            ).status_code,
            422,
        )
        # Simulate a draft saved by the previous editor before layout became browser-only.
        with self.store.db:
            self.store.db.execute(
                "UPDATE authoring_drafts SET files=? WHERE workflow_id='lab'",
                (json.dumps({**draft["files"], "rebeca.editor.json": '{"fill-review":{}}'}),),
            )
        self.assertNotIn("rebeca.editor.json", workspace.call("read", "lab")["files"])
        design = client.get("/v1/projects/lab/design").json()
        original_python = draft["files"]["actions.py"]
        design["definition"]["canvas"]["pages"]["home"]["name"] = "Edited visually"
        payload = {
            "expected_version": 3,
            "definition": design["definition"],
        }
        self.assertEqual(client.put("/v1/projects/lab/design", json=payload).status_code, 200)
        saved = workspace.call("read", "lab")
        self.assertEqual(saved["files"]["actions.py"], original_python)
        raw = json.loads(
            self.store.db.execute(
                "SELECT files FROM authoring_drafts WHERE workflow_id='lab'"
            ).fetchone()[0]
        )
        self.assertNotIn("rebeca.editor.json", raw)
        self.assertIn("Edited visually", saved["files"]["rebeca.yaml"])
        self.assertEqual(client.put("/v1/projects/lab/design", json=payload).status_code, 409)
        self.assertEqual(
            client.get("/v1/projects/lab/preview?page=hitpick").json()["canvas"]["blocks"][1][
                "type"
            ],
            "SELECTOR_INPUT_MULTIVALUE",
        )
        git = client.get("/v1/projects/lab/git").json()
        self.assertEqual(
            client.post(
                "/v1/projects/lab/git/sync",
                json={"expected_version": 3, "expected_commit": git["incoming_commit"]},
            ).status_code,
            409,
        )
        self.assertEqual(
            client.post(
                "/v1/projects/lab/git/sync",
                json={
                    "expected_version": 4,
                    "expected_commit": git["incoming_commit"],
                    "repository": "/arbitrary",
                },
            ).status_code,
            422,
        )
        invalid = copy.deepcopy(payload)
        invalid["expected_version"] = 4
        invalid["layout"] = {"fill-review": {"check": {"x": 250, "y": 30}}}
        self.assertEqual(client.put("/v1/projects/lab/design", json=invalid).status_code, 422)
        self.assertEqual(workspace.call("read", "lab")["version"], 4)
        # The API carries application structure only, never browser layout preferences.
        definition = design["definition"]
        definition["flows"]["fill-review"]["nodes"]["summarize"]["next"] = "done"
        del definition["flows"]["fill-review"]["nodes"]["check"]
        del definition["flows"]["fill-review"]["nodes"]["invalid"]
        workspace.call("design_update", "lab", expected_version=4, definition=definition)
        reconciled = workspace.call("design", "lab")
        self.assertNotIn("layout", reconciled)
        self.assertNotIn("rebeca.editor.json", workspace.call("export", "lab")["files"])

    def test_invalid_ci_fixtures_fail_before_state_creation_or_compute(self):
        events = self.root / "invalid-events.json"
        events.write_text("[]")
        directory = self.root / "must-not-create"
        with (
            redirect_stdout(io.StringIO()),
            redirect_stderr(io.StringIO()),
            self.assertRaises(SystemExit),
        ):
            main(
                [
                    "--state-dir",
                    str(directory),
                    "ci",
                    "lab",
                    "--repository",
                    str(self.repo),
                    "--subdirectory",
                    "apps/lab",
                    "--name",
                    "Lab",
                    "--build",
                    "--events",
                    str(events),
                ]
            )
        self.assertFalse(directory.exists())

    def test_ci_exact_commit_validation_publication_and_provenance_without_compute(self):
        state_dir = self.root / "ci"
        output = self.root / "receipt.json"
        with redirect_stdout(io.StringIO()):
            self.assertEqual(
                main(
                    [
                        "--state-dir",
                        str(state_dir),
                        "ci",
                        "lab",
                        "--repository",
                        str(self.repo),
                        "--ref",
                        "main",
                        "--subdirectory",
                        "apps/lab",
                        "--name",
                        "Lab",
                        "--publish",
                        "--tag",
                        "plates",
                        "--output",
                        str(output),
                    ]
                ),
                0,
            )
        receipt = json.loads(output.read_text())
        self.assertTrue(receipt["validation"]["valid"])
        self.assertTrue(receipt["git"]["source_matches_commit"])
        self.assertEqual(receipt["commit"], self.command("rev-parse", "HEAD").decode().strip())
        self.assertTrue((state_dir / "revisions" / receipt["revision"] / "rebeca.yaml").is_file())
        self.assertFalse((state_dir / "releases").exists())
        self.assertFalse((state_dir / "executions.sqlite3").exists())
        workspace = AuthoringWorkspace(state_dir)
        self.assertEqual(workspace.call("read", "lab")["tags"], ["plates"])
        published = workspace.call("publish", "lab", expected_version=receipt["version"])
        self.assertEqual(published["git"]["commit"], receipt["commit"])
        self.assertEqual(published["revision"], receipt["revision"])


class ProjectMCPTests(unittest.TestCase):
    def test_project_and_visual_design_tools_roundtrip_over_real_stdio(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        async def scenario(directory):
            params = StdioServerParameters(
                command=sys.executable,
                args=["-m", "rebeca.cli", "authoring", "mcp", "--state-dir", directory],
            )
            async with stdio_client(params) as (reader, writer):
                async with ClientSession(reader, writer, read_timeout_seconds=15) as session:
                    await session.initialize()
                    names = {t.name for t in (await session.list_tools()).tools}
                    self.assertTrue(
                        {
                            "create_project",
                            "update_project",
                            "read_design",
                            "update_design",
                            "preview_git_sync",
                            "sync_from_git",
                            "export_git_patch",
                        }
                        <= names
                    )
                    files = {
                        **reference()["demo_files"],
                        "actions.py": "raise RuntimeError('must not import')\ndef summarize(ctx): return {}\n",
                    }
                    result = await session.call_tool(
                        "create_project",
                        {"project_id": "lab", "name": "Lab", "files": files, "tags": ["plates"]},
                    )
                    self.assertFalse(result.is_error)
                    result = await session.call_tool(
                        "update_project",
                        {
                            "project_id": "lab",
                            "expected_version": 1,
                            "tags": ["plates", "analysis"],
                        },
                    )
                    self.assertEqual(result.structured_content["version"], 2)
                    self.assertEqual(result.structured_content["tags"], ["plates", "analysis"])
                    listed = await session.call_tool("list_projects", {})
                    self.assertEqual(len(listed.structured_content["projects"]), 1)
                    self.assertNotIn("move_workflow", names)
                    design = await session.call_tool("read_design", {"project_id": "lab"})
                    self.assertFalse(design.is_error)
                    definition = design.structured_content["definition"]
                    definition["workflows"]["tools"]["nodes"]["home"]["name"] = "Edited through MCP"
                    result = await session.call_tool(
                        "update_design",
                        {"project_id": "lab", "expected_version": 2, "definition": definition},
                    )
                    self.assertEqual(result.structured_content["version"], 3)
                    stale = await session.call_tool(
                        "update_design",
                        {"project_id": "lab", "expected_version": 2, "definition": definition},
                    )
                    self.assertTrue(stale.is_error)
                    self.assertEqual(stale.structured_content["error"]["code"], "conflict")
                    preview = await session.call_tool(
                        "preview_project", {"project_id": "lab", "page": "hitpick::configure"}
                    )
                    self.assertEqual(preview.structured_content["page"], "hitpick::configure")
                    self.assertFalse(preview.structured_content["executes_code"])

        with tempfile.TemporaryDirectory() as directory:
            asyncio.run(scenario(directory))
