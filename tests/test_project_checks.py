"""Project edits are inspected statically; module imports are execution-only."""

import json
import tempfile
import unittest
from pathlib import Path

from rebeca.authoring import validate_source
from rebeca.authoring_api import AuthoringWorkspace, reference
from rebeca.fixture_contract import validate_events
from rebeca.model import load


class ProjectCheckTests(unittest.TestCase):
    def setUp(self):
        self.files = reference()["dilution_files"]

    def test_validation_and_publication_never_import_project_or_helper_code(self):
        with tempfile.TemporaryDirectory() as directory:
            marker = Path(directory) / "must-not-execute"
            files = {
                **self.files,
                "helpers.py": f"from pathlib import Path\nPath({str(marker)!r}).touch()\n",
                "actions.py": "import helpers\n" + self.files["actions.py"],
            }
            workspace = AuthoringWorkspace(Path(directory) / "workspace")
            workspace.call("create", "project", name="Project", files=files)
            result = workspace.call("validate", "project")
            self.assertTrue(result["valid"])
            self.assertEqual(
                [c["status"] for c in result["checks"]], ["passed", "not_run", "not_run"]
            )
            self.assertFalse(result["test_plan"]["executed"])
            workspace.call("publish", "project", expected_version=1)
            self.assertFalse(marker.exists())

    def test_missing_or_invalid_handler_signatures_have_actionable_locations(self):
        cases = [
            ("def other(ctx): return {}", "missing_handler"),
            ("def calculate(): return {}", "handler_signature"),
            ("def calculate(ctx, required): return {}", "handler_signature"),
            ("def calculate(*, ctx): return {}", "handler_signature"),
            ("def calculate(ctx, *, required): return {}", "handler_signature"),
            ("def calculate(ctx): return {}\ndef calculate(ctx): return {}", "ambiguous_handler"),
        ]
        for source, code in cases:
            with self.subTest(source=source):
                result = validate_source({**self.files, "actions.py": source})
                self.assertFalse(result["valid"])
                self.assertEqual(result["diagnostics"][0]["code"], code)
                self.assertEqual(result["diagnostics"][0]["file"], "actions.py")
                self.assertEqual(result["checks"][1]["status"], "not_run")

    def test_callable_signatures_remain_python_without_evaluating_defaults(self):
        for declaration in [
            "async def calculate(ctx):",
            "def calculate(ctx, /):",
            "def calculate(ctx, optional=1):",
            "def calculate(*args, **kwargs):",
            "def calculate(ctx=never_evaluate_this()):",
        ]:
            with self.subTest(declaration=declaration):
                self.assertTrue(
                    validate_source(
                        {**self.files, "actions.py": declaration + "\n    return {}\n"}
                    )["valid"]
                )

    def test_nested_python_syntax_and_dependency_errors_identify_the_source_file(self):
        result = validate_source({**self.files, "pkg/helpers.py": "def broken(:"})
        self.assertFalse(result["valid"])
        self.assertEqual(result["diagnostics"][0]["file"], "pkg/helpers.py")
        self.assertEqual(result["diagnostics"][0]["line"], 1)
        for metadata in ["[project\ndependencies=[]", "[project]\ndependencies=[42]"]:
            result = validate_source({**self.files, "pyproject.toml": metadata})
            self.assertFalse(result["valid"])
            self.assertEqual(result["diagnostics"][0]["file"], "pyproject.toml")
        result = validate_source(
            {
                **self.files,
                "rebeca.yaml": self.files["rebeca.yaml"].replace(
                    "next: calculate", "next: missing"
                ),
            }
        )
        self.assertFalse(result["valid"])
        self.assertEqual(result["diagnostics"][0]["file"], "rebeca.yaml")

    def test_invalid_scenarios_are_reported_separately_from_structure(self):
        for source in [
            "[",
            '[{"event_id":"one","button_id":"missing"}]',
            '[{"event_id":"one","button_id":"calculate-button","inputs":{"renamed":"10"}}]',
        ]:
            report = validate_source({**self.files, "ci-events.json": source})
            self.assertTrue(report["valid"])
            self.assertEqual(report["test_plan"]["status"], "invalid")
            self.assertEqual(report["test_plan"]["diagnostics"][0]["file"], "ci-events.json")
            self.assertFalse(report["test_plan"]["executed"])

    def test_suggestions_expose_missing_assertions_and_do_not_invent_expected_answers(self):
        events = [
            {
                "event_id": "smoke",
                "button_id": "calculate-button",
                "inputs": {"stock": "10", "target": "2", "volume": "100"},
            }
        ]
        report = validate_source({**self.files, "ci-events.json": json.dumps(events)})
        plan = report["test_plan"]
        self.assertEqual(plan["event_count"], 1)
        self.assertEqual(plan["assertion_count"], 0)
        self.assertIn("add_assertions", {s["id"] for s in plan["suggestions"]})
        self.assertIn("branches", {s["id"] for s in plan["suggestions"]})
        self.assertIn("retry", plan["unreferenced_buttons"])
        self.assertNotIn("expected", plan)
        missing = validate_source({k: v for k, v in self.files.items() if k != "ci-events.json"})
        self.assertEqual(missing["test_plan"]["status"], "missing")

    def test_fixture_contract_rejects_nonfinite_inputs_unknown_updates_and_typos(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name, text in self.files.items():
                (root / name).write_text(text)
            spec = load(root / "rebeca.yaml")
        base = {"event_id": "one", "button_id": "calculate-button"}
        for changes in [
            {"inputs": {"stock": float("nan")}},
            {"expect_updates": {"typo": "value"}},
            {"expect_pages": "dilution::result"},
        ]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_events([{**base, **changes}], spec)
