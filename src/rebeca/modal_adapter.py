"""Modal SDK boundary for isolated wheel resolution, immutable images and actions."""

import json
import tempfile
import time
from pathlib import Path

import modal
from modal.stream_type import StreamType

from .model import DefinitionError
from .releases import PROFILE, RUNTIME_FILES, dependencies, revision_root, runtime_fingerprint

UV_VERSION = "0.6.16"


def bounded_read(stream, limit=1048576):
    parts, size = [], 0
    for part in stream:
        size += len(part.encode())
        if size > limit:
            raise DefinitionError("Sandbox output exceeds protocol limit")
        parts.append(part)
    return "".join(parts)


def terminate(sandbox):
    sandbox.terminate(wait=True)
    if sandbox.poll() is None:
        raise RuntimeError("Sandbox termination could not be confirmed")


class ModalAdapter:
    def __init__(self, app_name="rebeca-development"):
        self.app_name = app_name

    def app(self):
        return modal.App.lookup(self.app_name, create_if_missing=True)

    def build(self, state_dir, revision, *, control=None):
        def phase(name, **details):
            if control:
                control.phase(name, **details)

        phase("checking_source")
        root = revision_root(state_dir, revision)
        requirements = dependencies(root)
        runtime = runtime_fingerprint()
        app = self.app()
        with tempfile.TemporaryDirectory(prefix="rebeca-build-") as directory:
            directory = Path(directory)
            incoming = directory / "requirements.in"
            incoming.write_text("\n".join(requirements) + "\n")
            base = modal.Image.debian_slim(python_version="3.12").pip_install(f"uv=={UV_VERSION}")
            resolver_image = base.add_local_file(incoming, "/requirements.in", copy=True)
            phase("building_resolver_image")
            resolver_image.build(app)
            phase("allocating_resolver")
            sandbox = modal.Sandbox.create(
                app=app,
                image=resolver_image,
                timeout=180,
                cpu=(0.125, 0.5),
                memory=(512, 1024),
                tags={"rebeca": "dependency-resolution"},
                name=control.operation_id if control else None,
                secrets=[],
                include_oidc_identity_token=False,
            )
            try:
                phase("resolving_dependencies", provider_id=sandbox.object_id)
                process = sandbox.exec(
                    "uv",
                    "pip",
                    "compile",
                    "/requirements.in",
                    "--generate-hashes",
                    "--no-header",
                    "--no-annotate",
                    "--only-binary=:all:",
                    "--python-version",
                    "3.12",
                    timeout=120,
                    stderr=StreamType.DEVNULL,
                )
                lock = bounded_read(process.stdout)
                if process.wait() != 0:
                    raise DefinitionError(
                        "Dependency resolution failed; verify public wheel availability"
                    )
            finally:
                terminate(sandbox)
            phase("dependencies_locked", provider_id=None, requirements_lock=lock)
            locked = directory / "requirements.lock"
            locked.write_text(lock)
            # Install only hash-verified wheels in a remote image build. No project backend runs.
            image = base.pip_install_from_requirements(
                str(locked), extra_options="--require-hashes --only-binary=:all:"
            )
            image = image.add_local_dir(root, "/workflow", copy=True)
            for name in RUNTIME_FILES:
                image = image.add_local_file(
                    Path(__file__).parent / name, "/runtime/rebeca/" + name, copy=True
                )
            phase("building_application_image")
            image.build(app)
            phase("image_built", image_id=image.object_id)
        if runtime != runtime_fingerprint() or revision_root(state_dir, revision) != root:
            raise DefinitionError("Source/runtime changed during build")
        return {
            "protocol": 1,
            "source_origins": source_origins(state_dir, revision),
            "provider": "modal",
            "app": self.app_name,
            "source_revision": revision,
            "runtime": runtime,
            "image_id": image.object_id,
            "requirements_lock": lock,
            "python": "3.12",
            "resolver_uv": UV_VERSION,
            "profile": dict(PROFILE),
            "configuration_version": "1",
        }

    def execute(self, release, request, started):
        if release["app"] != self.app_name or release["profile"] != PROFILE:
            raise DefinitionError("Release app/profile does not match this executor")
        sandbox = None
        beginning = time.monotonic()
        try:
            sandbox = modal.Sandbox.create(
                app=self.app(),
                image=modal.Image.from_id(release["image_id"]),
                name=request["execution_id"],
                tags={"rebeca": "action"},
                timeout=PROFILE["timeout_seconds"] + 15,
                idle_timeout=15,
                cpu=(PROFILE["cpu_request"], PROFILE["cpu_limit"]),
                memory=(PROFILE["memory_request_mib"], PROFILE["memory_limit_mib"]),
                block_network=True,
                secrets=[],
                include_oidc_identity_token=False,
            )
            started(sandbox.object_id)
            process = sandbox.exec(
                "python",
                "-I",
                "/runtime/rebeca/sandbox_worker.py",
                timeout=PROFILE["timeout_seconds"],
                stderr=StreamType.DEVNULL,
            )
            process.stdin.write(
                json.dumps(
                    {
                        key: request[key]
                        for key in ("handler", "handlers", "context", "flow", "flow_spec")
                        if key in request
                    }
                ).encode()
            )
            process.stdin.write_eof()
            process.stdin.drain()
            output = bounded_read(process.stdout, limit=524288)
            if process.wait() != 0:
                raise DefinitionError("Sandbox action exited unsuccessfully or timed out")
            result = json.loads(output)
        finally:
            if sandbox is not None:
                terminate(sandbox)
        return {
            "result": result,
            "provider_id": sandbox.object_id,
            "elapsed_seconds": round(time.monotonic() - beginning, 3),
        }

    def cancel_build(self, operation_id, provider_id=None):
        try:
            sandbox = (
                modal.Sandbox.from_id(provider_id)
                if provider_id
                else modal.Sandbox.from_name(self.app_name, operation_id, include_terminated=True)
            )
            terminate(sandbox)
            return True
        except modal.exception.NotFoundError:
            return False

    def reconcile(self, release, execution_id, provider_id, *, terminate=False):
        """Lookup errors or absence are not evidence that allocation never happened."""
        if release["app"] != self.app_name:
            raise DefinitionError("Release belongs to another Modal app")
        try:
            sandbox = (
                modal.Sandbox.from_id(provider_id)
                if provider_id
                else modal.Sandbox.from_name(self.app_name, execution_id, include_terminated=True)
            )
            if terminate:
                sandbox.terminate(wait=True)
            terminal = sandbox.poll() is not None
            return {"terminal": terminal, "provider_id": sandbox.object_id}
        except modal.exception.NotFoundError:
            return {"terminal": False, "provider_id": provider_id}


def source_origins(state_dir, revision):
    """Optional Git provenance from publication records; never reads a mutable checkout."""
    import sqlite3

    path = Path(state_dir).resolve() / "registry.sqlite3"
    if not path.exists():
        return []
    with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as db:
        if not db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='source_origins'"
        ).fetchone():
            return []
        return [
            {"workflow_id": row[0], **json.loads(row[1])}
            for row in db.execute(
                "SELECT workflow_id,metadata FROM source_origins WHERE revision=? ORDER BY workflow_id",
                (revision,),
            )
        ]
