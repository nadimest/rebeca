"""Bounded declarative flow evaluation; no eval, imports or provider APIs.

Validation is static. ``run_flow`` is called only by an explicit action worker.
Page nodes end an invocation; another user event starts the next invocation.
"""

import copy
import inspect
import json


NODE_FIELDS = {
    "action": ("type", "action", "next"),
    "branch": ("type", "value", "equals", "then", "else"),
    "subflow": ("type", "flow", "inputs", "outputs", "next"),
    "page": ("type", "page"),
    "end": ("type", "outputs"),
}


def successors(node):
    if node["type"] == "branch":
        return [node["then"], node["else"]]
    return [node["next"]] if "next" in node else []


def validate_flows(spec):
    from .model import DefinitionError, INPUT_TYPES, _fields, _text, all_components

    flows = spec.get("flows", {})
    if not isinstance(flows, dict) or len(flows) > 100:
        raise DefinitionError("flows must be a mapping with at most 100 entries")
    if set(flows) & set(spec["actions"]):
        raise DefinitionError("Flow and action names must be distinct")
    inputs = {c["id"] for c in all_components(spec) if c["type"] in INPUT_TYPES}
    for flow in flows.values():
        _fields(flow, ("start", "nodes"), ("inputs", "outputs"))

    def names(values):
        if (
            not isinstance(values, list)
            or any(not isinstance(v, str) or not v for v in values)
            or len(set(values)) != len(values)
        ):
            raise DefinitionError("Flow input/output names must be unique strings")

    def source(value, parameters):
        if not isinstance(value, dict) or len(value) != 1:
            raise DefinitionError("Bindings require exactly one of literal, input, state, param")
        key, name = next(iter(value.items()))
        if key == "literal":
            json.dumps(name, allow_nan=False)
        elif key in {"input", "state", "param"}:
            _text(name, "binding name")
            if key == "input" and name not in inputs:
                raise DefinitionError(f"Unknown input binding: {name}")
            if key == "param" and name not in parameters:
                raise DefinitionError(f"Unknown flow parameter: {name}")
        else:
            raise DefinitionError("Unsupported binding source")

    calls = {}
    for name, flow in flows.items():
        _text(name, "flow ID")
        _fields(flow, ("start", "nodes"), ("inputs", "outputs"))
        names(flow.get("inputs", []))
        names(flow.get("outputs", []))
        nodes = flow["nodes"]
        if not isinstance(nodes, dict) or not 1 <= len(nodes) <= 100:
            raise DefinitionError("A flow must contain 1–100 nodes")
        calls[name] = []
        for node_id, node in nodes.items():
            _text(node_id, "node ID")
            if (
                not isinstance(node, dict)
                or not isinstance(node.get("type"), str)
                or node["type"] not in NODE_FIELDS
            ):
                raise DefinitionError("Unsupported flow node type")
            _fields(node, NODE_FIELDS[node["type"]])
            kind = node["type"]
            for target in successors(node):
                if not isinstance(target, str) or target not in nodes:
                    raise DefinitionError(f"Unknown node target: {target}")
            if kind == "action" and (
                not isinstance(node["action"], str) or node["action"] not in spec["actions"]
            ):
                raise DefinitionError("Unknown action node binding")
            if kind == "page" and (
                not isinstance(node["page"], str) or node["page"] not in spec["canvas"]["pages"]
            ):
                raise DefinitionError("Unknown navigation page")
            if kind == "branch":
                source(node["value"], flow.get("inputs", []))
                json.dumps(node["equals"], allow_nan=False)
            if kind in {"subflow", "end"}:
                if not isinstance(node["outputs"], dict):
                    raise DefinitionError("Flow outputs must be a mapping")
            if kind == "end":
                if set(node["outputs"]) != set(flow.get("outputs", [])):
                    raise DefinitionError("End node must supply all declared outputs")
                for value in node["outputs"].values():
                    source(value, flow.get("inputs", []))
            if kind == "subflow":
                child = node["flow"]
                if not isinstance(child, str) or child not in flows:
                    raise DefinitionError("Unknown subflow")
                if not isinstance(node["inputs"], dict) or set(node["inputs"]) != set(
                    flows[child].get("inputs", [])
                ):
                    raise DefinitionError("Subflow inputs must match its declared parameters")
                if set(node["outputs"]) != set(flows[child].get("outputs", [])):
                    raise DefinitionError("Subflow outputs must match its declared outputs")
                for value in node["inputs"].values():
                    source(value, flow.get("inputs", []))
                for value in node["outputs"].values():
                    _text(value, "output state key")
                calls[name].append(child)
        visited, active = set(), set()

        def visit(node_id):
            if not isinstance(node_id, str) or node_id not in nodes:
                raise DefinitionError("Unknown flow start node")
            if node_id in active:
                raise DefinitionError("Flow cycles must wait at a page for another event")
            if node_id in visited:
                return
            active.add(node_id)
            for target in successors(nodes[node_id]):
                visit(target)
            active.remove(node_id)
            visited.add(node_id)

        visit(flow["start"])
        if visited != set(nodes):
            raise DefinitionError("Flow contains unreachable nodes")

    heights, active = {}, set()

    def check_calls(name):
        if name in active:
            raise DefinitionError("Recursive subflows are unsupported")
        if name in heights:
            return heights[name]
        active.add(name)
        depth = 1
        for child in calls[name]:
            if any(n["type"] == "page" for n in flows[child]["nodes"].values()):
                raise DefinitionError("Reusable subflows must end with outputs, not navigate")
            depth = max(depth, 1 + check_calls(child))
        active.remove(name)
        if depth > 16:
            raise DefinitionError("Subflow nesting over 16 levels is unsupported")
        heights[name] = depth
        return depth

    for name in flows:
        check_calls(name)
    for component in all_components(spec):
        if (
            component["type"] == "button"
            and "flow" in component
            and flows[component["flow"]].get("inputs")
        ):
            raise DefinitionError("Button flows cannot require subflow parameters")


def resolve(value, ctx):
    key, name = next(iter(value.items()))
    return copy.deepcopy(
        name
        if key == "literal"
        else {
            "state": ctx.state,
            "input": ctx.inputs,
            "param": ctx.parameters,
        }[key].get(name)
    )


def requires_actions(spec, name):
    return any(
        n["type"] == "action" or (n["type"] == "subflow" and requires_actions(spec, n["flow"]))
        for n in spec["flows"][name]["nodes"].values()
    )


def equal_json(left, right):
    if isinstance(left, dict) and isinstance(right, dict):
        return left.keys() == right.keys() and all(equal_json(left[k], right[k]) for k in left)
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(equal_json(a, b) for a, b in zip(left, right))
    if type(left) in {int, float} and type(right) in {int, float}:
        return left == right
    return type(left) is type(right) and left == right


async def run_flow(spec, name, ctx, execute):
    """Run one bounded event in an explicitly selected execution boundary."""
    updates, trace = {}, []
    budget = 500

    async def run(name, parameters):
        nonlocal budget
        flow = spec["flows"][name]
        cursor = flow["start"]
        old_parameters = ctx.parameters
        ctx.parameters = parameters
        try:
            while True:
                budget -= 1
                if budget < 0:
                    raise ValueError("Flow exceeds the 500-step invocation limit")
                node = flow["nodes"][cursor]
                trace.append({"flow": name, "node": cursor})
                kind = node["type"]
                if kind == "action":
                    result = execute(spec["actions"][node["action"]][8:], ctx)
                    if inspect.isawaitable(result):
                        result = await result
                    if not isinstance(result, dict) or any(
                        not isinstance(v, str) for v in result.values()
                    ):
                        raise ValueError(
                            "Flow actions return text updates; background jobs are unsupported"
                        )
                    updates.update(result)
                    cursor = node["next"]
                elif kind == "branch":
                    actual = resolve(node["value"], ctx)
                    # JSON booleans and numbers are distinct in the contract.
                    equal = equal_json(actual, node["equals"])
                    cursor = node["then"] if equal else node["else"]
                elif kind == "subflow":
                    params = {k: resolve(v, ctx) for k, v in node["inputs"].items()}
                    result = await run(node["flow"], params)
                    for key, state_key in node["outputs"].items():
                        ctx.state[state_key] = result["outputs"][key]
                    cursor = node["next"]
                elif kind == "page":
                    return {"page": node["page"], "outputs": {}}
                else:
                    return {
                        "page": None,
                        "outputs": {k: resolve(v, ctx) for k, v in node["outputs"].items()},
                    }
        finally:
            ctx.parameters = old_parameters

    result = await run(name, {})
    return {"updates": updates, "page": result["page"], "trace": trace}
