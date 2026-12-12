"""Validated platform manifest for the initial shared notebook launcher only."""

import re
import yaml

from .model import DefinitionError, UniqueLoader


def validate(value):
    if (
        not isinstance(value, dict)
        or set(value) != {"manifestVersion", "info", "features", "subscriptions"}
        or type(value["manifestVersion"]) is not int
        or value["manifestVersion"] != 1
    ):
        raise DefinitionError("Unsupported launcher manifest shape")
    info = value["info"]
    if (
        not isinstance(info, dict)
        or set(info) != {"name", "version", "description"}
        or any(not isinstance(v, str) or not v.strip() for v in info.values())
        or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", info["version"])
    ):
        raise DefinitionError("Launcher info requires name, description and numeric semver version")
    features = value["features"]
    if (
        not isinstance(features, list)
        or len(features) != 1
        or features[0]
        != {
            "id": "rebeca_workflows",
            "name": "REBeCA workflows",
            "type": "CANVAS",
            "locations": ["ENTRY"],
        }
    ):
        raise DefinitionError("Only the verified generic notebook launcher feature is supported")
    if value["subscriptions"] != {
        "deliveryMethod": "WEBHOOK",
        "messages": [{"type": "v2.canvas.created"}, {"type": "v2.canvas.userInteracted"}],
    }:
        raise DefinitionError("Launcher requires Canvas created and userInteracted webhooks")
    return value


def load_manifest(path):
    return validate(yaml.load(path.read_text(), Loader=UniqueLoader))
