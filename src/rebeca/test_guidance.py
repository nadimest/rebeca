"""Static test preparation and suggestions. Expected scientific answers are user-owned."""

import json
from pathlib import Path

from .fixture_contract import assertion_count, validate_events
from .model import INPUT_TYPES, all_components


def test_plan(root, spec):
    path = Path(root) / "ci-events.json"
    events, diagnostics = [], []
    status = "missing"
    if path.exists():
        try:
            events = validate_events(json.loads(path.read_text()), spec)
            status = "ready"
        except (ValueError, TypeError) as exc:
            status = "invalid"
            diagnostics.append(
                {"code": "invalid_fixtures", "file": "ci-events.json", "message": str(exc)}
            )
    components = all_components(spec)
    buttons = {c["id"] for c in components if c["type"] == "button"}
    referenced = {e["button_id"] for e in events}
    assertions = sum(assertion_count(e) for e in events)
    suggestions = []

    def suggest(key, title, detail):
        suggestions.append({"id": key, "title": title, "detail": detail})

    if status == "missing":
        suggest(
            "add_scenario",
            "Add a repeatable scenario",
            "Save ordered sample interactions in ci-events.json. Choose inputs and independently known expected screens and results.",
        )
    if status == "invalid":
        suggest(
            "repair_scenario",
            "Repair the supplied scenario",
            "The source can be structurally valid while its fixture file needs repair. The broken scenario will not be silently replaced.",
        )
    if events and not assertions:
        suggest(
            "add_assertions",
            "Add behavioural assertions",
            "These events only check execution. Add expect_page, expect_state or expect_updates before calling this a behavioural test.",
        )
    if events and not any(e.get("expect_state") or e.get("expect_updates") for e in events):
        suggest(
            "assert_results",
            "Check the calculated result",
            "Screen assertions alone do not verify a formula. Add expected numerical state or displayed text from an independent calculation.",
        )
    if buttons - referenced:
        suggest(
            "cover_buttons",
            "Exercise unreferenced buttons",
            ", ".join(sorted(buttons - referenced))
            + ". Fixture references are a planning hint, not measured execution coverage.",
        )
    if any(c["type"] in INPUT_TYPES for c in components):
        suggest(
            "invalid_inputs",
            "Test invalid and boundary inputs",
            "Include empty/invalid input, zero or negative values where relevant, and values just below, equal to and above a rule's threshold. Define the expected rejection or result yourself.",
        )
    if any(
        n["type"] == "branch" for f in spec.get("flows", {}).values() for n in f["nodes"].values()
    ):
        suggest(
            "branches",
            "Check both outcomes and recovery",
            "Choose inputs for each condition outcome. After an error, correct the input and assert that stale results were cleared and the valid result can be produced.",
        )
    suggest(
        "regression",
        "Keep an independent regression example",
        "Retain known input/output cases after GUI, MCP or Git edits. Include units, rounding and appropriate tolerances when choosing expected values. JSON assertions currently compare exact values.",
    )
    return {
        "status": status,
        "file": "ci-events.json",
        "event_count": len(events),
        "assertion_count": assertions,
        "referenced_buttons": sorted(referenced),
        "unreferenced_buttons": sorted(buttons - referenced),
        "diagnostics": diagnostics,
        "suggestions": suggestions,
        "executed": False,
    }
