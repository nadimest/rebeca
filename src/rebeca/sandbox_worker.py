"""JSON action protocol. Run ONLY inside an isolated provider sandbox."""

import asyncio
import contextlib
import importlib.util
import inspect
import io
import json
import sys
from pathlib import Path

# The image contains only these runtime modules, never management credentials.
sys.path.insert(0, "/runtime")
from rebeca.sdk import Context, Job, _check_handler_bindings  # noqa: E402
from rebeca.flows import run_flow  # noqa: E402


class BoundedLogs(io.TextIOBase):
    def __init__(self):
        self.value = ""

    def write(self, value):
        self.value = (self.value + value)[-8000:]
        return len(value)

    def flush(self):
        pass


def main():
    logs = BoundedLogs()
    result = {}
    try:
        request = json.loads(sys.stdin.read(1048577))
        with contextlib.redirect_stdout(logs), contextlib.redirect_stderr(logs):
            path = Path("/workflow/actions.py")
            sys.path.insert(0, str(path.parent))
            spec = importlib.util.spec_from_file_location("rebeca_user_actions", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            ctx = Context(**request["context"])
            names = (
                request.get("handlers")
                or [
                    binding[8:]
                    for binding in request.get("flow_spec", {}).get("actions", {}).values()
                ]
                or [request["handler"]]
            )
            _check_handler_bindings(module, names, ctx)
            if "flow" in request:
                output = asyncio.run(
                    run_flow(
                        request["flow_spec"],
                        request["flow"],
                        ctx,
                        lambda name, context: getattr(module, name)(context),
                    )
                )
                result = {**output, "state": ctx.state}
            else:
                handler = getattr(module, request["handler"])
                inspect.signature(handler).bind(ctx)
                updates = handler(ctx)
                if inspect.isawaitable(updates):
                    updates = asyncio.run(updates)
                if isinstance(updates, Job):
                    raise ValueError(
                        "Background submissions require the future detached-job adapter"
                    )
                result = {"updates": updates, "state": ctx.state}
            encoded = json.dumps(result, allow_nan=False)
            if len(encoded.encode()) > 262144:
                raise ValueError("Action result exceeds 256 KiB")
    except Exception as exc:
        result = {"error": f"{type(exc).__name__}: {exc}"[:2000]}
    result["logs"] = logs.value
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main()
