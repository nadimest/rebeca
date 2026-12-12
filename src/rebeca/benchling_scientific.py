"""Narrow Benchling V2 custom-entity adapter. No arbitrary paths or PATCH payloads."""

import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener

from .canvas_client import validate_origin
from .connections import ConnectionError, bounded, identifier
from .webhooks import NoRedirect


class CustomEntityAdapter:
    def __init__(self, base_url, token_provider, *, allow_loopback=False, timeout=5):
        self.base_url = validate_origin(base_url, allow_loopback)
        self.token_provider, self.timeout = token_provider, timeout
        self.opener = build_opener(NoRedirect())

    def _request(self, method, entity_id, values=None):
        identifier(entity_id)
        token = self.token_provider()
        if (
            not isinstance(token, str)
            or not token
            or any(ord(c) < 33 or ord(c) > 126 for c in token)
        ):
            raise ConnectionError("No valid scientific app token configured")
        payload = (
            {"fields": {key: {"value": value} for key, value in values.items()}}
            if values is not None
            else None
        )
        request = Request(
            self.base_url + "/api/v2/custom-entities/" + entity_id,
            data=json.dumps(bounded(payload), allow_nan=False).encode()
            if payload is not None
            else None,
            method=method,
            headers={
                "Authorization": "Bearer " + token,
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                body = response.read(1024 * 1024 + 1)
            if len(body) > 1024 * 1024:
                raise ConnectionError("Scientific response exceeds size limit")
            entity = json.loads(body)
            if not isinstance(entity, dict) or not isinstance(entity.get("fields"), dict):
                raise ConnectionError("Invalid custom entity response")
            fields = entity["fields"]
            if any(not isinstance(v, dict) or "value" not in v for v in fields.values()):
                raise ConnectionError("Invalid custom entity fields")
            return {
                "id": entity.get("id"),
                "modified_at": entity.get("modifiedAt"),
                "fields": {k: v["value"] for k, v in fields.items()},
            }
        except HTTPError as exc:
            exc.close()
            raise ConnectionError(f"Scientific API returned HTTP {exc.code}") from None
        except (URLError, TimeoutError, OSError, ValueError) as exc:
            if isinstance(exc, ConnectionError):
                raise
            raise ConnectionError("Scientific API request failed") from None

    def read(self, entity_id):
        return self._request("GET", entity_id)

    def write(self, entity_id, fields):
        return self._request("PATCH", entity_id, fields)
