"""Start optional local authoring adapters without importing them in the base CLI."""

import argparse
import os
from pathlib import Path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("transport", choices=("http", "mcp"))
    parser.add_argument("--state-dir", type=Path, default=Path(".rebeca/launcher"))
    parser.add_argument("--port", type=int, default=8767)
    args = parser.parse_args(argv)
    try:
        if args.transport == "mcp":
            from .mcp_server import create_server

            create_server(args.state_dir).run(transport="stdio")
        else:
            import uvicorn

            from .http_api import create_app

            token = os.environ.get("REBECA_AUTHORING_TOKEN")
            app = create_app(args.state_dir, token)
            uvicorn.run(app, host="127.0.0.1", port=args.port, access_log=False)
    except ImportError:
        parser.exit(1, "Install optional adapters with: uv sync --extra authoring\n")
    except ValueError as exc:
        parser.exit(1, str(exc) + "\n")
    return 0
