"""Authenticated loopback HTTP adapter for one local authoring workspace."""

import secrets
import uuid
from typing import Annotated

from fastapi import FastAPI, Path, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse

from .authoring_api import (
    AuthoringFailure,
    AuthoringWorkspace,
    CreateDraft,
    EditDraft,
    CreateProject,
    EditProject,
    SyncGit,
    EditDesign,
    Version,
    reference,
)

Identity = Annotated[str, Path(pattern=r"^[a-zA-Z0-9_-]{1,80}$")]
MAX_BODY = 8 * 1024 * 1024


class LocalAccess:
    def __init__(self, app, token):
        self.app, self.token = app, token.encode("ascii")

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        request_id = uuid.uuid4().hex
        headers = scope["headers"]

        async def respond(message):
            if message["type"] == "http.response.start":
                message["headers"] += [
                    (b"x-request-id", request_id.encode()),
                    (b"cache-control", b"no-store"),
                    (b"x-content-type-options", b"nosniff"),
                    (
                        b"content-security-policy",
                        b"default-src 'none'; frame-ancestors 'none'; form-action 'none'",
                    ),
                ]
            await send(message)

        async def deny(code, message, status):
            response = JSONResponse(
                {"error": {"code": code, "message": message}}, status_code=status
            )
            await response(scope, receive, respond)

        hosts = [v for k, v in headers if k == b"host"]
        if len(hosts) != 1 or hosts[0].split(b":")[0] not in {b"127.0.0.1", b"localhost"}:
            return await deny("invalid_host", "Use the loopback address", 400)
        if any(k == b"origin" for k, _ in headers):
            return await deny("origin_not_allowed", "Browser-origin requests are not enabled", 403)
        auth = [v for k, v in headers if k == b"authorization"]
        if len(auth) != 1 or not secrets.compare_digest(auth[0], b"Bearer " + self.token):
            return await deny("unauthorized", "A workspace bearer token is required", 401)
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body.extend(message.get("body", b""))
            if len(body) > MAX_BODY:
                return await deny("request_too_large", "Request exceeds 8 MiB", 413)
            if not message.get("more_body", False):
                break

        async def replay():
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(scope, replay, respond)


def create_app(state_dir, token):
    if (
        not isinstance(token, str)
        or len(token) < 24
        or not token.isascii()
        or any(ord(c) < 33 or ord(c) > 126 for c in token)
    ):
        raise ValueError("Set a random ASCII workspace token of at least 24 characters")
    workspace = AuthoringWorkspace(state_dir)
    app = FastAPI(
        title="REBeCA local authoring API",
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.add_middleware(LocalAccess, token=token)

    @app.exception_handler(AuthoringFailure)
    async def authoring_error(request: Request, exc: AuthoringFailure):
        return JSONResponse(exc.payload(), status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def invalid_input(request: Request, exc: RequestValidationError):
        # Do not echo source, tokens or parser input in transport errors.
        return JSONResponse(
            {
                "error": {
                    "code": "invalid_request",
                    "message": "Invalid request fields",
                    "details": [
                        {"location": list(e["loc"]), "type": e["type"]} for e in exc.errors()
                    ],
                }
            },
            status_code=422,
        )

    @app.get("/v1/openapi.json")
    async def openapi():
        schema = app.openapi()
        schema.setdefault("components", {}).setdefault("securitySchemes", {})["workspaceToken"] = {
            "type": "http",
            "scheme": "bearer",
        }
        schema["security"] = [{"workspaceToken": []}]
        return schema

    @app.get("/v1/capabilities")
    async def capabilities():
        return workspace.capabilities()

    @app.get("/v1/reference")
    async def authoring_reference():
        return reference()

    @app.get("/v1/workflows")
    async def workflows(include_archived: bool = False):
        return workspace.call("list", include_archived=include_archived)

    @app.post("/v1/workflows", status_code=201)
    async def create(data: CreateDraft):
        return workspace.call("create", **data.model_dump())

    @app.get("/v1/projects/{workflow_id}")
    @app.get("/v1/workflows/{workflow_id}")
    async def read(workflow_id: Identity):
        return workspace.call("read", workflow_id)

    @app.put("/v1/projects/{workflow_id}/draft")
    @app.put("/v1/workflows/{workflow_id}/draft")
    async def update(workflow_id: Identity, data: EditDraft):
        return workspace.call("update", workflow_id, **data.model_dump())

    @app.post("/v1/projects/{workflow_id}/archive")
    @app.post("/v1/workflows/{workflow_id}/archive")
    async def archive(workflow_id: Identity, data: Version):
        return workspace.call("archive", workflow_id, **data.model_dump())

    @app.get("/v1/projects/{workflow_id}/export")
    @app.get("/v1/workflows/{workflow_id}/export")
    async def export(workflow_id: Identity):
        return workspace.call("export", workflow_id)

    @app.post("/v1/projects/{workflow_id}/validate")
    @app.post("/v1/workflows/{workflow_id}/validate")
    async def validate(workflow_id: Identity):
        return workspace.call("validate", workflow_id)

    @app.get("/v1/projects/{workflow_id}/preview")
    @app.get("/v1/workflows/{workflow_id}/preview")
    async def preview(workflow_id: Identity, page: str | None = None):
        return workspace.call("preview", workflow_id, page=page)

    @app.get("/v1/projects/{workflow_id}/preview.html", response_class=HTMLResponse)
    @app.get("/v1/workflows/{workflow_id}/preview.html", response_class=HTMLResponse)
    async def preview_page(workflow_id: Identity):
        return HTMLResponse(workspace.call("preview", workflow_id)["html"])

    @app.post("/v1/projects/{workflow_id}/publish")
    @app.post("/v1/workflows/{workflow_id}/publish")
    async def publish(workflow_id: Identity, data: Version):
        return workspace.call("publish", workflow_id, **data.model_dump())

    @app.get("/v1/projects")
    async def projects(include_archived: bool = False):
        return workspace.call("project_list", include_archived=include_archived)

    @app.post("/v1/projects", status_code=201)
    async def create_project(data: CreateProject):
        return workspace.call(
            "project_create",
            identity=data.project_id,
            name=data.name,
            files=data.files,
            tags=data.tags,
        )

    @app.put("/v1/projects/{identity}")
    async def edit_project(identity: Identity, data: EditProject):
        return workspace.call("project_update", identity, **data.model_dump())

    @app.get("/v1/projects/{workflow_id}/design")
    @app.get("/v1/workflows/{workflow_id}/design")
    async def design(workflow_id: Identity):
        return workspace.call("design", workflow_id)

    @app.put("/v1/projects/{workflow_id}/design")
    @app.put("/v1/workflows/{workflow_id}/design")
    async def edit_design(workflow_id: Identity, data: EditDesign):
        return workspace.call("design_update", workflow_id, **data.model_dump())

    @app.get("/v1/projects/{workflow_id}/git")
    @app.get("/v1/workflows/{workflow_id}/git")
    async def git_preview(workflow_id: Identity):
        return workspace.call("git_preview", workflow_id)

    @app.post("/v1/projects/{workflow_id}/git/sync")
    @app.post("/v1/workflows/{workflow_id}/git/sync")
    async def git_sync(workflow_id: Identity, data: SyncGit):
        return workspace.call("git_sync", workflow_id, **data.model_dump())

    @app.get("/v1/projects/{workflow_id}/git/patch")
    @app.get("/v1/workflows/{workflow_id}/git/patch")
    async def git_patch(workflow_id: Identity):
        return workspace.call("git_patch", workflow_id)

    return app
