import argparse
import json
import sys
from pathlib import Path

import yaml

from .benchling import render
from .model import DefinitionError, load


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "service":
        from .service import main as service_main

        return service_main(argv[1:])
    if argv and argv[0] == "deployment":
        from .deployment_cli import main as deployment_main

        return deployment_main(argv[1:])
    if argv and argv[0] == "project":
        from .project_cli import main as project_main

        return project_main(argv[1:])
    if argv and argv[0] == "panel":
        from .panel_cli import main as panel_main

        return panel_main(argv[1:])
    if argv and argv[0] == "connection":
        from .connection_cli import main as connection_main

        return connection_main(argv[1:])
    if argv and argv[0] == "dispatch":
        from .dispatch_cli import main as dispatch_main

        return dispatch_main(argv[1:])
    if argv and argv[0] == "execution":
        from .execution_cli import main as execution_main

        return execution_main(argv[1:])
    if argv and argv[0] == "authoring":
        from .authoring_cli import main as authoring_main

        return authoring_main(argv[1:])
    if argv and argv[0] == "workflow":
        from .publication_cli import main as publication_main

        return publication_main(argv[1:])
    if argv and argv[0] == "launcher":
        from .workflow_cli import main as launcher_main

        return launcher_main(argv[1:])
    if argv and argv[0] == "auth":
        from .auth_cli import main as auth_main

        return auth_main(argv[1:])
    if argv and argv[0] == "lifecycle":
        from .lifecycle_cli import main as lifecycle_main

        return lifecycle_main(argv[1:])
    parser = argparse.ArgumentParser(
        description="REBeCA local authoring tools",
        epilog="Benchling V3 beta tools: rebeca lifecycle --help",
    )
    parser.add_argument("command", choices=("check", "render", "dev", "simulate", "init"))
    parser.add_argument(
        "path", type=Path, help="App directory for init; otherwise path to rebeca.yaml"
    )
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument(
        "--events", type=Path, help="Normalized event object or ordered event list, in JSON"
    )
    parser.add_argument(
        "--wait-jobs",
        action="store_true",
        help="Wait for simulated jobs and include final snapshots",
    )
    parser.add_argument("--state-db", type=Path, help="Local SQLite state database")
    parser.add_argument("--ephemeral", action="store_true", help="Run dev without persistence")
    args = parser.parse_args(argv)
    try:
        if args.ephemeral and args.state_db:
            raise DefinitionError("Choose --ephemeral or --state-db, not both")
        if args.command == "init":
            from .templates import initialize

            initialize(args.path)
            print(f"Created {args.path}; run rebeca dev {args.path / 'rebeca.yaml'}")
            return 0
        if args.command == "check":
            from .workflows import _validate_project

            _validate_project(args.path)
        spec = load(args.path)
        if args.command == "dev":
            from .devtools import serve

            state_db = (
                None
                if args.ephemeral
                else (args.state_db or args.path.parent / ".rebeca/state.sqlite3")
            )
            serve(args.path, args.port, state_db=state_db)
            return 0
        if args.command == "simulate":
            from .runtime import LocalRuntime

            if args.events is None:
                raise DefinitionError("simulate requires --events FILE")
            events = json.loads(args.events.read_text())
            with LocalRuntime(args.path, state_db=args.state_db) as runtime:
                events = events if isinstance(events, list) else [events]
                results = []
                for event in events:
                    results.append(runtime.dispatch(event))
                    if args.wait_jobs:
                        runtime.wait_jobs()
                output = (
                    {
                        "events": results,
                        "snapshots": {
                            e["canvas_id"]: runtime.snapshot(e["canvas_id"]) for e in events
                        },
                    }
                    if args.wait_jobs
                    else results
                )
                print(json.dumps(output, indent=2))
            return 0
    except (ValueError, OSError, SyntaxError, yaml.YAMLError) as exc:
        print(f"Invalid app: {exc}", file=sys.stderr)
        return 1
    if args.command == "render":
        print(json.dumps(render(spec), indent=2))
    else:
        print(f"Valid structure: {spec['name']} (handlers inspected, not executed)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
