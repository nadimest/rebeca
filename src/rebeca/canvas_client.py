"""Bounded, fixed-origin Canvas API transport; token provisioning is external."""

import json
import re
import math
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, urlencode
from urllib.request import Request, build_opener

from .webhooks import NoRedirect


class CanvasAPIError(ValueError):
    def __init__(self, message, *, retryable=False, status=None):
        super().__init__(message)
        self.retryable = retryable
        self.status = status


def validate_origin(base_url, allow_loopback=False):
    parsed = urlsplit(base_url)
    local = allow_loopback and parsed.scheme == "http" and parsed.hostname == "127.0.0.1"
    if (
        not (parsed.scheme == "https" or local)
        or not parsed.netloc
        or parsed.username
        or parsed.password
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
    ):
        raise CanvasAPIError("Configure a trusted HTTPS origin (or explicit loopback test origin)")
    return base_url.rstrip("/")


class AppCredentials:
    """Client-credentials bearer tokens; secrets stay outside persisted app state."""

    def __init__(
        self, base_url, client_id, client_secret, *, allow_loopback=False, clock=time.monotonic
    ):
        self.base_url = validate_origin(base_url, allow_loopback)
        self.client_id, self.client_secret = client_id, client_secret
        self.clock = clock
        self.expires = 0
        self.token = None
        self.lock = threading.Lock()

    def __call__(self):
        with self.lock:
            if self.token and self.clock() < self.expires:
                return self.token
            data = urlencode(
                {
                    "grant_type": "client_credentials",
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                }
            ).encode()
            request = Request(
                self.base_url + "/oauth/token",
                data=data,
                headers={
                    "Content-Type": "application/x-www-form-urlencoded",
                    "Accept": "application/json",
                },
            )
            try:
                with build_opener(NoRedirect()).open(request, timeout=2) as response:
                    body = response.read(65537)
                if len(body) > 65536:
                    raise ValueError("Response too large")
                payload = json.loads(body)
                lifetime = float(payload["expires_in"])
                token = payload["access_token"]
                if (
                    not isinstance(token, str)
                    or not token
                    or "\n" in token
                    or "\r" in token
                    or payload.get("token_type", "Bearer").lower() != "bearer"
                    or not math.isfinite(lifetime)
                    or lifetime <= 0
                ):
                    raise ValueError("Invalid token response")
                self.token = token
                self.expires = self.clock() + lifetime - min(30, lifetime / 2)
                return token
            except HTTPError as exc:
                status = exc.code
                exc.close()
                raise CanvasAPIError("App token acquisition failed", status=status) from None
            except Exception as exc:
                raise CanvasAPIError("App token acquisition failed") from exc


class CanvasClient:
    def __init__(self, base_url, token_provider, *, allow_loopback=False, timeout=2):
        self.base_url = validate_origin(base_url, allow_loopback)
        self.token_provider = token_provider
        self.timeout = timeout
        self.opener = build_opener(NoRedirect())

    def _request(self, method, canvas_id, payload=None):
        if not isinstance(canvas_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", canvas_id):
            raise CanvasAPIError("Invalid Canvas identifier")
        token = self.token_provider()
        if not isinstance(token, str) or not token or "\n" in token or "\r" in token:
            raise CanvasAPIError("No valid app access token configured")
        request = Request(
            self.base_url + "/api/v2/app-canvases/" + canvas_id,
            data=json.dumps(payload, allow_nan=False).encode() if payload is not None else None,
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
                raise CanvasAPIError("Canvas API response exceeds size limit")
            value = json.loads(body) if body else {}
            if not isinstance(value, dict):
                raise CanvasAPIError("Canvas API response must be an object")
            return value
        except HTTPError as exc:
            # Do not include response bodies, URLs, or token values in operational errors.
            raise CanvasAPIError(
                f"Canvas API returned HTTP {exc.code}",
                retryable=exc.code == 429 or exc.code >= 500,
                status=exc.code,
            ) from exc
        except (URLError, TimeoutError) as exc:
            raise CanvasAPIError("Canvas API transport failed", retryable=True) from exc
        except json.JSONDecodeError as exc:
            raise CanvasAPIError("Canvas API returned invalid JSON") from exc

    def get(self, canvas_id):
        return self._request("GET", canvas_id)

    def patch(self, canvas_id, payload):
        return self._request("PATCH", canvas_id, payload)


def input_values(canvas, component_ids):
    values = {}

    def walk(blocks):
        if not isinstance(blocks, list):
            raise CanvasAPIError("Canvas blocks must be a list")
        for block in blocks:
            if not isinstance(block, dict):
                raise CanvasAPIError("Invalid Canvas block")
            if block.get("id") in component_ids:
                if block["id"] in values:
                    raise CanvasAPIError("Duplicate Canvas input identifier")
                values[block["id"]] = block.get("value")
            if "children" in block:
                walk(block["children"])

    walk(canvas.get("blocks"))
    return {key: values.get(key) for key in component_ids}
