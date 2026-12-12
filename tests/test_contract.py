import tempfile
import unittest
from pathlib import Path

from rebeca.benchling import render
from rebeca.model import DefinitionError, load

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "examples/hello-canvas/rebeca.yaml").read_text()


class ContractTests(unittest.TestCase):
    def check_source(self, source, actions="def greet(ctx): return {}"):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "rebeca.yaml"
            path.write_text(source)
            (path.parent / "actions.py").write_text(actions)
            return load(path)

    def test_example_compiles_to_documented_blocks(self):
        payload = render(self.check_source(SOURCE))
        self.assertEqual(
            payload["blocks"][0], {"id": "status", "type": "MARKDOWN", "value": "Ready to run."}
        )
        self.assertEqual(payload["blocks"][1]["type"], "BUTTON")

    def test_customer_code_is_not_executed(self):
        self.check_source(
            SOURCE, "raise RuntimeError('must not execute')\ndef greet(ctx): return {}"
        )

    def test_rejects_ambiguous_or_invalid_definitions(self):
        cases = [
            SOURCE.replace("greet-button", "status"),
            SOURCE.replace("action: greet", "action: missing"),
            SOURCE.replace("schema_version: 1", "schema_version: true"),
            SOURCE + "name: duplicate\n",
            SOURCE.replace("type: text", "type: arbitrary"),
            SOURCE.replace("type: text", "type: []"),
            SOURCE.replace("label: Say hello", "label: Say hello\n      typo: value"),
        ]
        for source in cases:
            with self.subTest(source=source), self.assertRaises(DefinitionError):
                self.check_source(source)

    def test_missing_handler_fails(self):
        with self.assertRaises(DefinitionError):
            self.check_source(SOURCE, "def other(ctx): pass")
