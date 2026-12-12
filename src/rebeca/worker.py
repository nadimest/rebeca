"""Process runner for trusted local projects. This is not a security sandbox."""

import asyncio
import contextlib
import importlib.util
import inspect
import io
import json
import sys
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rebeca import Context
from rebeca.flows import run_flow
from rebeca.sdk import Job, _check_handler_bindings


def main():
    request = json.load(sys.stdin)
    output = io.StringIO()
    response = {}
    try:
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            path = Path(request["project"]) / "actions.py"
            sys.path.insert(0, str(path.parent))
            module_spec = importlib.util.spec_from_file_location("rebeca_user_actions", path)
            module = importlib.util.module_from_spec(module_spec)
            module_spec.loader.exec_module(module)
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
                result = asyncio.run(
                    run_flow(
                        request["flow_spec"],
                        request["flow"],
                        ctx,
                        lambda name, context: getattr(module, name)(context),
                    )
                )
                response = {**result, "state": ctx.state}
            else:
                handler = getattr(module, request["handler"])
                inspect.signature(handler).bind(ctx)
                result = handler(ctx)
                if inspect.isawaitable(result):
                    result = asyncio.run(result)
                response = (
                    {"job": asdict(result), "state": ctx.state}
                    if isinstance(result, Job)
                    else {"updates": result, "state": ctx.state}
                )
            json.dumps(response, allow_nan=False)
    except Exception as exc:
        response = {"error": f"{type(exc).__name__}: {exc}"}
    response["logs"] = output.getvalue()[-8000:]
    print(json.dumps(response, allow_nan=False))


if __name__ == "__main__":
    main()
