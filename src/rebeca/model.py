"""Load and validate app documents without importing customer Python."""

import ast
from pathlib import Path

import yaml


COMPONENT_FIELDS = {
    "text": ("id", "type", "text"),
    "button": ("id", "type", "label", "action"),
    "text_input": ("id", "type", "label"),
    "select": ("id", "type", "label", "options"),
    "entity_search": ("id", "type", "label", "entity_type"),
}

RICH_COMPONENT_FIELDS = {
    **COMPONENT_FIELDS,
    "section": ("id", "type", "children"),
    "dropdown": ("id", "type", "label", "dropdown_id"),
    "dropdown_multi": ("id", "type", "label", "dropdown_id"),
    "file_upload": ("id", "type", "label", "file_types", "max_files"),
    "table": ("id", "type", "name", "data_frame_id"),
    "chip": ("id", "type", "value"),
    "select_multi": ("id", "type", "label", "options"),
    "entity_search_multi": ("id", "type", "label", "entity_type"),
}
INPUT_TYPES = {
    "text_input",
    "select",
    "select_multi",
    "entity_search",
    "entity_search_multi",
    "dropdown",
    "dropdown_multi",
    "file_upload",
}
ENTITY_TYPES = {
    "dna_sequence",
    "dna_oligo",
    "aa_sequence",
    "custom_entity",
    "mixture",
    "box",
    "container",
    "location",
    "plate",
}


def initial_page(spec):
    return spec["canvas"].get("initial_page", "main")


def page_components(spec, page=None):
    if spec["schema_version"] == 1:
        return spec["canvas"]["components"]
    return spec["canvas"]["pages"][page or initial_page(spec)]["components"]


def flow_result_pages(spec, name):
    """Only terminal destinations in the selected interaction plan are admissible."""
    return {
        n["page"] if n["type"] == "page" else None
        for n in spec["flows"][name]["nodes"].values()
        if n["type"] in {"page", "end"}
    }


def flatten(components):
    for item in components:
        yield item
        if item["type"] == "section":
            yield from flatten(item["children"])


def all_components(spec):
    pages = spec["canvas"].get("pages")
    return (
        list(flatten(spec["canvas"]["components"]))
        if pages is None
        else [c for p in pages.values() for c in flatten(p["components"])]
    )


def validate_components(components, actions, flows, seen, version, depth=0):
    if not isinstance(components, list) or not components or len(components) > 100 or depth > 4:
        raise DefinitionError(
            "Components must contain 1–100 items; sections nest at most four levels"
        )
    for item in components:
        if not isinstance(item, dict):
            raise DefinitionError("Each component must be a mapping")
        kind = item.get("type")
        fields = RICH_COMPONENT_FIELDS if version == 2 else COMPONENT_FIELDS
        if not isinstance(kind, str) or kind not in fields:
            raise DefinitionError(f"Unsupported component type: {kind}")
        required = fields[kind]
        if kind == "button" and version == 2 and "flow" in item:
            required = ("id", "type", "label", "flow")
        optional = ("bind",) if version == 2 and kind in {"text", "chip"} else ()
        _fields(item, required, optional)
        for key in required:
            if key not in {"options", "children", "file_types", "max_files"}:
                _text(item[key], key)
        if "bind" in item:
            _text(item["bind"], "state binding")
        if item["id"] in seen:
            raise DefinitionError(f"Duplicate component ID: {item['id']}")
        seen.add(item["id"])
        if kind == "file_upload":
            if type(item["max_files"]) is not int or not 1 <= item["max_files"] <= 10:
                raise DefinitionError("File upload max_files must be between 1 and 10")
            if (
                not isinstance(item["file_types"], list)
                or not item["file_types"]
                or any(
                    not isinstance(v, str) or not v.startswith(".") or len(v) > 20
                    for v in item["file_types"]
                )
            ):
                raise DefinitionError("File upload types must be extension strings such as .csv")
        if kind == "section":
            validate_components(item["children"], actions, flows, seen, version, depth + 1)
        if kind in {"select", "select_multi"}:
            options = item["options"]
            if (
                not isinstance(options, list)
                or not options
                or any(not isinstance(v, str) or not v for v in options)
            ):
                raise DefinitionError("options must be nonempty strings")
            if len(set(options)) != len(options):
                raise DefinitionError("options must be unique")
        if (
            kind in {"entity_search", "entity_search_multi"}
            and item["entity_type"] not in ENTITY_TYPES
        ):
            raise DefinitionError("Unsupported entity_type")
        if kind == "button":
            target = item.get("flow", item.get("action"))
            if target not in (flows if "flow" in item else actions):
                raise DefinitionError(f"Unknown button binding: {target}")


def validate_inputs(components, inputs):
    allowed = {c["id"]: c for c in components if c["type"] in INPUT_TYPES}
    if not isinstance(inputs, dict):
        raise DefinitionError("Inputs must be a mapping")
    for key, value in inputs.items():
        if key not in allowed:
            raise DefinitionError(f"Invalid input: {key}")
        c = allowed[key]
        multi = c["type"].endswith("_multi") or c["type"] == "file_upload"
        if value is not None:
            if multi:
                if (
                    not isinstance(value, list)
                    or len(value) > (c["max_files"] if c["type"] == "file_upload" else 100)
                    or any(not isinstance(v, str) for v in value)
                ):
                    raise DefinitionError(f"Invalid multi-value input: {key}")
            elif not isinstance(value, str):
                raise DefinitionError(f"Invalid string input: {key}")
            if c["type"] in {"select", "select_multi"} and any(
                v not in c["options"] for v in (value if multi else [value])
            ):
                raise DefinitionError(f"Invalid selection: {key}")


class DefinitionError(ValueError):
    pass


class UniqueLoader(yaml.SafeLoader):
    pass


def _mapping(loader, node):
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node)
        if not isinstance(key, str):
            raise DefinitionError("YAML keys must be strings")
        if key in result:
            raise DefinitionError(f"Duplicate YAML key: {key}")
        result[key] = loader.construct_object(value_node)
    return result


UniqueLoader.add_constructor("tag:yaml.org,2002:map", _mapping)


def _fields(value, required, optional=()):
    if not isinstance(value, dict):
        raise DefinitionError("Expected a mapping")
    missing = set(required) - value.keys()
    unknown = value.keys() - set(required) - set(optional)
    if missing or unknown:
        raise DefinitionError(
            f"Missing fields: {sorted(missing)}; unknown fields: {sorted(unknown)}"
        )


def _text(value, label):
    if not isinstance(value, str) or not value.strip():
        raise DefinitionError(f"{label} must be a nonempty string")


def load(path: Path) -> dict:
    spec = yaml.load(path.read_text(), Loader=UniqueLoader)
    version = spec.get("schema_version") if isinstance(spec, dict) else None
    if type(version) is not int or version not in {1, 2, 3}:
        raise DefinitionError("Only schema_version: 1, 2 or 3 is supported")
    if version == 3:
        from .journeys import compile_journeys

        spec = compile_journeys(spec)
        version = 2
    _fields(
        spec,
        ("schema_version", "name", "actions", "canvas"),
        ("scientific", "flows") if version == 2 else ("scientific",),
    )
    _text(spec["name"], "name")
    actions = spec["actions"]
    if not isinstance(actions, dict):
        raise DefinitionError("actions must be a mapping")
    for name, handler in actions.items():
        _text(name, "action name")
        _text(handler, "handler")
        if not handler.startswith("actions:") or not handler[8:].isidentifier():
            raise DefinitionError("Handlers must use actions:function_name")
    if version == 1:
        _fields(spec["canvas"], ("components",))
        pages = {"main": {"components": spec["canvas"]["components"]}}
    else:
        _fields(spec["canvas"], ("initial_page", "pages"))
        pages = spec["canvas"]["pages"]
        if not isinstance(pages, dict) or not 1 <= len(pages) <= 100:
            raise DefinitionError("Supply between 1 and 100 pages")
        if (
            not isinstance(spec["canvas"]["initial_page"], str)
            or spec["canvas"]["initial_page"] not in pages
        ):
            raise DefinitionError("Unknown initial page")
        for name, page in pages.items():
            _text(name, "page ID")
            _fields(page, ("components",), ("name",))
    seen = set()
    for page in pages.values():
        validate_components(page["components"], actions, spec.get("flows", {}), seen, version)
    components = all_components(spec)
    if version == 2:
        from .flows import validate_flows

        validate_flows(spec)
    if "scientific" in spec:
        d = spec["scientific"]
        _fields(d, ("action", "entity_input", "read_fields", "write_fields"))
        if not isinstance(d["action"], str) or d["action"] not in (
            set(actions) | set(spec.get("flows", {}))
        ):
            raise DefinitionError("Scientific action must be declared")
        if not any(
            c["id"] == d["entity_input"] and c["type"] in {"text_input", "entity_search"}
            for c in components
        ):
            raise DefinitionError("Scientific entity_input must name an entity/text input")
        if (
            not isinstance(d["read_fields"], list)
            or not d["read_fields"]
            or any(not isinstance(k, str) or not k.strip() for k in d["read_fields"])
            or len(set(d["read_fields"])) != len(d["read_fields"])
        ):
            raise DefinitionError("Scientific read_fields must be unique field names")
        if not isinstance(d["write_fields"], dict) or not d["write_fields"]:
            raise DefinitionError("Scientific write_fields must map field names to state keys")
        for field, key in d["write_fields"].items():
            _text(field, "scientific field")
            _text(key, "scientific result state key")
    if actions:
        from .source_contract import handler_contract

        tree = ast.parse((path.parent / "actions.py").read_text(), filename="actions.py")
        handler_contract(tree, actions)
    return spec
