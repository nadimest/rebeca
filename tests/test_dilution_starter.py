"""Numerical and user-journey checks through the actual trusted-local runner."""

import json
import tempfile
import unittest
from pathlib import Path

from rebeca.authoring_api import AuthoringWorkspace, reference
from rebeca.compute import ComputeService
from rebeca.runtime import LocalRuntime

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples/dilution-calculator"


class DilutionStarterTests(unittest.TestCase):
    def event(self, button="calculate-button", inputs=None, event_id="calculate"):
        return {
            "event_id": event_id,
            "canvas_id": "dilution-demo",
            "button_id": button,
            "inputs": inputs or {},
        }

    def test_packaged_source_matches_example_and_authoring_never_imports_actions(self):
        files = reference()["dilution_files"]
        expected = {p.name: p.read_text() for p in EXAMPLE.iterdir() if p.is_file()}
        self.assertEqual(files, expected)
        with tempfile.TemporaryDirectory() as directory:
            marker = Path(directory) / "must-not-import"
            files = {
                **files,
                "actions.py": f"from pathlib import Path\nPath({str(marker)!r}).touch()\n"
                + files["actions.py"],
            }
            workspace = AuthoringWorkspace(Path(directory) / "workspace")
            workspace.call("create", "dilution", name="Dilution", files=files)
            self.assertTrue(workspace.call("validate", "dilution")["valid"])
            workspace.call("preview", "dilution")
            revision = workspace.call("publish", "dilution", expected_version=1)["revision"]
            review = ComputeService(Path(directory) / "workspace").review("dilution", revision)
            self.assertEqual(review["fixtures_source"], "ci-events.json")
            supplied = json.loads(files["ci-events.json"])
            self.assertEqual(len(review["fixtures"]), len(supplied))
            for actual, fixture in zip(review["fixtures"], supplied, strict=True):
                for key, value in fixture.items():
                    self.assertEqual(actual[key], value)
            self.assertFalse(review["policy"]["enabled"])
            self.assertEqual(review["operations"], [])
            workspace.call(
                "update", "dilution", expected_version=1, files={**files, "ci-events.json": "["}
            )
            fallback_revision = workspace.call("publish", "dilution", expected_version=2)[
                "revision"
            ]
            fallback = ComputeService(Path(directory) / "workspace").review(
                "dilution", fallback_revision
            )
            self.assertEqual(fallback["fixtures_source"], "invalid")
            self.assertEqual(fallback["fixtures"], [])
            self.assertEqual(fallback["test_plan"]["status"], "invalid")
            self.assertFalse(marker.exists())

    def test_supplied_journey_checks_numbers_correction_and_clears_old_results(self):
        fixtures = json.loads((EXAMPLE / "ci-events.json").read_text())
        events = json.loads((EXAMPLE / "events.json").read_text())
        with LocalRuntime(EXAMPLE / "rebeca.yaml") as runtime:
            for event, fixture in zip(events, fixtures, strict=True):
                result = runtime.dispatch(event)
                self.assertEqual(result["page"], fixture["expect_page"])
                for key, expected in fixture.get("expect_state", {}).items():
                    self.assertEqual(result["state"][key], expected)
                if result["page"] == "dilution::invalid":
                    self.assertEqual(result["state"]["result"], "")
                    self.assertIn("cannot increase", result["state"]["error"])
            self.assertIn("10 µL", result["state"]["result"])
            self.assertIn("90 µL", result["state"]["result"])

    def test_documented_edit_changes_reminder_without_changing_calculation(self):
        inputs = {"stock": "10", "target": "0.15", "volume": "100"}
        with LocalRuntime(EXAMPLE / "rebeca.yaml") as runtime:
            original = runtime.dispatch(self.event(inputs=inputs))["state"]
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)
            for name, text in reference()["dilution_files"].items():
                (source / name).write_text(text)
            actions = source / "actions.py"
            actions.write_text(
                actions.read_text()
                .replace("if stock_ul < 1:", "if stock_ul < 2:")
                .replace("below 1 µL", "below 2 µL")
            )
            with LocalRuntime(source / "rebeca.yaml") as runtime:
                changed = runtime.dispatch(self.event(inputs=inputs))["state"]
        self.assertNotIn("below", original["result"])
        self.assertIn("below 2 µL", changed["result"])
        self.assertAlmostEqual(changed["stock_ul"], 1.5)
        self.assertAlmostEqual(changed["diluent_ul"], 98.5)
        self.assertEqual(original["stock_ul"], changed["stock_ul"])

    def test_invalid_numbers_never_produce_a_recipe(self):
        for value in ["", "abc", "0", "-1", "NaN", "inf", "1e999", "1,5"]:
            with self.subTest(value=value), LocalRuntime(EXAMPLE / "rebeca.yaml") as runtime:
                result = runtime.dispatch(
                    self.event(inputs={"stock": "10", "target": value, "volume": "100"})
                )
                self.assertEqual(result["page"], "dilution::invalid")
                self.assertFalse(result["state"]["valid"])
                self.assertIsNone(result["state"]["stock_ul"])
                self.assertIn("Target concentration", result["state"]["error"])

    def test_equal_concentrations_small_transfer_and_decimal_volumes(self):
        cases = [
            ("10", "100", 100.0, 0.0, "no diluent"),
            ("0.05", "100", 0.5, 99.5, "below 1 µL"),
            ("2", "12.5", 2.5, 10.0, "Final volume: 12.5"),
        ]
        for target, volume, stock, diluent, message in cases:
            with self.subTest(target=target), LocalRuntime(EXAMPLE / "rebeca.yaml") as runtime:
                result = runtime.dispatch(
                    self.event(inputs={"stock": "10", "target": target, "volume": volume})
                )["state"]
                self.assertTrue(result["valid"])
                self.assertAlmostEqual(result["stock_ul"], stock)
                self.assertAlmostEqual(result["diluent_ul"], diluent)
                self.assertIn(message, result["result"])
                self.assertAlmostEqual(result["stock_ul"] + result["diluent_ul"], float(volume))


if __name__ == "__main__":
    unittest.main()
