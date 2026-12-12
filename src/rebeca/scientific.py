"""Provider-neutral scientific snapshots and declared state-to-field assignments."""

from .connections import ConnectionError, Principal
from .model import DefinitionError
from .releases import identity


def declaration(spec):
    return spec.get("scientific")


class ScientificExecution:
    def __init__(self, broker):
        self.broker = broker

    def authorize(self, spec, action, inputs, principal):
        d = declaration(spec)
        if not d or action != d["action"]:
            return
        if not isinstance(principal, Principal):
            raise DefinitionError("Scientific execution requires a trusted principal")
        entity = inputs.get(d["entity_input"])
        self.broker.authorize(principal, entity, d["read_fields"])
        self.broker.authorize(principal, entity, list(d["write_fields"]), write=True)

    def prepare(self, spec, action, inputs, principal, execution_id):
        d = declaration(spec)
        if not d or action != d["action"]:
            return None
        self.authorize(spec, action, inputs, principal)
        fields = list(dict.fromkeys(d["read_fields"] + list(d["write_fields"])))
        receipt = self.broker.perform(
            principal, identity([execution_id, "read"]), inputs[d["entity_input"]], fields
        )
        if receipt["status"] != "succeeded":
            raise ConnectionError("Scientific snapshot is unavailable; inspect connection receipt")
        return {"principal": principal.__dict__, "snapshot": receipt["result"]}

    def apply(self, spec, prepared, result, execution_id):
        d = declaration(spec)
        if prepared is None:
            return
        principal = Principal(**prepared["principal"])
        snapshot = prepared["snapshot"]
        try:
            values = {field: result["state"][key] for field, key in d["write_fields"].items()}
        except KeyError as exc:
            raise DefinitionError("Action omitted a declared scientific result state key") from exc
        receipt = self.broker.perform(
            principal,
            identity([execution_id, "write"]),
            snapshot["id"],
            list(values),
            values=values,
            expected=snapshot["modified_at"],
        )
        if receipt["status"] != "succeeded":
            raise ConnectionError("Scientific write is unresolved; inspect connection receipt")


def configured_science(state_dir, policy_path):
    """Operator-owned wiring; no fallback to management or Canvas credentials."""
    import json
    import os
    from .benchling_scientific import CustomEntityAdapter
    from .canvas_client import AppCredentials
    from .connections import ConnectionBroker

    def policy():
        return json.loads(policy_path.read_text())

    origin = policy()["origin"]
    token = AppCredentials(
        origin,
        os.environ["BENCHLING_SCIENTIFIC_CLIENT_ID"],
        os.environ["BENCHLING_SCIENTIFIC_CLIENT_SECRET"],
    )
    return ScientificExecution(
        ConnectionBroker(state_dir, policy, CustomEntityAdapter(origin, token))
    )
