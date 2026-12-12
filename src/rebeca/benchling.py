"""Pure Benchling block rendering; authenticated transport lives in canvas_client."""

from .model import page_components


def render(spec: dict, values=None, updates=None, *, page=None, state=None) -> dict:
    values, updates, state = values or {}, updates or {}, state or {}

    def block(item):
        kind = item["type"]
        if kind == "section":
            return {
                "id": item["id"],
                "type": "SECTION",
                "children": [block(c) for c in item["children"]],
            }
        if kind == "text":
            value = state.get(item.get("bind"), updates.get(item["id"], item["text"]))
            return {"id": item["id"], "type": "MARKDOWN", "value": str(value)}
        if kind == "table":
            return {
                "id": item["id"],
                "type": "TABLE",
                "name": item["name"],
                "source": {"type": "DATA_FRAME", "dataFrameId": item["data_frame_id"]},
            }
        if kind == "file_upload":
            return {
                "id": item["id"],
                "type": "FILE_UPLOAD",
                "label": item["label"],
                "enabled": True,
                "required": False,
                "fileTypes": item["file_types"],
                "maxFiles": item["max_files"],
                "value": values.get(item["id"], []),
            }
        if kind == "chip":
            return {
                "id": item["id"],
                "type": "CHIP",
                "value": state.get(item.get("bind"), item["value"]),
            }
        if kind == "button":
            return {"id": item["id"], "type": "BUTTON", "text": item["label"], "enabled": True}
        multi = kind.endswith("_multi")
        result = {
            "id": item["id"],
            "value": values.get(item["id"], [] if multi else None),
            "enabled": True,
        }
        if kind == "text_input":
            result.update(type="TEXT_INPUT", placeholder=item["label"])
        elif kind in {"dropdown", "dropdown_multi"}:
            result.update(
                type="DROPDOWN_MULTIVALUE" if multi else "DROPDOWN", dropdownId=item["dropdown_id"]
            )
        elif kind in {"select", "select_multi"}:
            result.update(
                type="SELECTOR_INPUT_MULTIVALUE" if multi else "SELECTOR_INPUT",
                options=item["options"],
            )
        else:
            result.update(
                type="SEARCH_INPUT_MULTIVALUE" if multi else "SEARCH_INPUT",
                itemType=item["entity_type"],
                schemaId=None,
            )
        return result

    return {"blocks": [block(c) for c in page_components(spec, page)], "enabled": True}
