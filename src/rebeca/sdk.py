from dataclasses import dataclass, field
from typing import Any


def _check_handler_bindings(module, names, context):
    """Called only by execution workers after importing source inside their boundary."""
    import inspect

    for name in set(names):
        handler = getattr(module, name)
        if not callable(handler):
            raise TypeError(f"Declared handler actions:{name} is not callable after import")
        try:
            inspect.signature(handler).bind(context)
        except (TypeError, ValueError) as exc:
            raise TypeError(
                f"Declared handler actions:{name} must accept one positional Context"
            ) from exc


@dataclass
class Job:
    handler: str
    status_component: str
    message: str = "Analysis queued."


@dataclass
class Context:
    """Local action context; state and inputs must contain JSON values."""

    inputs: dict[str, Any]
    state: dict[str, Any] = field(default_factory=dict)
    canvas_id: str = "local"
    event_id: str = "local"
    records: dict[str, Any] = field(default_factory=dict)
    parameters: dict[str, Any] = field(default_factory=dict)

    def input(self, component_id: str):
        return self.inputs.get(component_id)

    def update(self, **text_updates: str) -> dict[str, str]:
        """Return text updates keyed by the IDs of text components."""
        return text_updates

    def submit(self, handler: str, status_component: str = "status", message="Analysis queued."):
        """Schedule a local background handler; it may return text updates only."""
        return Job(handler, status_component, message)
