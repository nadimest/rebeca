"""Application projects: one source, Git, release and deployment identity."""

import re

from .authoring import DraftError


def project_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", value):
        raise DraftError(
            "invalid_project", "Project IDs use 1–80 letters, digits, underscores or hyphens"
        )


class ProjectService:
    """Projects are the drafts themselves, with flat tags, never grouping containers.

    workflow_id remains the runtime/registry key; project_id names that same key
    in the authoring API. There is no membership or second project lifecycle.
    """

    def __init__(self, store):
        self.store = store

    @staticmethod
    def present(draft):
        return {**draft, "project_id": draft["workflow_id"]}

    def list(self, include_archived=False):
        return [self.present(draft) for draft in self.store.list(include_archived)]

    def read(self, identity):
        project_id(identity)
        return self.present(self.store.read(identity))

    def create(self, identity, name, files, tags=None):
        project_id(identity)
        return self.present(self.store.create(identity, name, files, tags=tags))

    def update(self, identity, expected_version, *, name=None, files=None, tags=None):
        project_id(identity)
        return self.present(
            self.store.update(identity, expected_version, name=name, files=files, tags=tags)
        )
