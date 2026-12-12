"""Authenticated single-operator hosting. This is not the multi-organization Cloud service."""

import argparse
import base64
import os
import secrets
import signal
import sys
import threading
import time
from functools import partial
from pathlib import Path
from urllib.parse import urlsplit

from fastapi.responses import JSONResponse

from .compute import OperationStore
from .onboarding import OnboardingService
from .panel import BrowserAccess, create_app
from .service import Supervisor, create_gateway, process_lock


class OperatorAccess(BrowserAccess):
    """Authenticate every browser request before the local session/CSRF boundary."""

    def __init__(self, app, *, public_origin, username, password, **kwargs):
        super().__init__(app, **kwargs)
        self.public_origin = public_origin
        self.public_host = urlsplit(public_origin).netloc.encode()
        self.authorization = b"Basic " + base64.b64encode((username + ":" + password).encode())

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = scope["headers"]

        def values(key):
            return [v for k, v in headers if k == key]

        async def deny(status, message, challenge=False):
            response = JSONResponse(
                {"error": {"message": message}},
                status_code=status,
                headers={
                    "Cache-Control": "no-store",
                    **(
                        {"WWW-Authenticate": 'Basic realm="REBeCA operator", charset="UTF-8"'}
                        if challenge
                        else {}
                    ),
                },
            )
            await response(scope, receive, send)

        if values(b"host") != [self.public_host] or values(b"x-forwarded-proto") != [b"https"]:
            return await deny(400, "Use the configured HTTPS workspace address")
        authorization = values(b"authorization")
        if len(authorization) != 1 or not secrets.compare_digest(
            authorization[0], self.authorization
        ):
            return await deny(401, "Operator sign-in required", True)
        origins = values(b"origin")
        if origins and origins != [self.public_origin.encode()]:
            return await deny(403, "Cross-origin access is disabled")
        # Only authenticated requests with the original exact public Host/Origin
        # may enter the existing loopback session. Never forward the login secret.
        scope = {
            **scope,
            "headers": [
                (k, self.host if k == b"host" else self.origin.encode() if k == b"origin" else v)
                for k, v in headers
                if k != b"authorization"
            ],
        }
        # An authenticated home-page visit renews an expired operator browser session.
        if scope["path"] == "/" and scope["method"] == "GET" and self.clock() >= self.expires:
            self.expires = self.clock() + 8 * 3600

        async def secure_send(message):
            if message["type"] == "http.response.start":
                message["headers"] = [
                    (k, v + b"; Secure" if k == b"set-cookie" else v) for k, v in message["headers"]
                ]
                message["headers"].append((b"strict-transport-security", b"max-age=31536000"))
            await send(message)

        await super().__call__(scope, receive, secure_send)


def create_hosted_app(root, public_origin, username, password, *, clock=time.monotonic):
    public_origin = OnboardingService(root, public_url=public_origin).public_url
    if not public_origin:
        raise ValueError("Configure the public HTTPS workspace origin")
    if (
        not username
        or ":" in username
        or not username.isascii()
        or not isinstance(password, str)
        or len(password) < 32
        or not password.isascii()
        or any(ord(c) < 33 or ord(c) > 126 for c in username + password)
    ):
        raise ValueError(
            "Configure a bounded operator username and a strong password of at least 32 characters"
        )
    browser = create_app(
        root,
        external_worker=True,
        public_url=public_origin,
        clock=clock,
        access_middleware=partial(
            OperatorAccess, public_origin=public_origin, username=username, password=password
        ),
        session_mode="hosted_single_operator",
    )
    gateway = create_gateway(root)

    async def app(scope, receive, send):
        if scope["type"] == "http" and scope["path"] == "/_health" and scope["method"] == "GET":
            return await JSONResponse({"status": "ok"}, headers={"Cache-Control": "no-store"})(
                scope, receive, send
            )
        target = (
            gateway
            if scope["type"] == "http" and scope["path"].startswith("/webhook/")
            else browser
        )
        await target(scope, receive, send)

    return app


class HostedSupervisor(Supervisor):
    def desired(self):
        commands, connections = super().desired()
        del commands["panel"]
        commands["gateway"] = [
            sys.executable,
            "-m",
            "rebeca.hosting",
            "web",
            "--state-dir",
            str(self.root),
        ]
        return commands, connections


def configure_compute(root, environment):
    """Apply explicit cumulative limits once, before supervised workers start."""
    keys = ("REBECA_MODAL_APP", "REBECA_BUILD_ALLOWANCE", "REBECA_TEST_EVENT_ALLOWANCE")
    values = [environment.get(key) for key in keys]
    if all(value is None for value in values):
        return
    if any(not value for value in values):
        raise ValueError("Configure Modal app, build allowance and test event allowance together")
    if not all(environment.get(key) for key in ("MODAL_TOKEN_ID", "MODAL_TOKEN_SECRET")):
        raise ValueError("Hosted compute requires Modal token credentials in the environment")
    try:
        builds, events = (int(value) for value in values[1:])
    except ValueError:
        raise ValueError("Compute allowances must be integers") from None
    with OperationStore(root) as store:
        return store.configure(values[0], builds, events)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", nargs="?", choices=("run", "web"), default="run")
    parser.add_argument("--state-dir", type=Path, default=Path("/data/workspace"))
    args = parser.parse_args(argv)
    origin = os.environ.get("REBECA_PUBLIC_ORIGIN", "")
    username = os.environ.get("REBECA_OPERATOR_USER", "operator")
    password = os.environ.get("REBECA_OPERATOR_PASSWORD", "")
    os.umask(0o077)
    app = create_hosted_app(args.state_dir, origin, username, password)
    if args.command == "web":
        import uvicorn

        uvicorn.run(app, host="0.0.0.0", port=8080, access_log=False, proxy_headers=False)
        return 0
    stop = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    supervisor = HostedSupervisor(args.state_dir, origin)
    with process_lock(args.state_dir, "service"):
        configure_compute(args.state_dir, os.environ)
        try:
            while not stop.is_set():
                supervisor.tick()
                stop.wait(1)
        finally:
            supervisor.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
