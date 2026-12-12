"""Explicit self-hosted release builds and isolated invocations; not exposed by MCP."""

import argparse
import json
import sys
from pathlib import Path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", type=Path, default=Path(".rebeca/launcher"))
    parser.add_argument("--app", default="rebeca-development")
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("build")
    build.add_argument("revision")
    run = commands.add_parser("run")
    run.add_argument("release_id")
    run.add_argument("--action", required=True)
    run.add_argument("--binding", required=True)
    run.add_argument("--event-id", required=True)
    run.add_argument("--inputs", default="{}")
    run.add_argument("--scientific-policy", type=Path)
    run.add_argument("--installation")
    run.add_argument("--user")
    inspect = commands.add_parser("inspect")
    inspect.add_argument("execution_id")
    cancel = commands.add_parser("cancel")
    cancel.add_argument("execution_id")
    cancel.add_argument("--note", required=True)
    reconcile = commands.add_parser("reconcile")
    reconcile.add_argument("execution_id")
    reconcile.add_argument("--acknowledge-effects", action="store_true", required=True)
    reconcile.add_argument("--note", required=True)
    args = parser.parse_args(argv)
    service, scientific = None, None
    try:
        from .execution import ExecutionService
        from .modal_adapter import ModalAdapter
        from .releases import ReleaseStore

        adapter = ModalAdapter(args.app)
        if args.command == "build":
            manifest = adapter.build(args.state_dir, args.revision)
            release_id = ReleaseStore(args.state_dir).save(manifest)
            print(json.dumps({"release_id": release_id, **manifest}, indent=2))
            return 0
        if args.command == "run" and args.scientific_policy:
            from .scientific import configured_science

            if not args.installation or not args.user:
                raise ValueError("Scientific runs require installation and user")
            scientific = configured_science(args.state_dir, args.scientific_policy)
        service = ExecutionService(args.state_dir, adapter, scientific=scientific)
        if args.command == "inspect":
            result = service.inspect(args.execution_id)
        elif args.command in {"cancel", "reconcile"}:
            result = service.recover(
                args.execution_id,
                cancel=args.command == "cancel",
                acknowledge_effects=args.command == "reconcile",
                note=args.note,
            )
        else:
            from .connections import Principal

            principal = (
                Principal(args.installation, args.release_id, args.user) if scientific else None
            )
            result = service.invoke(
                args.release_id,
                args.action,
                args.binding,
                args.event_id,
                json.loads(args.inputs),
                principal=principal,
            )
        print(json.dumps(result, indent=2))
        return 0 if result["status"] in {"succeeded", "cancelled", "resolved"} else 1
    except ImportError:
        print("Install the Modal adapter: uv sync --extra modal", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Execution failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    finally:
        if service:
            service.close()
        if scientific:
            scientific.broker.close()
