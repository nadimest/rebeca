"""Single-host supervision and signed public ingress; no Cloud dependency."""

import argparse
import contextlib
import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path


@contextlib.contextmanager
def process_lock(root, name):
    import fcntl

    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    with (root / (name + ".lock")).open("a+b") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


class StoredCredentials:
    """Reload rotations at token acquisition, retaining normal bearer caching."""

    def __init__(self, root, target_id, origin):
        self.root, self.target_id, self.origin = root, target_id, origin
        self.values, self.provider = None, None

    def __call__(self):
        from .canvas_client import AppCredentials
        from .onboarding import runtime_credentials

        values = runtime_credentials(self.root, self.target_id)
        if values != self.values:
            self.provider = AppCredentials(self.origin, **values)
            self.values = values
        return self.provider()


def create_gateway(root):
    from fastapi import FastAPI, Request
    from fastapi.responses import JSONResponse
    from .deployments import installation_record
    from .inbox import Inbox
    from .onboarding import OnboardingService, prepare_store
    from .processor import Ingress
    from .webhooks import (
        JwksCache,
        WebhookError,
        receive_installation,
        discover_installation,
        delivery_kind,
    )
    from .authoring_api import AuthoringFailure

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    keys = {}
    onboarding = OnboardingService(root)

    def target(target_id):
        with prepare_store(root) as store:
            value = store.target(target_id)
        if not value["enabled"]:
            raise ValueError("Target disabled")
        return value

    @app.get("/webhook/{target_id}/health")
    def health(target_id: str):
        try:
            current = onboarding.read(target_id)
            if current["ready"]:
                target(target_id)
            with prepare_store(root) as store:
                row = store.db.execute(
                    "SELECT endpoint_id FROM benchling_connections WHERE target_id=?", (target_id,)
                ).fetchone()
            if row:
                return JSONResponse({"endpoint_id": row[0]}, headers={"Cache-Control": "no-store"})
        except (ValueError, AuthoringFailure):
            pass
        return JSONResponse({"error": "Unknown endpoint"}, status_code=404)

    @app.post("/webhook/{target_id}")
    @app.post("/webhook/{target_id}/canvas")
    @app.post("/webhook/{target_id}/lifecycle")
    async def webhook(target_id: str, request: Request):
        def diagnostic(status, code):
            try:
                onboarding.record_ingress(target_id, status, code)
            except Exception:
                pass  # A diagnostic failure must never change ingress acknowledgement.

        try:
            current = onboarding.read(target_id)
            selected = current["target"]["installation"]
            if current["ready"]:
                target(target_id)
            body = bytearray()
            async for part in request.stream():
                body.extend(part)
                if len(body) > 1024 * 1024:
                    raise WebhookError("Payload too large")
            headers = {}
            for key, value in request.scope["headers"]:
                name = key.decode().lower()
                if name in headers:
                    raise WebhookError("Duplicate header", code="invalid_headers")
                headers[name] = value.decode()
            definition_id = selected["app_definition_id"]
            cache = keys.setdefault(definition_id, JwksCache(definition_id))

            def accept():
                kind = delivery_kind(bytes(body), headers, cache)
                for suffix, required_kind in (("/lifecycle", "lifecycle"), ("/canvas", "canvas")):
                    if request.url.path.endswith(suffix) and kind != required_kind:
                        raise WebhookError(
                            "Message does not match route suffix", code="route_mismatch"
                        )
                if not current["ready"]:
                    installation = discover_installation(
                        bytes(body),
                        headers,
                        selected,
                        cache,
                        lifecycle=kind == "lifecycle",
                    )
                    onboarding.finish_identity(
                        target_id, installation, current["target"]["version"]
                    )
                record = installation_record(target(target_id)["installation"])
                if kind == "lifecycle":
                    receive_installation(bytes(body), headers, record, cache)
                    with prepare_store(root) as store:
                        store.observe(target_id, "installation_notice")
                    diagnostic(200, "accepted_lifecycle")
                    return {"accepted": True}
                inbox = Inbox(Path(root) / ("ingress-" + target_id + ".sqlite3"))
                try:
                    result = Ingress(record, cache, inbox).accept(bytes(body), headers)
                    with prepare_store(root) as store:
                        store.observe(target_id, "signed_ingress")
                    diagnostic(200, "accepted_canvas")
                    return result
                finally:
                    inbox.close()

            # JWKS/SQLite use bounded I/O outside the ASGI event loop.
            from starlette.concurrency import run_in_threadpool

            return await run_in_threadpool(accept)
        except (ValueError, WebhookError, AuthoringFailure) as exc:
            code = (
                exc.code
                if isinstance(exc, WebhookError)
                else "connection_unavailable"
                if isinstance(exc, AuthoringFailure)
                else "invalid_webhook"
            )
            status = 503 if code == "keys_unavailable" else 403
            diagnostic(status, code)
            return JSONResponse({"error": "Webhook rejected", "code": code}, status_code=status)
        except Exception:
            diagnostic(503, "ingress_unavailable")
            return JSONResponse({"error": "Ingress unavailable; retry later"}, status_code=503)

    return app


class Supervisor:
    """Reap children, restart failed processes with backoff, and stop the entire group."""

    def __init__(
        self,
        root,
        public_url,
        *,
        popen=subprocess.Popen,
        clock=time.monotonic,
        panel_port=8769,
        ingress_port=8768,
    ):
        self.root, self.public_url = Path(root).resolve(), public_url
        self.popen, self.clock = popen, clock
        self.panel_port, self.ingress_port = panel_port, ingress_port
        self.children, self.retry = {}, {}

    def desired(self):
        from .onboarding import OnboardingService

        base = [sys.executable, "-m", "rebeca.cli"]
        common = ["--state-dir", str(self.root)]
        commands = {
            "gateway": base + ["service", "gateway", *common, "--port", str(self.ingress_port)],
            "compute": base + ["service", "compute", *common],
            "panel": base
            + [
                "panel",
                *common,
                "--port",
                str(self.panel_port),
                "--external-worker",
                "--public-url",
                self.public_url,
            ],
        }
        connections = OnboardingService(self.root).list()["connections"]
        for connection in connections:
            t = connection["target"]
            if t["enabled"] and connection["credentials_configured"]:
                commands["worker:" + t["id"]] = base + [
                    "dispatch",
                    *common,
                    "pump",
                    "--target",
                    t["id"],
                    "--stored-credentials",
                ]
        return commands, connections

    def tick(self):
        from .onboarding import prepare_store

        commands, connections = self.desired()
        now = self.clock()
        for name in list(self.children):
            child = self.children[name]
            if name not in commands:
                self._stop(child)
                del self.children[name]
            elif child.poll() is not None:
                del self.children[name]
                failures = self.retry.get(name, (0, 0))[1] + 1
                self.retry[name] = (now + min(30, 2 ** min(failures, 5)), failures)
        for name, command in commands.items():
            if name not in self.children and now >= self.retry.get(name, (0, 0))[0]:
                try:
                    self.children[name] = self.popen(command, start_new_session=True)
                except OSError:
                    failures = self.retry.get(name, (0, 0))[1] + 1
                    self.retry[name] = (now + min(30, 2 ** min(failures, 5)), failures)
        with prepare_store(self.root) as store:
            for connection in connections:
                target_id = connection["target"]["id"]
                for name, observation in (
                    ("gateway", "receiver_seen"),
                    ("compute", "compute_seen"),
                    ("worker:" + target_id, "worker_seen"),
                ):
                    child = self.children.get(name)
                    if child and child.poll() is None:
                        store.observe(target_id, observation)

    def _stop(self, child):
        if child.poll() is None:
            os.killpg(child.pid, signal.SIGTERM)
            try:
                child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait()

    def stop(self):
        for child in self.children.values():
            self._stop(child)
        self.children.clear()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("run", "gateway", "compute", "api", "package"))
    parser.add_argument("--state-dir", type=Path, default=Path(".rebeca/workspace"))
    parser.add_argument("--public-url")
    parser.add_argument("--port", type=int, default=8768)
    parser.add_argument("--panel-port", type=int, default=8769)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--executable", default="/opt/rebeca/.venv/bin/rebeca")
    parser.add_argument("--user", default="rebeca")
    parser.add_argument("--modal-app", default="rebeca-development")
    parser.add_argument("--build-allowance", type=int)
    parser.add_argument("--test-event-allowance", type=int)
    args = parser.parse_args(argv)
    if (
        any(not 1 <= v <= 65535 for v in (args.port, args.panel_port))
        or args.port == args.panel_port
    ):
        parser.error("Choose distinct ingress and panel ports between 1 and 65535")
    if (args.build_allowance is None) != (args.test_event_allowance is None):
        parser.error("Set both compute allowances")
    if args.build_allowance is not None and any(
        not 0 <= value <= 10000 for value in (args.build_allowance, args.test_event_allowance)
    ):
        parser.error("Compute allowances must be between 0 and 10000")
    if args.command == "package":
        if not args.public_url or not args.output:
            parser.error("package requires --public-url and --output")
        from .service_package import generate

        generate(args)
        print(f"Self-hosted deployment package: {args.output.resolve()}")
        return 0
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    if args.command in {"gateway", "api"}:
        import uvicorn

        if args.command == "api":
            from .operations_api import create_app

            app = create_app(args.state_dir, os.environ.get("REBECA_OPERATIONS_TOKEN"))
        else:
            app = create_gateway(args.state_dir)
        uvicorn.run(app, host="127.0.0.1", port=args.port, access_log=False)
    elif args.command == "compute":
        from .compute_worker import ComputeWorker

        worker = ComputeWorker(args.state_dir)
        worker.start()
        try:
            while not stop.wait(1):
                if not worker.thread.is_alive():
                    return 1
        finally:
            worker.stop()
    else:
        from .onboarding import OnboardingService

        if not args.public_url:
            parser.error("run requires --public-url https://your-permanent-hostname")
        OnboardingService(args.state_dir, public_url=args.public_url)
        if args.build_allowance is not None:
            from .compute import OperationStore

            with OperationStore(args.state_dir) as store:
                store.configure(args.modal_app, args.build_allowance, args.test_event_allowance)
        supervisor = Supervisor(
            args.state_dir, args.public_url, panel_port=args.panel_port, ingress_port=args.port
        )
        with process_lock(args.state_dir, "service"):
            try:
                while not stop.is_set():
                    supervisor.tick()
                    stop.wait(1)
            finally:
                supervisor.stop()
    return 0
