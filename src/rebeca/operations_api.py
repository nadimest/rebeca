"""Explicit operator API for CI compute and release changes; separate from authoring."""

import sqlite3

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .authoring_api import AuthoringFailure
from .compute import ComputeService, BuildRequest, TestRequest
from .deployments import DeploymentService, ActivateRequest, ChangeRequest, RollbackRequest
from .http_api import LocalAccess, Identity


def create_app(root, token):
    if (
        not isinstance(token, str)
        or len(token) < 24
        or not token.isascii()
        or any(ord(c) < 33 or ord(c) > 126 for c in token)
    ):
        raise ValueError("Configure a random operator token of at least 24 ASCII characters")
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(LocalAccess, token=token)
    compute, deployments = ComputeService(root), DeploymentService(root)

    @app.exception_handler(AuthoringFailure)
    async def failure(request, exc):
        return JSONResponse(exc.payload(), status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        return JSONResponse(
            {"error": {"code": "invalid_request", "message": "Invalid request fields"}},
            status_code=422,
        )

    def call(service, method, *args):
        try:
            return getattr(service, method)(*args)
        except AuthoringFailure:
            raise
        except (ValueError, OSError, sqlite3.Error):
            raise AuthoringFailure(
                "operation_rejected", "Check release, access, allowances and reviewed versions", 422
            ) from None

    @app.get("/v1/projects/{project_id}/compute")
    def review_compute(project_id: Identity, revision: str):
        return call(compute, "review", project_id, revision)

    @app.post("/v1/projects/{project_id}/builds", status_code=202)
    def build(project_id: Identity, data: BuildRequest):
        return call(compute, "submit", project_id, "build", data.model_dump())

    @app.post("/v1/projects/{project_id}/tests", status_code=202)
    def test(project_id: Identity, data: TestRequest):
        return call(compute, "submit", project_id, "test", data.model_dump())

    @app.get("/v1/projects/{project_id}/operations/{operation_id}")
    def read(project_id: Identity, operation_id: str):
        return call(compute, "read", project_id, operation_id)

    @app.get("/v1/projects/{project_id}/deployments")
    def review(project_id: Identity, target: str | None = None):
        return call(deployments, "review", project_id, target)

    @app.post("/v1/projects/{project_id}/targets/{target_id}/activate")
    def activate(project_id: Identity, target_id: Identity, data: ActivateRequest):
        return call(deployments, "change", project_id, target_id, "activate", data.model_dump())

    @app.post("/v1/projects/{project_id}/targets/{target_id}/disable")
    def disable(project_id: Identity, target_id: Identity, data: ChangeRequest):
        return call(deployments, "change", project_id, target_id, "disable", data.model_dump())

    @app.post("/v1/projects/{project_id}/targets/{target_id}/rollback")
    def rollback(project_id: Identity, target_id: Identity, data: RollbackRequest):
        return call(deployments, "change", project_id, target_id, "rollback", data.model_dump())

    return app
