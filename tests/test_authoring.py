"""Draft concurrency, source safety and immutable publication boundaries."""

import tempfile
import unittest
from pathlib import Path

from rebeca.authoring import DraftError, DraftStore, PublicationService, validate_source

ROOT = Path(__file__).resolve().parents[1]


class AuthoringTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.store = DraftStore(self.root / "drafts.sqlite3")
        self.addCleanup(self.store.close)
        self.service = PublicationService(self.root / "platform")
        self.addCleanup(self.service.close)
        self.files = {
            p.name: p.read_text()
            for p in (ROOT / "examples/third-workflow").iterdir()
            if p.is_file()
        }
        self.store.create("third", "Third", self.files)

    def test_independent_connections_reject_lost_updates_and_stale_publication(self):
        other = DraftStore(self.root / "drafts.sqlite3")
        self.addCleanup(other.close)
        stale = other.read("third")
        self.store.update("third", 1, name="Renamed")
        for operation in (
            lambda: other.update("third", stale["version"], files=self.files),
            lambda: other.publish("third", stale["version"], self.service),
        ):
            with self.assertRaises(DraftError) as error:
                operation()
            self.assertEqual(error.exception.code, "conflict")
        self.assertEqual(other.read("third")["name"], "Renamed")
        self.assertEqual(self.service.registry.inventory()["revisions"], [])

    def test_static_validation_publication_and_archive_preserve_deployments(self):
        marker = self.root / "executed"
        files = {
            **self.files,
            "actions.py": f"from pathlib import Path\nPath({str(marker)!r}).touch()\ndef run(ctx): pass\n",
        }
        self.store.update("third", 1, files=files)
        self.assertTrue(self.store.validate("third")["valid"])
        published = self.store.publish("third", 2, self.service)
        self.assertEqual(published, self.store.publish("third", 2, self.service))
        revision = published["revision"]
        self.service.deploy("third", revision, "tenant", "install", "definition", "*")
        self.store.archive("third", 2)
        self.assertEqual(self.store.list(), [])
        self.assertTrue(self.store.list(include_archived=True)[0]["archived"])
        self.assertEqual(self.store.export("third"), files)
        self.assertTrue((self.service.state_dir / "revisions" / revision).is_dir())
        self.assertEqual(len(self.service.registry.inventory()["deployments"]), 1)
        with self.assertRaises(DraftError):
            self.store.publish("third", 3, self.service)
        self.assertFalse(marker.exists())

    def test_draft_edits_do_not_change_existing_published_source(self):
        first = self.store.publish("third", 1, self.service)
        files = {**self.files, "actions.py": self.files["actions.py"].replace("one", "two")}
        self.store.update("third", 1, files=files)
        second = self.store.publish("third", 2, self.service)
        self.assertNotEqual(first["revision"], second["revision"])
        artifact = self.service.state_dir / "revisions" / first["revision"] / "actions.py"
        self.assertEqual(artifact.read_text(), self.files["actions.py"])

    def test_invalid_draft_is_editable_but_not_publishable(self):
        self.store.update("third", 1, files={**self.files, "actions.py": "def run(:\n"})
        result = self.store.validate("third")
        self.assertEqual(result["version"], 2)
        diagnostic = result["diagnostics"][0]
        self.assertEqual(diagnostic["file"], "actions.py")
        self.assertEqual(diagnostic["line"], 1)
        with self.assertRaises(SyntaxError):
            self.store.publish("third", 2, self.service)
        self.store.update("third", 2, files=self.files)
        self.assertTrue(self.store.validate("third")["valid"])

    def test_paths_and_limits_are_rejected_before_writing(self):
        for path in (
            "../escape",
            "/absolute",
            "a/../../escape",
            "a\\escape",
            "a//b",
            ".env",
            "folder/.secret",
            "a/./b",
            "C:escape",
            "x\x00y",
        ):
            with self.subTest(path=path), self.assertRaises(DraftError):
                self.store.update("third", 1, files={path: "text"})
        for files in (
            {"a": "x", "a/b": "x"},
            {"a": "x" * (256 * 1024 + 1)},
            {str(i): "x" for i in range(101)},
        ):
            with self.assertRaises(DraftError):
                self.store.update("third", 1, files=files)
        self.assertEqual(self.store.read("third")["version"], 1)

    def test_validation_diagnostics_for_missing_files_and_bad_yaml(self):
        self.assertEqual(
            validate_source({"actions.py": ""})["diagnostics"][0]["file"], "rebeca.yaml"
        )
        diagnostic = validate_source({"rebeca.yaml": "a: ["})["diagnostics"][0]
        self.assertEqual(diagnostic["file"], "rebeca.yaml")
        self.assertIsNotNone(diagnostic["line"])

    def test_export_is_detached_and_duplicate_create_preserves_source(self):
        exported = self.store.export("third")
        exported["actions.py"] = "modified"
        self.assertEqual(self.store.export("third"), self.files)
        with self.assertRaises(DraftError) as error:
            self.store.create("third", "Replacement", {"anything": ""})
        self.assertEqual(error.exception.code, "already_exists")
        self.assertEqual(self.store.read("third")["name"], "Third")
