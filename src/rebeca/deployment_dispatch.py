"""Benchling adapter for dynamic release deployments and the shared project launcher."""

import json
import time
from base64 import b64encode
from dataclasses import asdict

from .benchling import render
from .benchling_dispatch import ReleasePipeline
from .canvas_client import CanvasAPIError, input_values
from .deployments import DeploymentService, DeploymentStore, installation_record, permitted
from .model import INPUT_TYPES, flatten, page_components, validate_inputs
from .releases import identity
from .webhooks import CanvasEvent, WebhookError

SELECTOR = "rebeca-project"
OPEN = "rebeca-open-project"
CHECK_LIMIT = "rebeca-check-limit"


def quota_canvas(target):
    """A system screen whose recovery control never invokes application code."""
    artwork = (
        '<svg xmlns="http://www.w3.org/2000/svg" width="300" height="150" viewBox="0 0 300 150">'
        '<rect width="300" height="150" rx="16" fill="#f2f5fd"/>'
        '<circle cx="54" cy="75" r="38" fill="#e1e8ff"/>'
        '<rect x="33" y="53" width="42" height="46" rx="9" fill="#fff" stroke="#4059b7" stroke-width="2"/>'
        '<path d="M43 53v-5a11 11 0 0 1 22 0v5M44 83h20" fill="none" stroke="#4059b7" stroke-width="2"/>'
        '<circle cx="46" cy="70" r="2" fill="#4059b7"/><circle cx="62" cy="70" r="2" fill="#4059b7"/>'
        '<g font-family="Arial,sans-serif" fill="#172142">'
        '<text x="105" y="69" font-size="22" font-weight="700">Limit reached</text>'
        '<text x="105" y="95" font-size="14">Time for a little refill.</text></g></svg>'
    )
    image = b64encode(artwork.encode()).decode()
    return {
        "enabled": True,
        "blocks": [
            {
                "id": "rebeca-limit-art",
                "type": "MARKDOWN",
                "value": f"![Limit reached. Your place is saved.](data:image/svg+xml;base64,{image})",
            },
            {
                "id": "rebeca-limit-detail",
                "type": "MARKDOWN",
                "value": f"**Limit reached** · {target['events_reserved']} of {target['event_allowance']} workspace interactions used. Ask your workspace administrator to add capacity. Your inputs and progress are saved.",
            },
            {"id": CHECK_LIMIT, "type": "BUTTON", "text": "Check limit again", "enabled": True},
        ],
    }


class DeploymentPipeline:
    def __init__(self, queue, execution, client, target_id):
        self.queue, self.execution, self.client, self.target_id = (
            queue,
            execution,
            client,
            target_id,
        )
        with DeploymentStore(execution.state_dir) as store:
            self.target = store.target(target_id)
        self.installation = installation_record(
            self.target["installation"],
            allow_loopback=client.base_url.startswith("http://127.0.0.1"),
        )
        if self.installation.base_url != client.base_url:
            raise WebhookError("Canvas origin must match the configured target")
        i = self.installation
        self.partition = identity([i.tenant_id, i.installation_id, i.app_definition_id, i.base_url])

    def scope(self, event):
        return identity([self.partition, event.feature_id, event.canvas_id])

    def event_target(self, event):
        i = self.installation
        if (
            (event.tenant_id, event.installation_id) != (i.tenant_id, i.installation_id)
            or event.feature_id != self.target["feature_id"]
            or not event.canvas_id
        ):
            raise WebhookError("Event does not belong to this configured target/Canvas")
        if event.kind == "interaction" and (
            not isinstance(event.user_id, str) or not event.user_id
        ):
            raise WebhookError("Canvas interactions require a verified invoking user")
        with DeploymentStore(self.execution.state_dir) as store:
            target = store.target(self.target_id)
        if not target["enabled"] or not permitted(target["user_ceiling"], event.user_id):
            raise WebhookError("Target is disabled or user is not authorized")

    def binding(self, event, *, db=None):
        row = (
            (db or self.queue.db)
            .execute("SELECT * FROM release_bindings WHERE scope=?", (self.scope(event),))
            .fetchone()
        )
        if row and (row["target_id"] != self.target_id or row["project_id"] is None):
            raise WebhookError("Canvas belongs to another route or legacy pin; do not rebind it")
        return dict(row) if row else None

    def authorize(self, event, *, db=None):
        self.event_target(event)
        bound = self.binding(event, db=db)
        if bound:
            with DeploymentStore(self.execution.state_dir) as store:
                store.authorize(self.target_id, bound["project_id"], event.user_id, db=db)
        return bound

    def pipeline(self, event, data=None):
        bound = self.authorize(event)
        if not bound:
            raise WebhookError("Select a project before using its actions")
        if data is not None and (
            data["release_id"] != bound["release_id"]
            or data.get("project_id") != bound["project_id"]
        ):
            raise WebhookError("Queued project/release does not match its immutable Canvas pin")
        with DeploymentStore(self.execution.state_dir) as store:
            deployment = store.authorize(self.target_id, bound["project_id"], event.user_id)
        return ReleasePipeline(
            self.queue,
            self.execution,
            self.client,
            self.installation,
            bound["release_id"],
            deployment["users"],
        )

    def catalog(self, event):
        self.event_target(event)
        with DeploymentStore(self.execution.state_dir) as store:
            deployments = store.catalog(self.target_id, event.user_id)
            target = store.target(self.target_id)
        choices = {}
        for deployment in deployments:
            try:
                draft = DeploymentService(self.execution.state_dir)
                from .authoring_api import AuthoringWorkspace

                name = AuthoringWorkspace(self.execution.state_dir).call(
                    "read", deployment["project_id"]
                )["name"]
                draft.release(deployment["project_id"], deployment["release_id"], self.target)
                choices[name + " · " + deployment["project_id"]] = deployment["project_id"]
            except (ValueError, OSError):
                continue
        components = [
            {
                "id": "rebeca-title",
                "type": "text",
                "text": "Choose a REBeCA project."
                if choices
                else "No projects are available for this installation/user.",
            }
        ]
        if choices:
            components += [
                {"id": SELECTOR, "type": "select", "label": "Project", "options": list(choices)},
                {"id": OPEN, "type": "button", "label": "Open project", "action": "open"},
            ]
        components.append(
            {
                "id": "rebeca-quota",
                "type": "text",
                "text": f"**Workspace allowance** · {target['events_remaining']} of {target['event_allowance']} interactions remaining. Shared across projects on this connection. Opening a project uses no interactions.",
            }
        )
        return {
            "schema_version": 1,
            "name": "REBeCA projects",
            "actions": {},
            "canvas": {"components": components},
        }, choices

    def accept(self, event, inputs):
        bound = self.authorize(event)
        if event.kind not in {"created", "interaction"}:
            raise WebhookError("Only verified generic Canvas creation/interactions are supported")
        scope = self.scope(event)
        previous = self.queue.event_payload(self.partition, event.event_id)
        if previous is not None:
            if previous["event"] != asdict(event) or previous["inputs"] != inputs:
                raise WebhookError("Dispatch event reused with different inputs")
            return self.queue.enqueue(self.partition, scope, event.event_id, previous, {})
        selection = not bound and event.kind == "interaction" and event.button_id == OPEN
        if bound:
            pipeline = self.pipeline(event)
            spec = pipeline.source(bound["release_id"])
            ui = self.execution.binding(scope, spec)
            action = None
            checking_limit = event.kind == "interaction" and event.button_id == CHECK_LIMIT
            if event.kind == "interaction" and not checking_limit:
                action = next(
                    (
                        c.get("flow", c.get("action"))
                        for c in flatten(page_components(spec, ui["page"]))
                        if c["type"] == "button" and c["id"] == event.button_id
                    ),
                    None,
                )
                if action is None:
                    raise WebhookError("Unknown button on the current page")
            validate_inputs(list(flatten(page_components(spec, ui["page"]))), inputs)
            canvas = render(
                spec,
                {**ui["inputs"], **inputs},
                json.loads(bound["updates"]),
                page=ui["page"],
                state=ui["state"],
            )
            payload = {
                "event": asdict(event),
                "release_id": bound["release_id"],
                "project_id": bound["project_id"],
                "action": action,
                "inputs": inputs,
            }
            if checking_limit:
                payload["quota_notice"] = True

            def reserve(db, payload):
                with DeploymentStore(self.execution.state_dir, db=db) as store:
                    store.authorize(self.target_id, bound["project_id"], event.user_id, db=db)
                    target = store.target(self.target_id, db=db)
                if action:
                    if target["events_remaining"] <= 0:
                        return {**payload, "action": None, "quota_notice": True}
                    db.execute(
                        "INSERT INTO deployment_invocations VALUES (?,?,?,?)",
                        (
                            identity([self.partition, event.event_id]),
                            self.target_id,
                            bound["project_id"],
                            time.time(),
                        ),
                    )
                return payload

            return self.queue.enqueue(
                self.partition,
                scope,
                event.event_id,
                payload,
                {"canvas_id": event.canvas_id, "canvas": canvas, "event": asdict(event)},
                prepare=reserve,
            )
        if event.kind == "interaction" and not selection:
            raise WebhookError("Select and open a project first")
        spec, choices = self.catalog(event)
        project_id = choices.get(inputs.get(SELECTOR)) if selection else None
        if selection and project_id is None:
            raise WebhookError("Choose an authorized project")
        validate_inputs(spec["canvas"]["components"], inputs)
        if bound and project_id != bound["project_id"]:
            raise WebhookError(
                "Canvas is already pinned to a project; create a new Canvas to choose another"
            )

        def select(db, payload):
            if project_id is not None:
                with DeploymentStore(self.execution.state_dir, db=db) as store:
                    deployment = store.authorize(self.target_id, project_id, event.user_id, db=db)
                    target = store.target(self.target_id, db=db)
                DeploymentService(self.execution.state_dir).release(
                    project_id, deployment["release_id"], target
                )
                db.execute(
                    "INSERT OR IGNORE INTO release_bindings(scope,release_id,target_id,project_id,canvas_id,feature_id,selected_by,created) VALUES (?,?,?,?,?,?,?,?)",
                    (
                        scope,
                        deployment["release_id"],
                        self.target_id,
                        project_id,
                        event.canvas_id,
                        event.feature_id,
                        event.user_id,
                        time.time(),
                    ),
                )
                pinned = self.binding(event, db=db)
                if pinned["project_id"] != project_id:
                    raise WebhookError("Canvas already has a different project pin")
                payload.update(release_id=pinned["release_id"], project_id=project_id)
            return payload

        return self.queue.enqueue(
            self.partition,
            scope,
            event.event_id,
            {
                "event": asdict(event),
                "release_id": None,
                "project_id": None,
                "action": None,
                "inputs": inputs,
                "launcher": True,
            },
            {},
            prepare=select,
        )

    def process_inbox(self, inbox):
        item = inbox.claim()
        if item is None:
            return False
        try:
            event = CanvasEvent(**item["data"]["event"])
            bound = self.authorize(event)
            previous = self.queue.event_payload(self.partition, event.event_id)
            if previous is not None and "inputs" not in item["data"]:
                if previous["event"] != asdict(event):
                    raise WebhookError("Event identity changed on replay")
                item["data"]["inputs"] = previous["inputs"]
            if "inputs" not in item["data"]:
                if bound:
                    pipeline = self.pipeline(event)
                    spec = pipeline.source(bound["release_id"])
                    components = list(
                        flatten(
                            page_components(
                                spec, self.execution.binding(self.scope(event), spec)["page"]
                            )
                        )
                    )
                else:
                    spec, _ = self.catalog(event)
                    components = spec["canvas"]["components"]
                ids = {c["id"] for c in components if c["type"] in INPUT_TYPES}
                item["data"]["inputs"] = (
                    input_values(self.client.get(event.canvas_id), ids)
                    if event.kind == "interaction"
                    else {}
                )
                inbox.checkpoint(item, "prepared")
            self.accept(event, item["data"]["inputs"])
            with DeploymentStore(self.execution.state_dir) as store:
                store.observe(self.target_id, "verified_event")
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
        item = self.queue.claim(self.partition, feature_id=self.target["feature_id"])
        if item is None:
            return False
        event = CanvasEvent(**item["payload"]["event"])
        try:
            self.authorize(event)
            if item["scope"] != self.scope(event):
                raise WebhookError("Queued scope does not match this event")
            if not item["payload"].get("launcher") and not item["payload"].get("quota_notice"):
                return self.pipeline(event, item["payload"]).work_item(item)
            bound = self.binding(event)
            if bound:
                pipeline = self.pipeline(event)
                spec = pipeline.source(bound["release_id"])
                ui = self.execution.binding(item["scope"], spec)
                if item["payload"].get("quota_notice") and item["payload"]["inputs"]:
                    if any(
                        c["id"] == event.button_id
                        for c in flatten(page_components(spec, ui["page"]))
                        if c["type"] == "button"
                    ):
                        self.execution.remember_inputs(
                            item["scope"], bound["release_id"], spec, item["payload"]["inputs"]
                        )
                        ui = self.execution.binding(item["scope"], spec)
                canvas = render(
                    spec,
                    ui["inputs"],
                    json.loads(bound["updates"]),
                    page=ui["page"],
                    state=ui["state"],
                )
                updates = json.loads(bound["updates"])
                if item["payload"].get("quota_notice"):
                    with DeploymentStore(self.execution.state_dir) as store:
                        target = store.target(self.target_id)
                    if target["events_remaining"] == 0:
                        canvas = quota_canvas(target)
            else:
                spec, _ = self.catalog(event)
                canvas, updates = render(spec), {}
            self.queue.complete(
                item,
                {"canvas_id": event.canvas_id, "canvas": canvas, "event": asdict(event)},
                updates,
            )
        except Exception as exc:
            self.queue.defer(item, str(exc)[:1000])
        return True

    def deliver_one(self):
        item = self.queue.claim(self.partition, delivery=True, feature_id=self.target["feature_id"])
        if item is None:
            return False
        event = CanvasEvent(**item["payload"]["event"])
        try:
            bound = self.authorize(event)
            if item["scope"] != self.scope(event):
                raise WebhookError("Delivery scope does not match this event")
            if bound and not self.queue.job_payload(item["job_id"]).get("launcher"):
                result = self.pipeline(event, self.queue.job_payload(item["job_id"])).deliver_item(
                    item
                )
            else:
                self.client.patch(item["payload"]["canvas_id"], item["payload"]["canvas"])
                self.queue.delivered(item)
                result = True
            with DeploymentStore(self.execution.state_dir) as store:
                store.observe(self.target_id, "delivery_attempt")
                status = self.queue.db.execute(
                    "SELECT status FROM deliveries WHERE id=?", (item["id"],)
                ).fetchone()[0]
                if status == "delivered":
                    store.observe(self.target_id, "delivered")
            return result
        except CanvasAPIError as exc:
            self.queue.delivered(item, error=str(exc), retryable=exc.retryable)
        except (ValueError, WebhookError) as exc:
            self.queue.delivered(item, error=str(exc), retryable=False)
        return True
