"""Operator-only scientific connection probe; not exposed through HTTP/MCP."""

import argparse
import json
import os
import sys
from pathlib import Path

from .connections import ConnectionBroker, ConnectionError, Principal


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", type=Path, default=Path(".rebeca/connections"))
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("read", "write"):
        p = sub.add_parser(name)
        p.add_argument("--policy", type=Path, required=True)
        p.add_argument("--installation", required=True)
        p.add_argument("--release", required=True)
        p.add_argument("--user", required=True)
        p.add_argument("--operation", required=True)
        p.add_argument("--entity", required=True)
        if name == "read":
            p.add_argument("--field", action="append", required=True)
        else:
            p.add_argument(
                "--values", type=Path, required=True, help="JSON field-to-scalar mapping"
            )
            p.add_argument("--expected-modified-at", required=True)
    p = sub.add_parser("inspect")
    p.add_argument("connection")
    p.add_argument("operation")
    p = sub.add_parser("resolve")
    p.add_argument("connection")
    p.add_argument("operation")
    p.add_argument("--note", required=True)
    p.add_argument("--acknowledge-effects", action="store_true")
    p.add_argument("--confirm-worker-stopped", action="store_true")
    args = parser.parse_args(argv)
    broker = None
    try:
        if args.command in {"inspect", "resolve"}:
            broker = ConnectionBroker(args.state_dir, None, None)
            result = (
                broker.inspect(args.connection, args.operation)
                if args.command == "inspect"
                else broker.resolve(
                    args.connection,
                    args.operation,
                    note=args.note,
                    acknowledge_effects=args.acknowledge_effects,
                    confirm_worker_stopped=args.confirm_worker_stopped,
                )
            )
        else:
            from .benchling_scientific import CustomEntityAdapter
            from .canvas_client import AppCredentials

            def policy():
                return json.loads(args.policy.read_text())

            configuration = policy()
            if not isinstance(configuration, dict):
                raise ConnectionError("Policy must be a mapping")
            origin = configuration["origin"]
            # Scientific credentials deliberately use different environment names from
            # Canvas runtime/management credentials. No silent credential fallback.
            token = AppCredentials(
                origin,
                os.environ["BENCHLING_SCIENTIFIC_CLIENT_ID"],
                os.environ["BENCHLING_SCIENTIFIC_CLIENT_SECRET"],
            )
            broker = ConnectionBroker(args.state_dir, policy, CustomEntityAdapter(origin, token))
            values = json.loads(args.values.read_text()) if args.command == "write" else None
            if args.command == "write" and not isinstance(values, dict):
                raise ConnectionError("Write values must be a mapping")
            result = broker.perform(
                Principal(args.installation, args.release, args.user),
                args.operation,
                args.entity,
                list(values) if values is not None else args.field,
                values=values,
                expected=args.expected_modified_at if args.command == "write" else None,
            )
        print(json.dumps(result, indent=2))
        return 0 if result["status"] in {"succeeded", "resolved"} else 1
    except (ConnectionError, ValueError, OSError, KeyError):
        print(
            "Connection operation rejected; check policy, arguments and scientific credentials.",
            file=sys.stderr,
        )
        return 1
    finally:
        if broker:
            broker.close()
