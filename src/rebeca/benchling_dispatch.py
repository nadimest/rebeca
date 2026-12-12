"""Explicit release-backed Benchling adapter; ingress, work and delivery are separate."""

import json
from dataclasses import asdict

from .benchling import render
from .canvas_client import CanvasAPIError, input_values
from .model import (
    DefinitionError,
    INPUT_TYPES,
    all_components,
    flatten,
    load,
    page_components,
    validate_inputs,
)
from .releases import identity, revision_root
from .webhooks import CanvasEvent, WebhookError


class ReleasePipeline:
    def __init__(self, queue, execution, client, installation, release_id, users):
        self.queue, self.execution, self.client = queue, execution, client
        self.installation, self.release_id, self.users = installation, release_id, users
        if client.base_url != installation.base_url.rstrip("/"):
            raise WebhookError("Canvas origin must match the trusted installation")
        if users != "*" and (not isinstance(users, list) or not users):
            raise WebhookError("Configure an explicit user allowlist or all-users policy")
        self.partition = identity(
            [
                installation.tenant_id,
                installation.installation_id,
                installation.app_definition_id,
                installation.base_url,
            ]
        )

    def authorize(self, event):
        i = self.installation
        if (
            (event.tenant_id, event.installation_id) != (i.tenant_id, i.installation_id)
            or event.feature_id not in i.feature_ids
            or not event.canvas_id
        ):
            raise WebhookError("Event does not belong to this configured installation/feature")
        if self.users != "*" and event.user_id not in self.users:
            raise WebhookError("User is not permitted to invoke this release")

    def scope(self, event):
        return identity([self.partition, event.feature_id, event.canvas_id])

    def source(self, release_id):
        release = self.execution.releases.read(release_id)
        return load(
            revision_root(self.execution.state_dir, release["source_revision"]) / "rebeca.yaml"
        )

    def accept(self, event, inputs):
        self.authorize(event)
        if event.kind not in {"created", "interaction"}:
            raise WebhookError("Only verified generic Canvas creation/interactions are supported")
        scope = self.scope(event)
        previous = self.queue.event_payload(self.partition, event.event_id)
        if previous is not None:
            if previous["event"] != asdict(event) or previous["inputs"] != inputs:
                raise WebhookError("Dispatch event reused with different inputs")
            return self.queue.enqueue(self.partition, scope, event.event_id, previous, {})
        binding = self.queue.bind(scope, self.release_id)
        spec = self.source(binding["release_id"])
        ui = self.execution.binding(scope, spec)
        action = None
        if event.kind == "interaction":
            buttons = {
                c["id"]: c.get("flow", c.get("action"))
                for c in flatten(page_components(spec, ui["page"]))
                if c["type"] == "button"
            }
            if event.button_id not in buttons:
                raise WebhookError("Unknown button")
            action = buttons[event.button_id]
        updates = json.loads(binding["updates"])
        validate_inputs(list(flatten(page_components(spec, ui["page"]))), inputs)
        canvas = render(
            spec, {**ui["inputs"], **inputs}, updates, page=ui["page"], state=ui["state"]
        )
        if action:
            canvas["enabled"] = False
            for block in canvas["blocks"]:
                if block["type"] == "BUTTON":
                    block["enabled"] = False
        return self.queue.enqueue(
            self.partition,
            scope,
            event.event_id,
            {
                "event": asdict(event),
                "release_id": binding["release_id"],
                "action": action,
                "inputs": inputs,
            },
            {"canvas_id": event.canvas_id, "canvas": canvas, "event": asdict(event)},
        )

    def process_inbox(self, inbox):
        item = inbox.claim()
        if item is None:
            return False
        try:
            event = CanvasEvent(**item["data"]["event"])
            self.authorize(event)
            if "inputs" not in item["data"]:
                binding = self.queue.bind(self.scope(event), self.release_id)
                spec = self.source(binding["release_id"])
                ids = {
                    c["id"]
                    for c in flatten(
                        page_components(
                            spec, self.execution.binding(self.scope(event), spec)["page"]
                        )
                    )
                    if c["type"] in INPUT_TYPES
                }
                item["data"]["inputs"] = (
                    input_values(self.client.get(event.canvas_id), ids)
                    if event.kind == "interaction"
                    else {}
                )
                inbox.checkpoint(item, "prepared")
            self.accept(event, item["data"]["inputs"])
            inbox.checkpoint(item, "dispatched")
            inbox.finish(item)
        except CanvasAPIError as exc:
            if exc.retryable:
                inbox.retry(item, str(exc))
            else:
                inbox.finish(item, "failed", str(exc))
        except Exception as exc:
            inbox.finish(item, "failed", str(exc))
        return True

    def work_one(self):
        item = self.queue.claim(self.partition)
        if item is None:
            return False
        return self.work_item(item)

    def work_item(self, item):
        data = item["payload"]
        event = CanvasEvent(**data["event"])
        try:
            self.authorize(event)
            if item["scope"] != self.scope(event):
                raise WebhookError("Queued scope does not match trusted event")
            if data["action"] is None:
                result = {"status": "succeeded", "result": {"updates": {}}}
            else:
                kwargs = {}
                if (
                    self.source(data["release_id"]).get("scientific", {}).get("action")
                    == data["action"]
                ):
                    from .connections import Principal

                    kwargs["principal"] = Principal(
                        event.installation_id, data["release_id"], event.user_id
                    )
                spec = self.source(data["release_id"])
                ui = self.execution.binding(item["scope"], spec)
                existing = self.execution.existing(item["scope"], event.event_id)
                if existing is None and not any(
                    c["id"] == event.button_id and c.get("flow", c.get("action")) == data["action"]
                    for c in flatten(page_components(spec, ui["page"]))
                    if c["type"] == "button"
                ):
                    # Old-page events cannot invoke actions after another event navigated.
                    result = {"status": "rejected", "result": {"updates": {}}}
                else:
                    result = self.execution.invoke(
                        data["release_id"],
                        data["action"],
                        item["scope"],
                        event.event_id,
                        data["inputs"],
                        **kwargs,
                    )
        except Exception as exc:
            self.queue.defer(item, type(exc).__name__)
            return True
        if "id" in result:
            self.queue.record_execution(item, result["id"])
        if result["status"] in {"running", "interrupted", "cancel_requested"}:
            self.queue.defer(item, "Invocation awaits completion or operator reconciliation")
            return True
        binding = self.queue.bind(item["scope"], data["release_id"])
        updates = json.loads(binding["updates"])
        if result["status"] == "succeeded":
            updates.update(result["result"]["updates"])
        else:
            spec = self.source(data["release_id"])
            if any(c["id"] == "status" and c["type"] == "text" for c in all_components(spec)):
                updates["status"] = (
                    "Execution stopped; review operation history before submitting again."
                )
        spec = self.source(data["release_id"])
        ui = self.execution.binding(item["scope"], spec)
        canvas = render(
            spec, {**ui["inputs"], **data["inputs"]}, updates, page=ui["page"], state=ui["state"]
        )
        self.queue.complete(
            item, {"canvas_id": event.canvas_id, "canvas": canvas, "event": data["event"]}, updates
        )
        return True

    def deliver_one(self):
        item = self.queue.claim(self.partition, delivery=True)
        if item is None:
            return False
        return self.deliver_item(item)

    def deliver_item(self, item):
        data = item["payload"]
        try:
            event = CanvasEvent(**data["event"])
            self.authorize(event)
            if item["scope"] != self.scope(event):
                raise WebhookError("Delivery scope does not match trusted event")
            if item["phase"] == "initial" and not data.get("prepared"):
                job = self.queue.job_payload(item["job_id"])
                binding = self.queue.bind(item["scope"], job["release_id"])
                spec = self.source(job["release_id"])
                ui = self.execution.binding(item["scope"], spec)
                canvas = render(
                    spec,
                    {**ui["inputs"], **job["inputs"]},
                    json.loads(binding["updates"]),
                    page=ui["page"],
                    state=ui["state"],
                )
                canvas["enabled"] = False
                for block in canvas["blocks"]:
                    if block["type"] == "BUTTON":
                        block["enabled"] = False
                data = {**data, "canvas": canvas, "prepared": True}
                self.queue.prepare_delivery(item, data)
            self.client.patch(data["canvas_id"], data["canvas"])
        except CanvasAPIError as exc:
            self.queue.delivered(item, error=str(exc), retryable=exc.retryable)
        except (WebhookError, DefinitionError) as exc:
            self.queue.delivered(item, error=str(exc), retryable=False)
        else:
            self.queue.delivered(item)
        return True
