"""Experimental V3 beta app metadata adapter; no installation provisioning.

Payloads are derived from validated application source, never from action execution.
Writes are deliberately not retried: a lost create response needs reconciliation.
"""

import json
import re
import yaml
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .canvas_client import validate_origin


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        # Returning None lets urllib close the response and report the HTTP status.
        return None


class LifecycleError(ValueError):
    def __init__(self, message, *, status=None):
        super().__init__(message)
        self.status = status


def _identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", value):
        raise LifecycleError("Invalid lifecycle identifier")
    return value


def version_metadata(spec, version):
    """Minimal metadata only; does not claim to provision Canvas features."""
    if not isinstance(version, str) or not version.strip() or len(version) > 128:
        raise LifecycleError("Version must be a nonempty string of at most 128 characters")
    return {"name": spec["name"], "versionNumber": version}


def write_plan(spec, version, definition_id=None):
    metadata = version_metadata(spec, version)
    return {
        "method": "POST",
        "path": (
            f"/api/v3/app-definition/{_identifier(definition_id)}:upsert-version"
            if definition_id is not None
            else "/api/v3/app-definition"
        ),
        "headers": {"EARLY-ACCESS": "true"},
        "body": metadata if definition_id is not None else {"version": metadata},
        "scope": "metadata only; no Canvas features, subscriptions, or installation",
        "replacement_warning": (
            "Upsert clears omitted optional fields, including features, configuration, "
            "description and subscriptions. Use only a disposable metadata-only version."
            if definition_id is not None
            else None
        ),
    }


class LifecycleClient:
    def __init__(self, base_url, token_provider, *, allow_loopback=False, timeout=10):
        self.base_url = validate_origin(base_url, allow_loopback)
        self.token_provider = token_provider
        self.timeout = timeout
        self.opener = build_opener(_NoRedirect())

    def _request(self, method, path, payload=None, *, api_version="v3", response_format="json"):
        token = self.token_provider()
        if (
            not isinstance(token, str)
            or not token
            or any(ord(c) < 33 or ord(c) > 126 for c in token)
        ):
            raise LifecycleError("No valid lifecycle bearer token configured")
        request = Request(
            self.base_url + f"/api/{api_version}/" + path,
            data=json.dumps(payload, allow_nan=False).encode() if payload is not None else None,
            method=method,
            headers={
                "Authorization": "Bearer " + token,
                "EARLY-ACCESS": "true",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                body = response.read(1024 * 1024 + 1)
            if len(body) > 1024 * 1024:
                raise LifecycleError("Lifecycle API response exceeds size limit")
            value = yaml.safe_load(body) if response_format == "yaml" else json.loads(body)
            if not isinstance(value, dict):
                raise LifecycleError("Lifecycle API response must be an object")
            return value
        except HTTPError as exc:
            exc.close()
            detail = "Check tenant capability and caller permissions."
            if exc.code == 404:
                detail = (
                    "The request included EARLY-ACCESS: true. Verify this operation in your "
                    "tenant's API reference and confirm its availability and caller permissions "
                    "with Benchling; 404 alone does not distinguish these causes."
                )
            if method != "GET":
                detail += " Writes are not retried; inspect remote state before repeating."
            raise LifecycleError(
                f"Lifecycle API returned HTTP {exc.code}. {detail}",
                status=exc.code,
            ) from None
        except (URLError, TimeoutError, OSError, HTTPException):
            raise LifecycleError(
                "Lifecycle transport failed."
                + (
                    " Write outcome may be unknown; inspect remote state before repeating."
                    if method != "GET"
                    else ""
                )
            ) from None
        except LifecycleError:
            raise
        except (ValueError, UnicodeError, yaml.YAMLError):
            raise LifecycleError("Lifecycle API returned an invalid response") from None

    def publish_launcher_manifest(self, definition_id, manifest):
        """Narrow notebook-launcher manifest, sent as JSON with a YAML response.

        Request encoding follows Benchling's published v2-beta API client.
        """
        from .launcher_manifest import validate

        validate(manifest)
        version = manifest["info"]["version"]
        return self._request(
            "PUT",
            f"app-definitions/{_identifier(definition_id)}/versions/{version}/manifest.yaml",
            manifest,
            api_version="v2-beta",
            response_format="yaml",
        )

    def _page(self, path, page_size=50, next_token=None):
        if type(page_size) is not int or not 1 <= page_size <= 100:
            raise LifecycleError("Page size must be between 1 and 100")
        query = {"pageSize": page_size}
        if next_token is not None:
            if not isinstance(next_token, str) or not next_token:
                raise LifecycleError("Pagination token must be a nonempty string")
            query["nextToken"] = next_token
        value = self._request("GET", path + "?" + urlencode(query))
        if not isinstance(value.get("items"), list) or any(
            not isinstance(item, dict) for item in value["items"]
        ):
            raise LifecycleError("Lifecycle list response must contain object items")
        if value.get("nextToken") is not None and not isinstance(value["nextToken"], str):
            raise LifecycleError("Invalid pagination response")
        return value

    def definitions(self, *, page_size=50, next_token=None):
        try:
            return self._page("app-definition/items", page_size, next_token)
        except LifecycleError as exc:
            if exc.status == 404:
                raise LifecycleError(
                    str(exc) + " To discover references from installed apps instead, run "
                    "rebeca lifecycle discover-definitions (excludes uninstalled definitions).",
                    status=404,
                ) from None
            raise

    def discover_definitions(self, *, page_size=50, next_token=None):
        """Discover definition references through installed V2 apps, not all definitions."""
        if type(page_size) is not int or not 1 <= page_size <= 100:
            raise LifecycleError("Page size must be between 1 and 100")
        query = {"pageSize": page_size}
        if next_token is not None:
            if not isinstance(next_token, str) or not next_token:
                raise LifecycleError("Pagination token must be a nonempty string")
            query["nextToken"] = next_token
        page = self._request("GET", "apps?" + urlencode(query), api_version="v2")
        apps = page.get("apps")
        if not isinstance(apps, list) or any(not isinstance(app, dict) for app in apps):
            raise LifecycleError("V2 apps response must contain object apps")
        if page.get("nextToken") is not None and not isinstance(page["nextToken"], str):
            raise LifecycleError("Invalid pagination response")
        items = []
        without_definition = 0
        for app in apps:
            reference = app.get("appDefinition")
            if reference is None:
                without_definition += 1
                continue
            if not isinstance(reference, dict):
                raise LifecycleError("Invalid app definition reference")
            items.append(
                {
                    "id": _identifier(reference.get("id")),
                    "versionNumber": reference.get("versionNumber"),
                    "installationId": app.get("id"),
                }
            )
        return {
            "source": "GET /api/v2/apps",
            "coverage": "Definition references from visible installed apps only; excludes uninstalled definitions",
            "items": items,
            "appsWithoutDefinition": without_definition,
            "nextToken": page.get("nextToken"),
        }

    def installations(self, *, page_size=50, next_token=None):
        return self._page("app-installation/items", page_size, next_token)

    def versions(self, definition_id, *, page_size=50, next_token=None):
        return self._page(
            f"app-definition/{_identifier(definition_id)}/versions/items", page_size, next_token
        )

    def definition(self, definition_id):
        return self._request("GET", "app-definition/" + _identifier(definition_id))

    def set_webhook_route(self, definition_id, url, routing):
        """Explicit operator-only development routing; never invoked by deployment controls."""
        if routing not in {"SUFFIXED", "STABLE"}:
            raise LifecycleError("Unsupported webhook routing mode")
        if url is not None:
            if not isinstance(url, str) or len(url) > 2048:
                raise LifecycleError("Supply an HTTPS webhook URL")
            parsed = urlsplit(url)
            if (
                parsed.scheme != "https"
                or not parsed.hostname
                or parsed.username
                or parsed.password
                or parsed.fragment
            ):
                raise LifecycleError("Supply an HTTPS webhook URL without credentials or fragment")
        return self._request(
            "PATCH",
            "app-definition/" + _identifier(definition_id),
            {"webhookUrl": url, "webhookUrlRouting": routing},
        )

    def create(self, spec, version):
        return self._request("POST", "app-definition", {"version": version_metadata(spec, version)})

    def upsert_metadata_version(self, definition_id, spec, version):
        """Replace a disposable version's metadata; omitted optional fields are cleared."""
        return self._request(
            "POST",
            f"app-definition/{_identifier(definition_id)}:upsert-version",
            version_metadata(spec, version),
        )
