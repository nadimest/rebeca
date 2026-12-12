"""Read-only Benchling onboarding adapter. No installation or permission writes."""

import re
from urllib.parse import urlencode

from .canvas_client import AppCredentials, CanvasAPIError, CanvasClient
from .lifecycle import LifecycleClient, LifecycleError


class BenchlingSetup:
    def discover(self, base_url, credentials):
        """Bounded, read-only discovery of visible installed shareable apps."""
        token = AppCredentials(base_url, **credentials)
        token()
        client = LifecycleClient(base_url, token)
        apps, seen, next_token = [], set(), None
        for _ in range(10):
            query = {"pageSize": 100}
            if next_token:
                query["nextToken"] = next_token
            page = client._request("GET", "apps?" + urlencode(query), api_version="v2")
            if not isinstance(page.get("apps"), list):
                raise LifecycleError("Invalid installed app response")
            for app in page["apps"]:
                if not isinstance(app, dict):
                    raise LifecycleError("Invalid installed app response")
                definition = app.get("appDefinition")
                if app.get("archiveRecord") is not None or not isinstance(definition, dict):
                    continue
                installation_id, definition_id = app.get("id"), definition.get("id")
                if (
                    not isinstance(installation_id, str)
                    or not re.fullmatch(r"app_[a-zA-Z0-9_-]{1,120}", installation_id)
                    or not isinstance(definition_id, str)
                    or not re.fullmatch(r"appdef_[a-zA-Z0-9_-]{1,120}", definition_id)
                    or installation_id in seen
                ):
                    raise LifecycleError("Invalid installed app identity")
                seen.add(installation_id)
                apps.append(
                    {
                        "installation_id": installation_id,
                        "app_definition_id": definition_id,
                        "name": str(app.get("name") or "Unnamed app")[:200],
                    }
                )
            next_token = page.get("nextToken")
            if not next_token:
                return apps
            if not isinstance(next_token, str) or len(next_token) > 4096:
                raise LifecycleError("Invalid app pagination")
        raise LifecycleError("Too many installed apps; narrow the app's access and retry")

    def probe(self, installation, credentials, canvas_id=None):
        token = AppCredentials(installation["base_url"], **credentials)
        token()
        client = LifecycleClient(installation["base_url"], token)
        # The documented V2 ids filter checks visibility of this installation only.
        result = client._request(
            "GET", "apps?" + urlencode({"ids": installation["installation_id"]}), api_version="v2"
        )
        apps = result.get("apps")
        if not isinstance(apps, list) or not any(
            isinstance(app, dict)
            and app.get("id") == installation["installation_id"]
            and app.get("archiveRecord") is None
            for app in apps
        ):
            raise LifecycleError("Installation is not visible or is archived", status=404)
        if canvas_id:
            CanvasClient(installation["base_url"], token).get(canvas_id)
        return {"code": "access_verified", "canvas_read": bool(canvas_id)}


def diagnose_error(exc):
    status = exc.status if isinstance(exc, (CanvasAPIError, LifecycleError)) else None
    if status == 401:
        return "invalid_credentials"
    if status == 403:
        return "insufficient_permissions"
    if status == 404:
        return "installation_or_resource_unavailable"
    if status == 429:
        return "rate_limited"
    if status in {400, 422}:
        return "invalid_credentials_or_setup"
    return "benchling_unreachable"
