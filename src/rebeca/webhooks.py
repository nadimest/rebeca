"""Benchling ingress verification and normalization; transport is kept separate."""

import base64
import binascii
import json
import re
import time
import threading
from dataclasses import dataclass
from urllib.request import HTTPRedirectHandler, build_opener


class WebhookError(ValueError):
    def __init__(self, message, *, code="invalid_webhook"):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Installation:
    tenant_id: str
    installation_id: str
    app_definition_id: str
    base_url: str
    feature_ids: frozenset[str]


@dataclass(frozen=True)
class CanvasEvent:
    event_id: str
    kind: str
    tenant_id: str
    installation_id: str
    feature_id: str
    canvas_id: str | None
    resource_id: str | None
    button_id: str | None
    user_id: str | None

    def interaction(self, inputs: dict):
        if self.kind != "interaction":
            raise WebhookError("Lifecycle events cannot dispatch an action")
        return {
            "event_id": self.event_id,
            "canvas_id": json.dumps([self.tenant_id, self.installation_id, self.canvas_id]),
            "button_id": self.button_id,
            "inputs": inputs,
        }


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise WebhookError("JWKS redirects are not allowed")


class JwksCache:
    """Trusted fixed-origin key discovery, six-hour expiry, rate-limited refresh."""

    def __init__(self, app_definition_id, *, loader=None, clock=time.monotonic):
        if not re.fullmatch(r"appdef_[A-Za-z0-9_-]+", app_definition_id):
            raise WebhookError("Invalid configured app definition ID")
        self.url = f"https://apps.benchling.com/api/v1/apps/{app_definition_id}/jwks"
        self.loader = loader or self._fetch
        self.clock = clock
        self.cached = None
        self.loaded_at = float("-inf")
        self.attempted_at = float("-inf")
        self.lock = threading.Lock()

    def _fetch(self):
        with build_opener(NoRedirect()).open(self.url, timeout=2) as response:
            data = response.read(65537)
        if len(data) > 65536:
            raise WebhookError("JWKS response exceeds size limit")
        return json.loads(data)

    def keys(self, *, refresh=False):
        with self.lock:
            return self._keys(refresh=refresh)

    def _keys(self, *, refresh=False):
        now = self.clock()
        expired = self.cached is None or now - self.loaded_at >= 6 * 60 * 60
        if expired or (refresh and now - self.attempted_at >= 60):
            if now - self.attempted_at < 60:
                raise WebhookError("JWKS refresh unavailable; retry later", code="keys_unavailable")
            self.attempted_at = now
            try:
                document = self.loader()
                if (
                    not isinstance(document, dict)
                    or not isinstance(document.get("keys"), list)
                    or not document["keys"]
                ):
                    raise WebhookError("Invalid JWKS document")
                self.cached = document["keys"]
                self.loaded_at = now
            except Exception as exc:
                raise WebhookError(
                    "Unable to load verification keys", code="keys_unavailable"
                ) from exc
        return self.cached


def _decode(value):
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def _signature_matches(keys, signatures, signed):
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

    for key in keys:
        try:
            if (
                key.get("kty") != "EC"
                or key.get("crv") != "P-256"
                or key.get("use", "sig") != "sig"
            ):
                continue
            x, y = _decode(key["x"]), _decode(key["y"])
            if len(x) != 32 or len(y) != 32:
                continue
            public = ec.EllipticCurvePublicNumbers(
                int.from_bytes(x), int.from_bytes(y), ec.SECP256R1()
            ).public_key()
        except (ValueError, KeyError, TypeError, AttributeError, binascii.Error):
            continue
        for signature in signatures.split():
            try:
                version, encoded = signature.split(",", 1)
                if version not in {"v1b", "v1bder", "v2bder"}:
                    continue
                raw = base64.b64decode(encoded, validate=True)
                if version == "v1b":
                    if len(raw) != 64:
                        continue
                    raw = encode_dss_signature(int.from_bytes(raw[:32]), int.from_bytes(raw[32:]))
                public.verify(raw, signed, ec.ECDSA(hashes.SHA256()))
                return True
            except (ValueError, InvalidSignature, binascii.Error):
                continue
    return False


def verify(body: bytes, headers: dict, cache: JwksCache, *, now=None):
    if not isinstance(body, bytes) or len(body) > 1024 * 1024:
        raise WebhookError("Webhook body must be bytes, at most 1 MiB")
    normalized = {}
    for key, value in headers.items():
        name = key.lower()
        if name in normalized:
            raise WebhookError("Duplicate webhook header", code="invalid_headers")
        normalized[name] = value
    try:
        event_id = normalized["webhook-id"]
        timestamp = normalized["webhook-timestamp"]
        signatures = normalized["webhook-signature"]
        if not all(isinstance(v, str) and v for v in (event_id, timestamp, signatures)):
            raise ValueError()
        if (
            not re.fullmatch(r"[0-9]{1,12}", timestamp)
            or abs((time.time() if now is None else now) - int(timestamp)) > 300
        ):
            raise ValueError()
        if len(event_id) > 256 or len(signatures) > 8192:
            raise ValueError()
        signed = event_id.encode("ascii") + b"." + timestamp.encode("ascii") + b"." + body
    except (KeyError, ValueError, UnicodeError) as exc:
        raise WebhookError(
            "Missing or invalid webhook headers/timestamp", code="invalid_headers"
        ) from exc
    if not _signature_matches(cache.keys(), signatures, signed) and not _signature_matches(
        cache.keys(refresh=True), signatures, signed
    ):
        raise WebhookError("Webhook signature did not verify", code="invalid_signature")
    return event_id


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise WebhookError("Duplicate JSON field", code="invalid_payload")
        result[key] = value
    return result


def _invalid_constant(value):
    raise WebhookError("Invalid JSON constant", code="invalid_payload")


def delivery_kind(body, headers, cache, *, now=None):
    """Classify a signed envelope for Stable routing; callers still check full scope."""
    verify(body, headers, cache, now=now)
    try:
        payload = json.loads(
            body, object_pairs_hook=_unique_object, parse_constant=_invalid_constant
        )
        kind = payload["message"]["type"]
        if kind == "v2.app.installed":
            return "lifecycle"
        if kind in {"v2.canvas.created", "v2.canvas.initialized", "v2.canvas.userInteracted"}:
            return "canvas"
        raise WebhookError("Unsupported webhook message", code="unsupported_event")
    except (KeyError, TypeError, UnicodeError, json.JSONDecodeError) as exc:
        raise WebhookError("Invalid webhook message", code="invalid_payload") from exc


def verified_payload(body, headers, installation, cache, *, now=None):
    """Authenticate an app-signal envelope against an already trusted installation."""
    expected_url = f"https://apps.benchling.com/api/v1/apps/{installation.app_definition_id}/jwks"
    if cache.url != expected_url:
        raise WebhookError("Verification keys belong to a different configured app")
    event_id = verify(body, headers, cache, now=now)
    try:
        payload = json.loads(
            body, object_pairs_hook=_unique_object, parse_constant=_invalid_constant
        )
        if payload["version"] != "0" or payload["channel"] != "app_signals":
            raise WebhookError("Unsupported webhook envelope", code="invalid_payload")
        if (
            payload["tenantId"],
            payload["app"]["id"],
            payload["appDefinition"]["id"],
            payload["baseURL"].rstrip("/"),
        ) != (
            installation.tenant_id,
            installation.installation_id,
            installation.app_definition_id,
            installation.base_url.rstrip("/"),
        ):
            raise WebhookError(
                "Webhook does not match the trusted installation", code="identity_mismatch"
            )
        return event_id, payload
    except (KeyError, TypeError, AttributeError, UnicodeError, json.JSONDecodeError) as exc:
        raise WebhookError("Invalid app signal payload", code="invalid_payload") from exc


def receive_installation(body, headers, installation, cache, *, now=None):
    """Acknowledge only the documented installed notice; never provision from it."""
    event_id, payload = verified_payload(body, headers, installation, cache, now=now)
    if (
        not isinstance(payload.get("message"), dict)
        or payload["message"].get("type") != "v2.app.installed"
    ):
        raise WebhookError("Unsupported installation notice", code="unsupported_event")
    return event_id


def discover_installation(body, headers, selected, cache, *, lifecycle=False, now=None):
    """Learn the tenant only from a signed delivery for the selected app/origin."""
    expected_url = f"https://apps.benchling.com/api/v1/apps/{selected['app_definition_id']}/jwks"
    if cache.url != expected_url:
        raise WebhookError("Verification keys belong to another app")
    verify(body, headers, cache, now=now)
    try:
        payload = json.loads(
            body, object_pairs_hook=_unique_object, parse_constant=_invalid_constant
        )
        tenant = payload["tenantId"]
        if not isinstance(tenant, str) or not re.fullmatch(r"ten_[a-zA-Z0-9_-]{1,120}", tenant):
            raise WebhookError("Invalid tenant identity", code="invalid_payload")
        installation = Installation(
            **{**selected, "tenant_id": tenant, "feature_ids": frozenset(selected["feature_ids"])}
        )
    except (KeyError, TypeError, UnicodeError, json.JSONDecodeError) as exc:
        raise WebhookError("Invalid setup delivery", code="invalid_payload") from exc
    # The selected definition, installation and tenant origin are pinned before
    # this request. A signature alone never authorizes a different installation.
    if lifecycle:
        receive_installation(body, headers, installation, cache, now=now)
    else:
        receive(body, headers, installation, cache, now=now)
    return {**selected, "tenant_id": tenant}


def receive(body: bytes, headers: dict, installation: Installation, cache: JwksCache, *, now=None):
    event_id, payload = verified_payload(body, headers, installation, cache, now=now)
    try:
        message = payload["message"]
        kinds = {
            "v2.canvas.created": "created",
            "v2.canvas.initialized": "initialized",
            "v2.canvas.userInteracted": "interaction",
        }
        kind = kinds.get(message["type"])
        if kind is None:
            raise WebhookError("Unsupported Canvas event", code="unsupported_event")
        feature = message["featureId"]
        if feature not in installation.feature_ids:
            raise WebhookError("Unknown installation feature", code="feature_mismatch")
        for field in ("canvasId", "resourceId", "buttonId", "userId"):
            if field in message and (not isinstance(message[field], str) or not message[field]):
                raise WebhookError(f"Invalid {field}")
        if kind in {"created", "interaction"} and not message.get("canvasId"):
            raise WebhookError("Canvas identifier is required")
        if kind == "interaction" and not message.get("buttonId"):
            raise WebhookError("Button identifier is required")
        if kind == "initialized" and not message.get("resourceId"):
            raise WebhookError("Resource identifier is required for initialization")
        return CanvasEvent(
            event_id,
            kind,
            installation.tenant_id,
            installation.installation_id,
            feature,
            message.get("canvasId"),
            message.get("resourceId"),
            message.get("buttonId"),
            message.get("userId"),
        )
    except (KeyError, TypeError, AttributeError, UnicodeError, json.JSONDecodeError) as exc:
        raise WebhookError("Invalid Canvas webhook payload") from exc
