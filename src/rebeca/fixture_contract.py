"""Provider-independent static fixture checks; no optional transports or execution."""

import json
import re

from .model import INPUT_TYPES, all_components, flatten, page_components


def json_value(value, limit=262144):
    encoded = json.dumps(value, allow_nan=False)
    if len(encoded.encode()) > limit:
        raise ValueError("Fixture data exceeds its JSON size limit")
    return json.loads(encoded)


def validate_events(events, spec):
    if not isinstance(events, list) or not 1 <= len(events) <= 20:
        raise ValueError("Supply 1–20 ordered synthetic fixture events")
    normalized = []
    allowed = {
        "event_id",
        "button_id",
        "inputs",
        "records",
        "expect_page",
        "expect_updates",
        "expect_state",
    }
    for event in events:
        if not isinstance(event, dict) or set(event) - allowed:
            raise ValueError("Fixture events must use supported event/input/assertion fields")
        if not isinstance(event.get("event_id"), str) or not re.fullmatch(
            r"[a-zA-Z0-9_-]{1,80}", event["event_id"]
        ):
            raise ValueError("Fixture event IDs use 1–80 letters, digits, underscores or hyphens")
        if not isinstance(event.get("button_id"), str) or not 1 <= len(event["button_id"]) <= 128:
            raise ValueError("Supply a bounded fixture button ID")
        item = {**event}
        for key in ["inputs", "records", "expect_updates", "expect_state"]:
            item.setdefault(key, {})
            if not isinstance(item[key], dict) or any(not isinstance(k, str) for k in item[key]):
                raise ValueError(f"Fixture {key} must be a mapping with text keys")
        if any(not isinstance(v, str) for v in item["expect_updates"].values()):
            raise ValueError("Expected text updates must be strings")
        if item.get("expect_page") is None:
            item.pop("expect_page", None)
        elif not isinstance(item["expect_page"], str) or not 1 <= len(item["expect_page"]) <= 128:
            raise ValueError("Expected screen must be a bounded page ID")
        normalized.append(item)
    events = json_value(normalized, limit=524288)
    if len({e["event_id"] for e in events}) != len(events):
        raise ValueError("Fixture event IDs must be unique")
    components = all_components(spec)
    buttons = {c["id"] for c in components if c["type"] == "button"}
    texts = {c["id"] for c in components if c["type"] == "text"}
    pages = spec["canvas"].get("pages", {"main": {}})
    inputs_by_button = {}
    for page in pages:
        items = list(flatten(page_components(spec, page)))
        inputs = {c["id"] for c in items if c["type"] in INPUT_TYPES}
        for button in (c for c in items if c["type"] == "button"):
            inputs_by_button[button["id"]] = inputs
    for event in events:
        if event["button_id"] not in buttons:
            raise ValueError("Fixture names an undeclared button: " + event["button_id"])
        if event.get("expect_page") is not None and event["expect_page"] not in pages:
            raise ValueError("Fixture expects an undeclared page")
        if set(event["inputs"]) - inputs_by_button[event["button_id"]]:
            raise ValueError("Fixture inputs must belong to the screen that owns its button")
        if set(event["expect_updates"]) - texts:
            raise ValueError("Fixture expects an undeclared text update")
        json_value(event["inputs"])
        json_value(event["records"])
    return events


def assertion_count(event):
    return (
        int(event.get("expect_page") is not None)
        + len(event.get("expect_updates", {}))
        + len(event.get("expect_state", {}))
    )


def passed_behaviour(result):
    """Use the same eligibility rule in deployment and project progress."""
    if not isinstance(result, dict):
        return False
    if "checks" in result:
        checks = result["checks"]
        if not isinstance(checks, dict) or not isinstance(checks.get("behaviour"), dict):
            return False
        behaviour = checks["behaviour"]
        if (
            behaviour.get("status") != "passed"
            or not isinstance(behaviour.get("assertions"), int)
            or behaviour["assertions"] <= 0
            or behaviour.get("checked_assertions") != behaviour["assertions"]
        ):
            return False
        coverage = result.get("coverage")
        if not isinstance(coverage, dict):
            return False
        if (coverage.get("completed_actions") or coverage.get("unexecuted_actions")) and (
            not isinstance(checks.get("execution"), dict)
            or checks["execution"].get("status") != "passed"
        ):
            return False
    return (
        result.get("fixture_only") is True
        and isinstance(result.get("events"), list)
        and bool(result.get("events"))
        and all(isinstance(e, dict) and e.get("status") == "succeeded" for e in result["events"])
    )
