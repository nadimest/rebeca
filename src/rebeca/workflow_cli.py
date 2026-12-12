"""Local workflow proof and signed-webhook receiver for a configured test installation."""

import argparse
import json
import threading
from pathlib import Path

from .benchling import render
from .canvas_client import AppCredentials, CanvasClient
from .inbox import Inbox
from .model import DefinitionError, UniqueLoader
from .processor import Ingress, Processor
from .receiver import create_receiver
from .webhooks import CanvasEvent, Installation, JwksCache
from .workflows import WorkflowRouter

import yaml


class RouterPreview:
    def __init__(self, router):
        self.router = router

    def event(self, canvas_id, kind="created", event_id="preview", button_id=None):
        i = self.router.installation
        return CanvasEvent(
            event_id,
            kind,
            i.tenant_id,
            i.installation_id,
            "rebeca_workflows",
            canvas_id,
            None,
            button_id,
            "ent_preview",
        )

    def snapshot(self, canvas_id="local"):
        event = self.event(canvas_id)
        runtime = self.router.for_event(event)
        if hasattr(runtime, "runtime"):
            return runtime.runtime.snapshot(
                json.dumps([event.tenant_id, event.installation_id, canvas_id])
            )
        return {
            "name": runtime.spec["name"],
            "components": runtime.spec["canvas"]["components"],
            "inputs": {},
            "state": {},
            "jobs": [],
            "canvas": render(runtime.spec),
        }

    def dispatch(self, value):
        event = self.event(value["canvas_id"], "interaction", value["event_id"], value["button_id"])
        runtime = self.router.for_event(event)
        result = runtime.dispatch(event.interaction(value["inputs"]))
        return {**result, **self.snapshot(value["canvas_id"]), "logs": result.get("logs", "")}

    def close(self):
        self.router.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Shared REBeCA workflow launcher proof")
    parser.add_argument("command", choices=("demo", "serve", "publish"))
    parser.add_argument(
        "catalog", type=Path, nargs="?", help="Optional legacy catalog to import at startup"
    )
    parser.add_argument("--state-dir", type=Path, default=Path(".rebeca/launcher"))
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument(
        "--definition-id", help="Disposable definition to receive the launcher manifest"
    )
    parser.add_argument(
        "--installation",
        type=Path,
        help="Trusted installation YAML; required for signed webhook serve",
    )
    args = parser.parse_args(argv)
    router = None
    try:
        if args.command == "publish":
            from .delegated_auth import DelegatedCredentials
            from .launcher_manifest import load_manifest
            from .lifecycle import LifecycleClient

            if not args.definition_id or args.catalog is None:
                raise DefinitionError(
                    "launcher publish requires a manifest path and --definition-id"
                )
            manifest = load_manifest(args.catalog)
            credentials = DelegatedCredentials.from_env()
            result = LifecycleClient(credentials.origin, credentials).publish_launcher_manifest(
                args.definition_id, manifest
            )
            if result.get("features") != manifest["features"]:
                raise DefinitionError(
                    "Published feature read-back differs; inspect before retrying"
                )
            print(
                "Launcher feature manifest published; installation and runtime credentials are separate."
            )
            return 0
        if args.command == "demo":
            installation = Installation(
                "ten_preview",
                "app_preview",
                "appdef_preview",
                "https://preview.invalid",
                frozenset({"rebeca_workflows"}),
            )
        else:
            if args.installation is None:
                raise DefinitionError("serve requires --installation FILE")
            document = yaml.load(args.installation.read_text(), Loader=UniqueLoader)
            if not isinstance(document, dict) or set(document) != {
                "tenant_id",
                "installation_id",
                "app_definition_id",
                "base_url",
                "feature_ids",
            }:
                raise DefinitionError("Invalid trusted installation record")
            if (
                any(
                    not isinstance(document[k], str) or not document[k]
                    for k in ("tenant_id", "installation_id", "app_definition_id", "base_url")
                )
                or not isinstance(document["feature_ids"], list)
                or not document["feature_ids"]
                or any(not isinstance(f, str) or not f for f in document["feature_ids"])
            ):
                raise DefinitionError("Invalid trusted installation fields")
            document["feature_ids"] = frozenset(document["feature_ids"])
            installation = Installation(**document)
        router = WorkflowRouter(args.catalog, installation, args.state_dir)
        if args.command == "demo":
            from .devtools import serve

            serve(None, args.port, state_db=args.state_dir, runtime=RouterPreview(router))
            return 0
        import os
        from .canvas_client import validate_origin

        origin = validate_origin(os.environ.get("BENCHLING_URL", ""))
        if origin != installation.base_url.rstrip("/"):
            raise DefinitionError("BENCHLING_URL must match the trusted installation origin")
        client_id, secret = (
            os.environ.get("BENCHLING_RUNTIME_CLIENT_ID"),
            os.environ.get("BENCHLING_RUNTIME_CLIENT_SECRET"),
        )
        if not client_id or not secret:
            raise DefinitionError(
                "Set BENCHLING_RUNTIME_CLIENT_ID and BENCHLING_RUNTIME_CLIENT_SECRET"
            )
        provider = AppCredentials(origin, client_id, secret)
        inbox = Inbox(args.state_dir / "inbox.sqlite3")
        try:
            ingress = Ingress(installation, JwksCache(installation.app_definition_id), inbox)
            processor = Processor(inbox, router, CanvasClient(origin, provider), installation)
            stop = threading.Event()

            def process():
                while not stop.is_set():
                    if not processor.process_one():
                        stop.wait(0.1)

            worker = threading.Thread(target=process, daemon=True)
            with create_receiver(ingress, args.port) as server:
                worker.start()
                print(
                    f"Signed webhook receiver: http://127.0.0.1:{server.server_port}/webhook",
                    flush=True,
                )
                try:
                    server.serve_forever()
                except KeyboardInterrupt:
                    pass
                finally:
                    stop.set()
                    worker.join()
        finally:
            inbox.close()
        return 0
    except (ValueError, OSError, yaml.YAMLError) as exc:
        print(f"Launcher failed: {exc}")
        return 1
    finally:
        if router is not None and not router.owner.closed:
            router.close()
