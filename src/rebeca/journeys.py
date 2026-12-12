"""Workflow-owned screens, statically lowered to bounded interaction graphs.

The source is schema 3. The schema-2-shaped execution plan is derived in memory;
Python is never imported to compile, preview or validate a journey.
"""

import copy
import re

from .model import DefinitionError, _fields, _text, flatten


NODE_FIELDS = {
    "screen": ("type", "components"),
    "action": ("type", "action", "next"),
    "branch": ("type", "value", "equals", "then", "else"),
    "subflow": ("type", "flow", "inputs", "outputs", "next"),
    "workflow": ("type", "workflow"),
}


def identity(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", value):
        raise DefinitionError("Workflow and node IDs use 1–80 letters, numbers, _ or -")


def screen_key(workflow, screen):
    return f"{workflow}::{screen}"


def event_key(workflow, screen, button):
    return f"{workflow}::{screen}::{button}"


def successors(node):
    if node["type"] == "screen":
        return [c["next"] for c in flatten(node["components"]) if c["type"] == "button"]
    if node["type"] == "branch":
        return [node["then"], node["else"]]
    return [node["next"]] if "next" in node else []


def compile_journeys(source):
    """Validate ownership and lower each screen event up to the next screen wait."""
    _fields(
        source,
        ("schema_version", "name", "actions", "initial_workflow", "workflows"),
        ("subflows", "scientific"),
    )
    workflows = source["workflows"]
    if not isinstance(workflows, dict) or not 1 <= len(workflows) <= 100:
        raise DefinitionError("Supply between 1 and 100 workflows")
    if (
        not isinstance(source["initial_workflow"], str)
        or source["initial_workflow"] not in workflows
    ):
        raise DefinitionError("Unknown initial workflow")
    subflows = source.get("subflows", {})
    if not isinstance(subflows, dict) or len(subflows) > 100:
        raise DefinitionError("subflows must be a mapping with at most 100 entries")
    if set(subflows) & set(workflows):
        raise DefinitionError("Workflow and reusable subflow IDs must be distinct")
    for name in subflows:
        identity(name)
    pages, flows = {}, copy.deepcopy(subflows)
    for name, flow in subflows.items():
        if not isinstance(flow, dict) or not isinstance(flow.get("nodes"), dict):
            raise DefinitionError("Reusable subflows require start and nodes")
        if any(
            not isinstance(n, dict) or n.get("type") in {"screen", "page", "workflow"}
            for n in flow["nodes"].values()
        ):
            raise DefinitionError("Reusable subflows return outputs; screens belong to workflows")
    for workflow_id, workflow in workflows.items():
        identity(workflow_id)
        _fields(workflow, ("start", "nodes"), ("name",))
        if "name" in workflow:
            _text(workflow["name"], "workflow name")
        nodes = workflow["nodes"]
        if not isinstance(nodes, dict) or not 1 <= len(nodes) <= 100:
            raise DefinitionError("A workflow must contain 1–100 nodes")
        if not isinstance(workflow["start"], str) or workflow["start"] not in nodes:
            raise DefinitionError("Unknown workflow start node")
        if (
            not isinstance(nodes[workflow["start"]], dict)
            or nodes[workflow["start"]].get("type") != "screen"
        ):
            raise DefinitionError("A workflow starts at a screen and waits for user input")
        for node_id, node in nodes.items():
            identity(node_id)
            if (
                not isinstance(node, dict)
                or not isinstance(node.get("type"), str)
                or node["type"] not in NODE_FIELDS
            ):
                raise DefinitionError("Unsupported workflow node type")
            _fields(node, NODE_FIELDS[node["type"]], ("name",) if node["type"] == "screen" else ())
            if "name" in node:
                _text(node["name"], "screen name")
            if node["type"] == "screen":
                # Validate component structure before walking nested children.
                from .model import validate_components

                components = copy.deepcopy(node["components"])

                def convert(items, depth=0):
                    if not isinstance(items, list) or not 1 <= len(items) <= 100 or depth > 4:
                        raise DefinitionError(
                            "Screen containers require 1–100 components; sections nest at most four levels"
                        )
                    for c in items:
                        if not isinstance(c, dict):
                            raise DefinitionError("Each component must be a mapping")
                        if c.get("type") == "button":
                            _fields(c, ("id", "type", "label", "next"))
                            _text(c["next"], "button destination")
                            c["flow"] = event_key(workflow_id, node_id, c["id"])
                            del c["next"]
                        if c.get("type") == "section":
                            convert(c.get("children"), depth + 1)

                convert(components)
                targets = {c["flow"]: {} for c in flatten(components) if c["type"] == "button"}
                validate_components(components, source["actions"], targets, set(), 2)
                pages[screen_key(workflow_id, node_id)] = {
                    "name": workflow.get("name", workflow_id) + " / " + node.get("name", node_id),
                    "components": components,
                }
            if node["type"] == "subflow" and (
                not isinstance(node["flow"], str) or node["flow"] not in subflows
            ):
                raise DefinitionError("Call a declared reusable subflow, not another workflow")
            if node["type"] == "workflow":
                target = node["workflow"]
                if not isinstance(target, str) or target not in workflows:
                    raise DefinitionError("Unknown destination workflow")
            for target in successors(node):
                if not isinstance(target, str) or target not in nodes:
                    raise DefinitionError(f"Unknown node in workflow {workflow_id}: {target}")
        visited = set()

        def visit(cursor):
            if cursor in visited:
                return
            visited.add(cursor)
            for target in successors(nodes[cursor]):
                visit(target)

        visit(workflow["start"])
        if visited != set(nodes):
            raise DefinitionError(f"Workflow {workflow_id} contains unreachable nodes")
        # A run includes only nodes reachable from its button until a screen wait.
        for screen_id, screen in nodes.items():
            if screen["type"] != "screen":
                continue
            for button in flatten(screen["components"]):
                if button["type"] != "button":
                    continue
                plan = {}

                def lower(cursor):
                    if cursor in plan:
                        return
                    node = copy.deepcopy(nodes[cursor])
                    kind = node["type"]
                    if kind == "screen":
                        node = {"type": "page", "page": screen_key(workflow_id, cursor)}
                    elif kind == "workflow":
                        target = node["workflow"]
                        target_flow = workflows[target]
                        if not isinstance(target_flow, dict) or not isinstance(
                            target_flow.get("start"), str
                        ):
                            raise DefinitionError("Destination workflow requires a start screen")
                        node = {"type": "page", "page": screen_key(target, target_flow["start"])}
                    plan[cursor] = node
                    if kind not in {"screen", "workflow"}:
                        for target in successors(node):
                            lower(target)

                lower(button["next"])
                flows[event_key(workflow_id, screen_id, button["id"])] = {
                    "start": button["next"],
                    "nodes": plan,
                }
    # Existing static validation checks bindings, subflow contracts and event cycles.
    if len(pages) > 100 or len(flows) > 100:
        raise DefinitionError(
            "An application supports at most 100 screens and 100 interaction/subflow plans"
        )
    initial = source["initial_workflow"]
    result = {
        "schema_version": 2,
        "name": source["name"],
        "actions": copy.deepcopy(source["actions"]),
        "canvas": {
            "initial_page": screen_key(initial, workflows[initial]["start"]),
            "pages": pages,
        },
        "flows": flows,
    }
    if "scientific" in source:
        result["scientific"] = copy.deepcopy(source["scientific"])
        # Scientific operations identify one explicit screen button in schema 3.
        operation = result["scientific"]["action"]
        if not isinstance(operation, str) or operation not in flows:
            raise DefinitionError(
                "Scientific action must name a compiled workflow::screen::button operation"
            )
    return result
