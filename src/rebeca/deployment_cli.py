"""Configure trusted local deployment targets; browser clients cannot provision installations."""

import argparse
import json
from pathlib import Path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", type=Path, default=Path(".rebeca/workspace"))
    commands = parser.add_subparsers(dest="command", required=True)
    configure = commands.add_parser("target")
    configure.add_argument("target_id")
    configure.add_argument("--name", required=True)
    configure.add_argument("--installation", type=Path, required=True)
    configure.add_argument("--feature", required=True)
    configure.add_argument("--modal-app", default="rebeca-development")
    configure.add_argument("--event-allowance", type=int, required=True)
    configure.add_argument("--scientific-policy", type=Path)
    configure.add_argument("--disabled", action="store_true")
    access = configure.add_mutually_exclusive_group(required=True)
    access.add_argument("--all-users", action="store_true")
    access.add_argument("--user", action="append", dest="users")
    commands.add_parser("targets")
    inspect = commands.add_parser("inspect")
    inspect.add_argument("project_id")
    inspect.add_argument("--target")
    for name in ("activate", "disable", "rollback"):
        command = commands.add_parser(name)
        command.add_argument("project_id")
        command.add_argument("--target", required=True)
        command.add_argument(
            "--request",
            type=Path,
            required=True,
            help="JSON reviewed request including expected versions and idempotency ID",
        )
        command.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    try:
        from .deployments import DeploymentService, DeploymentStore

        if args.command in {"activate", "disable", "rollback"}:
            result = DeploymentService(args.state_dir).change(
                args.project_id, args.target, args.command, json.loads(args.request.read_text())
            )
            if args.output:
                args.output.write_text(json.dumps(result, indent=2) + "\n")
        elif args.command == "inspect":
            result = DeploymentService(args.state_dir).review(args.project_id, args.target)
        else:
            with DeploymentStore(args.state_dir) as store:
                result = (
                    store.targets()
                    if args.command == "targets"
                    else store.configure(
                        args.target_id,
                        args.name,
                        json.loads(args.installation.read_text()),
                        args.feature,
                        args.modal_app,
                        "*" if args.all_users else args.users,
                        args.event_allowance,
                        scientific_policy=args.scientific_policy,
                        enabled=not args.disabled,
                    )
                )
        print(json.dumps(result, indent=2))
        return 0
    except (ValueError, OSError) as exc:
        parser.exit(1, f"Deployment target configuration failed: {exc}\n")
