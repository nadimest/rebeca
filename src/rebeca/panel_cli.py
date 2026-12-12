"""Start the optional single-workspace browser control panel."""

import argparse
from pathlib import Path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", type=Path, default=Path(".rebeca/workspace"))
    parser.add_argument("--port", type=int, default=8769)
    parser.add_argument("--modal-app", default="rebeca-development")
    parser.add_argument("--public-url", help="Permanent HTTPS webhook origin")
    parser.add_argument(
        "--external-worker", action="store_true", help="Compute is supervised separately"
    )
    parser.add_argument(
        "--build-allowance",
        type=int,
        help="Cumulative build request ceiling; retained across restarts",
    )
    parser.add_argument(
        "--test-event-allowance",
        type=int,
        help="Cumulative fixture event ceiling; retained across restarts",
    )
    args = parser.parse_args(argv)
    if not 1 <= args.port <= 65535:
        parser.error("Port must be between 1 and 65535")
    if (args.build_allowance is None) != (args.test_event_allowance is None):
        parser.error("Set both --build-allowance and --test-event-allowance")
    try:
        import uvicorn
        from .panel import create_app

        origin = f"http://127.0.0.1:{args.port}"
        policy = (
            None
            if args.build_allowance is None
            else {
                "app": args.modal_app,
                "builds": args.build_allowance,
                "events": args.test_event_allowance,
            }
        )
        app = create_app(
            args.state_dir,
            origin=origin,
            compute_policy=policy,
            public_url=args.public_url,
            external_worker=args.external_worker,
        )
        print(f"REBeCA workspace: {origin}", flush=True)
        print(
            "Local operator access only. Validation/preview never execute application code; admitted tests run in Modal.",
            flush=True,
        )
        uvicorn.run(app, host="127.0.0.1", port=args.port, access_log=False)
    except ImportError:
        parser.exit(1, "Install the panel dependencies: uv sync --extra authoring\n")
    except ValueError as exc:
        parser.exit(1, str(exc) + "\n")
    return 0
