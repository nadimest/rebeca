"""CLI for the lifecycle spike; credentials are supplied only through environment."""

import argparse
import json
import os
import sys
from pathlib import Path

import yaml

from .canvas_client import AppCredentials
from .lifecycle import LifecycleClient, write_plan
from .model import load


def main(argv=None):
    parser = argparse.ArgumentParser(description="Experimental Benchling V3 beta lifecycle tools")
    sub = parser.add_subparsers(dest="operation", required=True)
    for operation in (
        "definitions",
        "discover-definitions",
        "installations",
        "versions",
        "get",
        "create",
        "upsert-version",
        "plan",
    ):
        command = sub.add_parser(operation)
        if operation in {"versions", "get", "upsert-version"}:
            command.add_argument("definition_id")
        if operation in {"definitions", "discover-definitions", "installations", "versions"}:
            command.add_argument("--page-size", type=int, default=50)
            command.add_argument("--next-token")
        if operation in {"create", "upsert-version", "plan"}:
            command.add_argument("path", type=Path, help="Path to rebeca.yaml")
            command.add_argument("--version", required=True)
        if operation == "plan":
            command.add_argument("--definition-id", help="Plan a metadata version replacement")
        if operation == "upsert-version":
            command.add_argument(
                "--replace-metadata-only",
                action="store_true",
                required=True,
                help="Acknowledge that omitted features/configuration/subscriptions are cleared",
            )
    args = parser.parse_args(argv)
    try:
        if args.operation in {"create", "upsert-version", "plan"}:
            spec = load(args.path)
            plan = write_plan(spec, args.version, getattr(args, "definition_id", None))
            if args.operation == "plan":
                print(json.dumps(plan, indent=2))
                return 0
        origin = os.environ.get("BENCHLING_URL")
        if not origin:
            raise ValueError("Set BENCHLING_URL to the trusted tenant HTTPS origin")
        bearer = os.environ.get("BENCHLING_ACCESS_TOKEN")
        client_id = os.environ.get("BENCHLING_CLIENT_ID")
        secret = os.environ.get("BENCHLING_CLIENT_SECRET")
        auth_mode = os.environ.get("BENCHLING_AUTH_MODE", "app")
        if auth_mode not in {"app", "user"}:
            raise ValueError("BENCHLING_AUTH_MODE must be app or user")
        if auth_mode == "user":
            from .delegated_auth import DelegatedCredentials, LoginRequired

            if bearer:
                raise ValueError("Unset BENCHLING_ACCESS_TOKEN when using user sessions")
            delegated = DelegatedCredentials.from_env()
            try:
                delegated()
            except LoginRequired:
                delegated.login(announce=lambda message: print(message, file=sys.stderr))
            provider = delegated
        elif bearer and (client_id or secret):
            raise ValueError("Choose a bearer token or client credentials, not both")
        elif bearer:

            def provider():
                return bearer
        elif client_id and secret:
            provider = AppCredentials(origin, client_id, secret)
        else:
            raise ValueError(
                "Set BENCHLING_ACCESS_TOKEN or both BENCHLING_CLIENT_ID and BENCHLING_CLIENT_SECRET"
            )
        client = LifecycleClient(origin, provider)
        if args.operation in {"definitions", "discover-definitions", "installations", "versions"}:
            method = getattr(client, args.operation.replace("-", "_"))
            positional = [args.definition_id] if args.operation == "versions" else []
            result = method(*positional, page_size=args.page_size, next_token=args.next_token)
        elif args.operation == "get":
            result = client.definition(args.definition_id)
        elif args.operation == "create":
            result = client.create(spec, args.version)
        else:
            print(plan["replacement_warning"], file=sys.stderr)
            result = client.upsert_metadata_version(args.definition_id, spec, args.version)
        print(json.dumps(result, indent=2))
        return 0
    except (ValueError, OSError, SyntaxError, yaml.YAMLError) as exc:
        print(f"Lifecycle failed: {exc}", file=sys.stderr)
        return 1
