"""Self-hostable single-workspace browser adapter; never a hosted account boundary."""

import json
import secrets
import sqlite3
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi import Query

from .authoring import materialize
from .authoring_api import AuthoringFailure, AuthoringWorkspace
from .http_api import MAX_BODY, create_app as authoring_app
from .workflows import _digest
from .sessions import Sessions

ASSETS = Path(__file__).with_name("panel_assets")


class BrowserAccess:
    """Loopback browser session + exact Origin/Host and CSRF, separate from bearer API."""

    def __init__(self, app, origin, session, csrf, clock=time.monotonic):
        self.app, self.origin = app, origin
        self.host = urlsplit(origin).netloc.encode()
        self.session, self.csrf = session.encode(), csrf.encode()
        self.clock, self.expires = clock, clock() + 8 * 3600

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = scope["headers"]
        path, method = scope["path"], scope["method"]
        mutation = method not in {"GET", "HEAD", "OPTIONS"}
        bootstrap = path == "/" and method == "GET"

        def values(name):
            return [v for k, v in headers if k == name]

        async def respond(message):
            if message["type"] == "http.response.start":
                message["headers"] += [
                    (b"cache-control", b"no-store"),
                    (b"x-content-type-options", b"nosniff"),
                    (b"referrer-policy", b"no-referrer"),
                    (
                        b"content-security-policy",
                        b"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
                    ),
                ]
                if bootstrap and self.clock() < self.expires:
                    message["headers"].append(
                        (
                            b"set-cookie",
                            b"rebeca_panel="
                            + self.session
                            + b"; HttpOnly; SameSite=Strict; Path=/; Max-Age=28800",
                        )
                    )
            await send(message)

        async def deny(status, code, message):
            await JSONResponse({"error": {"code": code, "message": message}}, status_code=status)(
                scope, receive, respond
            )

        if values(b"host") != [self.host]:
            return await deny(400, "invalid_host", "Use the panel's printed loopback URL")
        origins = values(b"origin")
        if origins and origins != [self.origin.encode()]:
            return await deny(403, "invalid_origin", "Cross-origin access is disabled")
        if values(b"sec-fetch-site") in ([b"cross-site"], [b"same-site"]) and not bootstrap:
            return await deny(403, "cross_site", "Open the workspace directly")
        if self.clock() >= self.expires:
            return await deny(
                401, "session_expired", "Restart the local panel to renew its session"
            )
        if not bootstrap:
            cookies = [
                part.strip()
                for v in values(b"cookie")
                for part in v.split(b";")
                if part.strip().startswith(b"rebeca_panel=")
            ]
            if len(cookies) != 1 or not secrets.compare_digest(
                cookies[0], b"rebeca_panel=" + self.session
            ):
                return await deny(401, "session_required", "Open the workspace home page first")
        if mutation:
            if origins != [self.origin.encode()] or values(b"x-rebeca-csrf") != [self.csrf]:
                return await deny(
                    403, "csrf_required", "Refresh this workspace before making changes"
                )
            if values(b"content-type") != [b"application/json"]:
                return await deny(415, "json_required", "Send application/json")
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body.extend(message.get("body", b""))
            if len(body) > MAX_BODY:
                return await deny(413, "request_too_large", "Request exceeds 8 MiB")
            if not message.get("more_body", False):
                break

        replayed = False

        async def replay():
            nonlocal replayed
            if replayed:
                return await receive()
            replayed = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(scope, replay, respond)


class AuthoringBridge:
    """Internal authenticated dispatch after the browser boundary has checked access."""

    def __init__(self, app, token):
        self.app, self.token = app, token.encode()

    async def __call__(self, scope, receive, send):
        scope = {
            **scope,
            "headers": [
                (k, v) for k, v in scope["headers"] if k not in {b"origin", b"authorization"}
            ]
            + [(b"authorization", b"Bearer " + self.token)],
        }
        await self.app(scope, receive, send)


class PanelWorkspace:
    """Read-only operational metadata over one operator-selected workspace."""

    def __init__(self, state_dir):
        self.state_dir = Path(state_dir).resolve()
        self.authoring = AuthoringWorkspace(self.state_dir)

    def rows(self, filename, sql, args=()):
        path = self.state_dir / filename
        if not path.exists():
            return []
        with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as db:
            db.row_factory = sqlite3.Row
            return [dict(r) for r in db.execute(sql, args)]

    def inventory(self):
        publication = {
            "revisions": self.rows(
                "registry.sqlite3",
                "SELECT workflow_id,revision FROM revisions ORDER BY rowid DESC LIMIT 100",
            ),
            "deployments": self.rows(
                "registry.sqlite3",
                "SELECT tenant_id,installation_id,app_definition_id,workflow_id,revision,configuration_version,runtime_version FROM deployments ORDER BY rowid DESC LIMIT 100",
            ),
        }
        releases = []
        for path in sorted((self.state_dir / "releases").glob("*.json"))[:100]:
            try:
                value = json.loads(path.read_text())
                releases.append(
                    {
                        "id": path.stem,
                        **{
                            key: value.get(key)
                            for key in (
                                "source_revision",
                                "provider",
                                "runtime",
                                "image_id",
                                "configuration_version",
                            )
                        },
                    }
                )
            except (ValueError, OSError):
                releases.append({"id": path.stem, "error": "Release metadata unavailable"})
        runs = self.rows(
            "executions.sqlite3",
            "SELECT id,binding_id,event_id,status,elapsed,created FROM executions ORDER BY created DESC LIMIT 100",
        )
        deliveries = self.rows(
            "dispatch.sqlite3",
            "SELECT id,phase,status,attempts,error FROM deliveries ORDER BY id DESC LIMIT 100",
        )
        tables = self.rows(
            "dispatch.sqlite3",
            "SELECT name FROM sqlite_master WHERE type='table' AND name='release_deployments'",
        )
        release_deployments = (
            self.rows(
                "dispatch.sqlite3",
                "SELECT target_id,project_id,version,enabled,release_id,updated FROM release_deployments ORDER BY updated DESC LIMIT 100",
            )
            if tables
            else []
        )
        return {
            **publication,
            "release_deployments": release_deployments,
            "releases": releases,
            "runs": runs,
            "deliveries": deliveries,
        }

    def run(self, execution_id):
        return Sessions(self.state_dir).run(execution_id)

    def history(self, workflow_id):
        draft = self.authoring.call("read", workflow_id)
        with materialize(draft["files"]) as path:
            revision = _digest(path.parent)
        inventory = self.inventory()
        revisions = [
            r["revision"]
            for r in self.rows(
                "registry.sqlite3",
                "SELECT revision FROM revisions WHERE workflow_id=? ORDER BY rowid DESC LIMIT 100",
                (workflow_id,),
            )
        ]
        published = bool(
            self.rows(
                "registry.sqlite3",
                "SELECT 1 FROM revisions WHERE workflow_id=? AND revision=?",
                (workflow_id, revision),
            )
        )
        if published and revision not in revisions:
            revisions.insert(0, revision)
        return {
            "draft_version": draft["version"],
            "revisions": revisions,
            "current_source_published": published,
            "source_revision": revision,
            "progress": self.progress(workflow_id, revision, published),
            "releases": [r for r in inventory["releases"] if r.get("source_revision") in revisions],
            "deployments": [d for d in inventory["deployments"] if d["workflow_id"] == workflow_id],
            "release_deployments": [
                d for d in inventory["release_deployments"] if d["project_id"] == workflow_id
            ],
        }

    def progress(self, project_id, revision, published):
        """Read scoped receipts only; never create stores or initialize execution."""
        from .releases import ReleaseStore
        from .fixture_contract import passed_behaviour

        releases, store = {}, None
        directory = self.state_dir / "releases"
        if directory.is_dir():
            store = ReleaseStore(self.state_dir)
            for path in directory.glob("*.json"):
                try:
                    manifest = store.read(path.stem, verify_execution=False)
                    if published and manifest.get("source_revision") == revision:
                        # A built status for this checkout requires its exact runtime/source.
                        store.read(path.stem)
                        releases[path.stem] = manifest
                except (ValueError, OSError, KeyError, TypeError, AttributeError):
                    continue
        operations, passed = [], set()
        if self.rows(
            "compute.sqlite3",
            "SELECT name FROM sqlite_master WHERE type='table' AND name='compute_operations'",
        ):
            operations = self.rows(
                "compute.sqlite3",
                "SELECT id,kind,status,release_id,created FROM compute_operations "
                "WHERE project_id=? AND revision=? ORDER BY created DESC, rowid DESC",
                (project_id, revision),
            )
            for row in self.rows(
                "compute.sqlite3",
                "SELECT release_id,result FROM compute_operations "
                "WHERE project_id=? AND revision=? AND kind='test' AND status='succeeded'",
                (project_id, revision),
            ):
                if row["release_id"] not in releases:
                    continue
                try:
                    result = json.loads(row["result"] or "{}")
                    if passed_behaviour(result):
                        passed.add(row["release_id"])
                except (ValueError, KeyError, TypeError, AttributeError):
                    continue
        deployments = {"current": 0, "earlier": 0, "unknown": 0, "disabled": 0}
        if self.rows(
            "dispatch.sqlite3",
            "SELECT name FROM sqlite_master WHERE type='table' AND name='release_deployments'",
        ):
            for row in self.rows(
                "dispatch.sqlite3",
                "SELECT enabled,release_id FROM release_deployments WHERE project_id=?",
                (project_id,),
            ):
                if not row["enabled"]:
                    deployments["disabled"] += 1
                    continue
                if store is None:
                    deployments["unknown"] += 1
                    continue
                try:
                    manifest = store.read(row["release_id"], verify_execution=False)
                    key = "current" if manifest.get("source_revision") == revision else "earlier"
                    deployments[key] += 1
                except (ValueError, OSError, KeyError, TypeError, AttributeError):
                    deployments["unknown"] += 1
        return {
            "release_ids": sorted(releases),
            "passed_release_ids": sorted(passed),
            "latest_build": next((op for op in operations if op["kind"] == "build"), None),
            "latest_test": next((op for op in operations if op["kind"] == "test"), None),
            "deployments": deployments,
        }


def create_app(
    state_dir,
    *,
    origin="http://127.0.0.1:8769",
    clock=time.monotonic,
    compute_policy=None,
    executor_factory=None,
    public_url=None,
    external_worker=False,
    access_middleware=BrowserAccess,
    session_mode="local_single_workspace",
):
    parsed = urlsplit(origin)
    if (
        parsed.scheme != "http"
        or parsed.hostname != "127.0.0.1"
        or parsed.path
        or parsed.query
        or parsed.fragment
        or parsed.username
        or parsed.password
    ):
        raise ValueError("The local panel requires a plain 127.0.0.1 HTTP origin")
    workspace = PanelWorkspace(state_dir)
    from .compute import ComputeService, OperationStore, BuildRequest, TestRequest, ReviewResolution
    from .compute_worker import ComputeWorker, modal_factory
    from .http_api import Identity
    from .deployments import DeploymentService, ActivateRequest, ChangeRequest, RollbackRequest

    compute = ComputeService(state_dir)
    deployments = DeploymentService(state_dir)
    from .onboarding import (
        OnboardingService,
        SetupRequest,
        ProbeRequest,
        ConnectRequest,
        EditConnection,
        ConnectionSettings,
    )

    onboarding = OnboardingService(state_dir, public_url=public_url)
    if compute_policy is not None:
        with OperationStore(state_dir) as store:
            store.configure(**compute_policy)
    worker = ComputeWorker(state_dir, executor_factory=executor_factory or modal_factory)

    @asynccontextmanager
    async def lifespan(app):
        # Only an operator-configured workspace starts a worker. GETs allocate no provider resources.
        if not external_worker and (Path(state_dir) / "compute.sqlite3").exists():
            with OperationStore(state_dir) as store:
                enabled = store.policy()["enabled"]
            if enabled:
                worker.start()
        yield
        worker.stop()

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    session, csrf, internal_token = (secrets.token_urlsafe(32) for _ in range(3))
    app.add_middleware(access_middleware, origin=origin, session=session, csrf=csrf, clock=clock)

    @app.exception_handler(AuthoringFailure)
    async def failure(request, exc):
        return JSONResponse(exc.payload(), status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def invalid_compute_request(request, exc):
        return JSONResponse(
            {"error": {"code": "invalid_request", "message": "Invalid request fields"}},
            status_code=422,
        )

    @app.exception_handler(sqlite3.Error)
    async def storage_failure(request, exc):
        return JSONResponse(
            {
                "error": {
                    "code": "storage_unavailable",
                    "message": "Workspace metadata is unavailable",
                }
            },
            status_code=503,
        )

    @app.get("/")
    async def index():
        return FileResponse(ASSETS / "index.html", media_type="text/html")

    @app.get("/assets/{filename}")
    async def asset(filename: str):
        if filename not in {
            "panel.css",
            "workbench.css",
            "code.css",
            "code.js",
            "panel.js",
            "import.js",
            "progress.js",
            "syntax.js",
            "designer.js",
            "canvas.js",
            "compute.js",
            "deployments.js",
            "connections.js",
            "sessions.js",
        }:
            raise AuthoringFailure("not_found", "Asset not found", 404)
        return FileResponse(ASSETS / filename)

    @app.get("/session")
    async def browser_session():
        return {
            "csrf": csrf,
            "mode": session_mode,
            "workspace_name": workspace.state_dir.name,
            "mcp_config": {}
            if session_mode == "hosted_single_operator"
            else {
                "mcpServers": {
                    "rebeca": {
                        "command": sys.executable,
                        "args": [
                            "-m",
                            "rebeca.cli",
                            "authoring",
                            "mcp",
                            "--state-dir",
                            str(workspace.state_dir),
                        ],
                    }
                }
            },
        }

    @app.get("/operations")
    async def operations():
        return workspace.inventory()

    @app.get("/operations/runs/{execution_id}")
    def run(execution_id: str):
        return workspace.run(execution_id)

    @app.get("/operations/sessions")
    def sessions(
        query: str = Query(default="", max_length=200),
        status: str = Query(default="all", pattern="^(all|idle|running|needs_attention)$"),
        offset: int = Query(default=0, ge=0),
        limit: int = Query(default=50, ge=1, le=100),
    ):
        return Sessions(state_dir).list(query=query, status=status, offset=offset, limit=limit)

    @app.get("/operations/sessions/{session_id}")
    def session_detail(
        session_id: str,
        offset: int = Query(default=0, ge=0),
        limit: int = Query(default=50, ge=1, le=100),
    ):
        return Sessions(state_dir).read(session_id, offset=offset, limit=limit)

    @app.get("/operations/executions")
    def other_executions(
        offset: int = Query(default=0, ge=0),
        limit: int = Query(default=50, ge=1, le=100),
    ):
        return Sessions(state_dir).other(offset=offset, limit=limit)

    @app.get("/history/{workflow_id}")
    async def history(workflow_id: str):
        return workspace.history(workflow_id)

    def compute_call(method, *args):
        try:
            return getattr(compute, method)(*args)
        except AuthoringFailure:
            raise
        except ValueError as exc:
            raise AuthoringFailure("invalid_compute", str(exc)[:2000], 422) from exc
        except OSError as exc:
            raise AuthoringFailure(
                "unavailable_source", "Release or source is unavailable", 404
            ) from exc

    @app.get("/compute/projects/{project_id}")
    def compute_review(project_id: Identity, revision: str):
        return compute_call("review", project_id, revision)

    @app.post("/compute/projects/{project_id}/builds", status_code=202)
    def submit_build(project_id: Identity, data: BuildRequest):
        return compute_call("submit", project_id, "build", data.model_dump())

    @app.post("/compute/projects/{project_id}/tests", status_code=202)
    def submit_test(project_id: Identity, data: TestRequest):
        return compute_call("submit", project_id, "test", data.model_dump())

    @app.get("/compute/projects/{project_id}/operations/{operation_id}")
    def compute_operation(project_id: Identity, operation_id: str):
        return compute_call("read", project_id, operation_id)

    @app.post("/compute/projects/{project_id}/operations/{operation_id}/cancel")
    def cancel_compute(project_id: Identity, operation_id: str):
        return compute_call("cancel", project_id, operation_id)

    @app.post("/compute/projects/{project_id}/operations/{operation_id}/resolve")
    def resolve_compute(project_id: Identity, operation_id: str, data: ReviewResolution):
        return compute_call("resolve", project_id, operation_id, data.model_dump())

    def deployment_call(method, *args):
        try:
            return getattr(deployments, method)(*args)
        except AuthoringFailure:
            raise
        except ValueError as exc:
            raise AuthoringFailure("invalid_deployment", str(exc)[:2000], 422) from exc
        except OSError as exc:
            raise AuthoringFailure(
                "unavailable_release", "Release or source is unavailable", 404
            ) from exc

    @app.get("/deployments/projects/{project_id}")
    def deployment_review(project_id: Identity, target: str | None = None):
        return deployment_call("review", project_id, target)

    def connection_call(method, *args):
        try:
            return getattr(onboarding, method)(*args)
        except AuthoringFailure:
            raise
        except (ValueError, OSError):
            raise AuthoringFailure(
                "invalid_connection",
                "Check connection fields, identity and credential storage",
                422,
            ) from None

    @app.get("/connections")
    def connections():
        with OperationStore(state_dir) as store:
            policy = store.policy()
        return {**connection_call("list"), "compute_policy": policy}

    @app.get("/connections/launcher-manifest")
    def connection_manifest():
        return FileResponse(
            ASSETS / "launcher-manifest.yaml",
            filename="benchling-manifest.yaml",
            media_type="application/yaml",
        )

    @app.post("/connections")
    def connect_benchling(data: ConnectRequest):
        return connection_call("create", data.model_dump())

    @app.patch("/connections/{target_id}")
    def edit_connection(target_id: Identity, data: EditConnection):
        return connection_call("update", target_id, data.model_dump())

    @app.patch("/connections/{target_id}/settings")
    def connection_settings(target_id: Identity, data: ConnectionSettings):
        return connection_call("settings", target_id, data.model_dump())

    @app.put("/connections/{target_id}")
    def save_connection(target_id: Identity, data: SetupRequest):
        return connection_call("save", target_id, data.model_dump())

    @app.post("/connections/{target_id}/verify")
    def verify_connection(target_id: Identity, data: ProbeRequest):
        return connection_call("verify", target_id, data.canvas_id)

    @app.post("/deployments/projects/{project_id}/targets/{target_id}/activate")
    def activate_deployment(project_id: Identity, target_id: Identity, data: ActivateRequest):
        return deployment_call("change", project_id, target_id, "activate", data.model_dump())

    @app.post("/deployments/projects/{project_id}/targets/{target_id}/disable")
    def disable_deployment(project_id: Identity, target_id: Identity, data: ChangeRequest):
        return deployment_call("change", project_id, target_id, "disable", data.model_dump())

    @app.post("/deployments/projects/{project_id}/targets/{target_id}/rollback")
    def rollback_deployment(project_id: Identity, target_id: Identity, data: RollbackRequest):
        return deployment_call("change", project_id, target_id, "rollback", data.model_dump())

    app.mount("/api", AuthoringBridge(authoring_app(state_dir, internal_token), internal_token))
    return app
