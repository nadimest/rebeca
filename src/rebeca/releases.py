"""Provider-neutral release identities and local immutable release storage."""

import hashlib
import json
import os
import tempfile
import re
import tomllib
from pathlib import Path

from .model import DefinitionError
from .workflows import _digest, _validate_project

RUNTIME_FILES = ("__init__.py", "sdk.py", "sandbox_worker.py", "flows.py")
PROFILE = {
    "name": "small-v1",
    "cpu_request": 0.125,
    "cpu_limit": 0.5,
    "memory_request_mib": 512,
    "memory_limit_mib": 1024,
    "timeout_seconds": 60,
}


def identity(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def runtime_fingerprint():
    return identity({name: (Path(__file__).parent / name).read_text() for name in RUNTIME_FILES})


def revision_root(state_dir, revision):
    if not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{64}", revision):
        raise DefinitionError("Invalid source revision")
    root = Path(state_dir) / "revisions" / revision
    if not root.is_dir() or _digest(root) != revision:
        raise DefinitionError("Published source is missing or modified")
    _validate_project(root / "rebeca.yaml")
    return root


def dependencies(root):
    values = tomllib.loads((root / "pyproject.toml").read_text())["project"]["dependencies"]
    # Initial public-wheel profile. No URLs, paths, index flags, markers or build hooks.
    package = r"[A-Za-z0-9][A-Za-z0-9_.-]*(?:\[[A-Za-z0-9_,.-]+\])?"
    spec = r"(?:==|>=|<=|~=|!=|>|<)[A-Za-z0-9.*+!-]+"
    pattern = package + r"(?:\s*" + spec + r"(?:\s*,\s*" + spec + r")*)?"
    if len(values) > 50 or any(len(v) > 256 or not re.fullmatch(pattern, v) for v in values):
        raise DefinitionError(
            "Use at most 50 public wheel requirements; URLs, paths and markers "
            "are not supported by the initial build profile"
        )
    return values


class ReleaseStore:
    def __init__(self, state_dir):
        self.state_dir = Path(state_dir)
        self.directory = self.state_dir / "releases"
        self.directory.mkdir(parents=True, exist_ok=True)

    def save(self, manifest):
        release_id = identity(manifest)
        path = self.directory / (release_id + ".json")
        data = json.dumps(manifest, sort_keys=True, indent=2)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", dir=self.directory, delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            try:
                os.link(
                    temporary, path
                )  # Publish complete bytes without overwriting an existing identity.
            except FileExistsError:
                if self.read(release_id) != manifest:
                    raise DefinitionError("Release identity collision")
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
        return release_id

    def read(self, release_id, *, verify_execution=True):
        if not isinstance(release_id, str) or not re.fullmatch(r"[0-9a-f]{64}", release_id):
            raise DefinitionError("Invalid release ID")
        value = json.loads((self.directory / (release_id + ".json")).read_text())
        if identity(value) != release_id or value.get("protocol") != 1:
            raise DefinitionError("Release manifest modified or unsupported")
        if verify_execution and value.get("runtime") != runtime_fingerprint():
            raise DefinitionError(
                "Release requires a different pinned runtime; use its original checkout"
            )
        if verify_execution:
            revision_root(self.state_dir, value["source_revision"])
        return value
