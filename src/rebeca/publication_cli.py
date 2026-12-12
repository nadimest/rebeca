"""Publish immutable workflow projects and deploy them without restarting the receiver."""

import argparse
import json
import sys
from pathlib import Path

import yaml

from .authoring import PublicationService


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", type=Path, default=Path(".rebeca/launcher"))
    commands = parser.add_subparsers(dest="command", required=True)
    publication = commands.add_parser("publish")
    publication.add_argument("path", type=Path)
    publication.add_argument("--id", required=True, dest="workflow_id")
    publication.add_argument("--name", required=True)
    deployment = commands.add_parser("deploy")
    deployment.add_argument("workflow_id")
    deployment.add_argument("revision")
    deployment.add_argument("--tenant-id", required=True)
    deployment.add_argument("--installation-id", required=True)
    deployment.add_argument("--app-definition-id", required=True)
    access = deployment.add_mutually_exclusive_group(required=True)
    access.add_argument("--all-users", action="store_true")
    access.add_argument("--user", action="append", dest="users")
    deployment.add_argument("--configuration-version", default="1")
    listing = commands.add_parser("list")
    listing.add_argument("--installation-id", help="Optional installation filter")
    for command in (publication, deployment, listing):
        command.add_argument("--state-dir", type=Path, default=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    registry = None
    try:
        args.state_dir.mkdir(parents=True, exist_ok=True)
        service = PublicationService(args.state_dir)
        registry = service.registry
        if args.command == "publish":
            print(json.dumps(service.publish_project(args.path, args.workflow_id, args.name)))
        elif args.command == "deploy":
            service.deploy(
                args.workflow_id,
                args.revision,
                args.tenant_id,
                args.installation_id,
                args.app_definition_id,
                "*" if args.all_users else args.users,
                args.configuration_version,
            )
            print("Deployment available to new Canvases; existing bindings retain their revision.")
        else:
            print(json.dumps(registry.inventory(args.installation_id), indent=2))
        return 0
    except (ValueError, OSError, yaml.YAMLError, SyntaxError) as exc:
        print(f"Workflow failed: {exc}", file=sys.stderr)
        return 1
    finally:
        if registry is not None:
            registry.close()
