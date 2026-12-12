from .model import INPUT_TYPES, flatten, page_components
from .benchling import render
from .canvas_client import CanvasAPIError, input_values
from .webhooks import CanvasEvent, WebhookError, receive


class Ingress:
    def __init__(self, installation, keys, inbox):
        self.installation, self.keys, self.inbox = installation, keys, inbox

    def accept(self, body, headers, *, now=None):
        event = receive(body, headers, self.installation, self.keys, now=now)
        return {"accepted": True, "receipt": self.inbox.enqueue(event, body)}


class Processor:
    def __init__(self, inbox, runtime, client, installation):
        self.inbox, self.runtime, self.client, self.installation = (
            inbox,
            runtime,
            client,
            installation,
        )
        if client.base_url != installation.base_url.rstrip("/"):
            raise WebhookError("API client origin must match the trusted installation")

    def process_one(self):
        item = self.inbox.claim()
        if item is None:
            return False
        try:
            event = CanvasEvent(**item["data"]["event"])
            if (event.tenant_id, event.installation_id) != (
                self.installation.tenant_id,
                self.installation.installation_id,
            ) or event.feature_id not in self.installation.feature_ids:
                raise WebhookError("Inbox event belongs to another installation")
            if event.kind == "initialized":
                raise WebhookError(
                    "Assay Canvas creation requires a separately verified create/resolve adapter"
                )
            runtime = (
                self.runtime.for_event(event)
                if hasattr(self.runtime, "for_event")
                else self.runtime
            )
            if event.kind == "created":
                item["data"]["result"] = (
                    runtime.initial_canvas()
                    if hasattr(runtime, "initial_canvas")
                    else render(runtime.spec)
                )
                self.inbox.checkpoint(item, "patch")
            elif item["stage"] != "patch":
                if "inputs" not in item["data"]:
                    ids = {
                        c["id"]
                        for c in flatten(
                            runtime.snapshot(event.interaction({})["canvas_id"])["components"]
                            if hasattr(runtime, "snapshot")
                            else page_components(runtime.spec)
                        )
                        if c["type"] in INPUT_TYPES
                    }
                    item["data"]["inputs"] = input_values(self.client.get(event.canvas_id), ids)
                    self.inbox.checkpoint(item, "prepared")
                self.inbox.checkpoint(item, "invoking")
                result = runtime.dispatch(event.interaction(item["data"]["inputs"]))
                item["data"]["result"] = result["canvas"]
                item["data"]["job_id"] = result.get("job_id")
                self.inbox.checkpoint(item, "patch")
            if item["data"].get("job_id"):
                # Show queued status independently of webhook acknowledgement.
                self.client.patch(event.canvas_id, item["data"]["result"])
                runtime.wait_jobs()
                item["data"]["result"] = runtime.snapshot(event.interaction({})["canvas_id"])[
                    "canvas"
                ]
                item["data"]["job_id"] = None
                self.inbox.checkpoint(item, "patch")
            self.client.patch(event.canvas_id, item["data"]["result"])
            self.inbox.finish(item)
        except CanvasAPIError as exc:
            if exc.retryable and item["stage"] != "invoking":
                self.inbox.retry(item, str(exc))
            else:
                self.inbox.finish(item, "failed", str(exc))
        except Exception as exc:
            self.inbox.finish(
                item, "interrupted" if item["stage"] == "invoking" else "failed", str(exc)
            )
        return True
