"""Separate local receiver/dispatch/delivery processes for one pinned release route."""

import argparse
import json
import os
import sys
import threading
from pathlib import Path

from .dispatch import DispatchQueue


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", type=Path, default=Path(".rebeca/launcher"))
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("receive", "work", "pump"):
        command = commands.add_parser(name)
        command.add_argument("--installation", type=Path)
        command.add_argument("--release")
        command.add_argument(
            "--target",
            help="Use the dynamic deployment catalog for this operator-configured target",
        )
        access = command.add_mutually_exclusive_group()
        access.add_argument("--all-users", action="store_true")
        access.add_argument("--user", action="append", dest="users")
        command.add_argument("--app", default="rebeca-development")
        command.add_argument("--once", action="store_true")
        command.add_argument("--scientific-policy", type=Path)
        command.add_argument("--stored-credentials", action="store_true")
        if name == "receive":
            command.add_argument("--port", type=int, default=8768)
    commands.add_parser("inspect")
    retry = commands.add_parser("retry-delivery")
    retry.add_argument("delivery_id", type=int)
    args = parser.parse_args(argv)
    queue = DispatchQueue(args.state_dir)
    execution, inbox, scientific = None, None, None
    try:
        if args.command == "inspect":
            print(json.dumps(queue.inspect(), indent=2))
            return 0
        if args.command == "retry-delivery":
            queue.retry_delivery(args.delivery_id)
            print("Saved Canvas delivery queued again; customer code will not be rerun.")
            return 0
        from .benchling_dispatch import ReleasePipeline
        from .canvas_client import AppCredentials, CanvasClient
        from .execution import ExecutionService
        from .inbox import Inbox
        from .modal_adapter import ModalAdapter
        from .processor import Ingress
        from .receiver import create_receiver
        from .webhooks import Installation, JwksCache

        if args.target:
            if (
                args.installation
                or args.release
                or args.all_users
                or args.users
                or args.scientific_policy
            ):
                raise ValueError(
                    "Target mode uses operator-configured installation/access/scientific policy"
                )
            from .deployments import DeploymentStore

            with DeploymentStore(args.state_dir) as store:
                target = store.target(args.target)
            data = target["installation"]
            args.app = target["modal_app"]
            args.scientific_policy = (
                Path(target["scientific_policy"]) if target["scientific_policy"] else None
            )
        else:
            if not args.installation or not args.release or not (args.all_users or args.users):
                raise ValueError("Configure --target or a fixed installation/release/access policy")
            data = json.loads(args.installation.read_text())
        if set(data) != {
            "tenant_id",
            "installation_id",
            "app_definition_id",
            "base_url",
            "feature_ids",
        }:
            raise ValueError("Invalid trusted installation record")
        if (
            any(
                not isinstance(data[k], str) or not data[k]
                for k in ("tenant_id", "installation_id", "app_definition_id", "base_url")
            )
            or not isinstance(data["feature_ids"], list)
            or not data["feature_ids"]
            or any(not isinstance(f, str) or not f for f in data["feature_ids"])
        ):
            raise ValueError("Invalid trusted installation identities/features")
        data["feature_ids"] = frozenset(data["feature_ids"])
        installation = Installation(**data)
        if args.stored_credentials:
            if not args.target:
                raise ValueError("Stored credentials require a configured target")
            from .service import StoredCredentials

            token = StoredCredentials(args.state_dir, args.target, installation.base_url)
        else:
            token = AppCredentials(
                installation.base_url,
                os.environ["BENCHLING_RUNTIME_CLIENT_ID"],
                os.environ["BENCHLING_RUNTIME_CLIENT_SECRET"],
            )
        client = CanvasClient(installation.base_url, token)
        if args.scientific_policy:
            from .scientific import configured_science

            scientific = configured_science(args.state_dir, args.scientific_policy)
        execution = ExecutionService(args.state_dir, ModalAdapter(args.app), scientific=scientific)
        if args.target:
            from .deployment_dispatch import DeploymentPipeline

            pipeline = DeploymentPipeline(queue, execution, client, args.target)
        else:
            release = execution.releases.read(args.release)
            if release.get("provider") != "modal" or release.get("app") != args.app:
                raise ValueError("Release must belong to the configured Modal app")
            pipeline = ReleasePipeline(
                queue,
                execution,
                client,
                installation,
                args.release,
                "*" if args.all_users else args.users,
            )

        def observe(kind):
            if args.target:
                with DeploymentStore(args.state_dir) as store:
                    store.observe(args.target, kind)

        stop = threading.Event()
        if args.command == "pump":
            import signal
            from .service import process_lock

            for sig in (signal.SIGINT, signal.SIGTERM):
                signal.signal(sig, lambda *_: stop.set())
            inbox = Inbox(args.state_dir / ("ingress-" + args.target + ".sqlite3"))
            with process_lock(args.state_dir, "dispatch-" + args.target):
                while not stop.is_set():
                    ingressed = pipeline.process_inbox(inbox)
                    delivered = pipeline.deliver_one()
                    worked = pipeline.work_one()
                    if args.once:
                        break
                    if not (ingressed or delivered or worked):
                        stop.wait(0.2)
            return 0
        if args.command == "work":
            while True:
                observe("worker_seen")
                delivered = pipeline.deliver_one()
                worked = pipeline.work_one()
                if args.once:
                    break
                if not delivered and not worked:
                    stop.wait(0.2)
            return 0
        inbox = Inbox(args.state_dir / "release-inbox.sqlite3")
        if args.once:
            pipeline.process_inbox(inbox)
            return 0
        # Receiver thread only verifies and persists. Main thread owns queue/execution SQLite.
        ingress = Ingress(installation, JwksCache(installation.app_definition_id), inbox)
        with create_receiver(ingress, args.port) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            print(
                f"Signed release receiver: http://127.0.0.1:{server.server_port}/webhook",
                flush=True,
            )
            try:
                while True:
                    observe("receiver_seen")
                    if not pipeline.process_inbox(inbox):
                        stop.wait(0.2)
            finally:
                server.shutdown()
                thread.join()
        return 0
    except KeyboardInterrupt:
        return 0
    except Exception as exc:
        print(f"Dispatch failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    finally:
        if inbox:
            inbox.close()
        if execution:
            execution.close()
        if scientific:
            scientific.broker.close()
        queue.close()
