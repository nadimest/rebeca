"""Local connection setup, private credentials and evidence-based diagnostics."""

import json
import os
import secrets
import time
import tempfile
import uuid
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, build_opener

from pydantic import Field, SecretStr, StrictInt

from .authoring_api import Inputs
from .benchling_setup import BenchlingSetup, diagnose_error
from .deployments import DeploymentStore
from .webhooks import NoRedirect


class ConnectRequest(Inputs):
    name: str = Field(min_length=1, max_length=200)
    base_url: str = Field(max_length=2048)
    client_id: SecretStr
    client_secret: SecretStr
    installation_id: str | None = Field(default=None, pattern=r"^app_[a-zA-Z0-9_-]{1,120}$")


class EditConnection(Inputs):
    expected_version: StrictInt = Field(ge=1)
    name: str = Field(min_length=1, max_length=200)
    client_id: SecretStr | None = None
    client_secret: SecretStr | None = None


class ConnectionSettings(Inputs):
    expected_version: StrictInt = Field(ge=1)
    users: str | list[str]
    event_allowance: StrictInt = Field(ge=0, le=100000)


class SetupRequest(Inputs):
    expected_version: StrictInt = Field(ge=0)
    name: str = Field(min_length=1, max_length=200)
    tenant_id: str = Field(pattern=r"^ten_[a-zA-Z0-9_-]{1,120}$")
    installation_id: str = Field(pattern=r"^app_[a-zA-Z0-9_-]{1,120}$")
    app_definition_id: str = Field(pattern=r"^appdef_[a-zA-Z0-9_-]{1,120}$")
    base_url: str = Field(max_length=2048)
    feature_id: str = "rebeca_workflows"
    modal_app: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")
    users: str | list[str]
    event_allowance: StrictInt = Field(ge=0, le=100000)
    client_id: SecretStr | None = None
    client_secret: SecretStr | None = None


class ProbeRequest(Inputs):
    canvas_id: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9_-]{1,128}$")


def credential_cipher(root, *, create=False):
    from cryptography.fernet import Fernet

    directory = Path(root) / "secrets"
    if create:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = directory / "connections.key"
    if create and not path.exists():
        with tempfile.NamedTemporaryFile(dir=directory) as temporary:
            temporary.write(Fernet.generate_key())
            temporary.flush()
            try:
                os.link(temporary.name, path)
            except FileExistsError:
                pass
    return Fernet(path.read_bytes())


def prepare_store(root):
    store = DeploymentStore(root)
    store.db.execute("""CREATE TABLE IF NOT EXISTS benchling_connections (
        target_id TEXT PRIMARY KEY, credentials BLOB, endpoint_id TEXT NOT NULL,
        checked REAL, diagnostic TEXT)""")
    store.db.execute("""CREATE TABLE IF NOT EXISTS pending_connections (
        id TEXT PRIMARY KEY, name TEXT NOT NULL, version INTEGER NOT NULL,
        installation TEXT NOT NULL, modal_app TEXT NOT NULL,
        user_ceiling TEXT NOT NULL, event_allowance INTEGER NOT NULL,
        route TEXT NOT NULL UNIQUE)""")
    store.db.execute("""CREATE TABLE IF NOT EXISTS connection_ingress_diagnostics (
        target_id TEXT PRIMARY KEY, checked REAL NOT NULL, status INTEGER NOT NULL,
        code TEXT NOT NULL)""")
    store.db.commit()
    return store


def runtime_credentials(root, target_id):
    with prepare_store(root) as store:
        row = store.db.execute(
            "SELECT credentials FROM benchling_connections WHERE target_id=?", (target_id,)
        ).fetchone()
    if row is None or row[0] is None:
        raise ValueError("Runtime credentials are missing; open Connections")
    return json.loads(credential_cipher(root).decrypt(row[0]))


MESSAGES = {
    "awaiting_webhook": "App credentials checked. Set the webhook URL in Benchling, then insert a new REBeCA workflows Canvas to finish connecting automatically.",
    "missing_credentials": "Add the installed app's client ID and secret from the Developer Console.",
    "invalid_credentials": "Credentials were rejected. Check the tenant, activation and rotated secret.",
    "invalid_credentials_or_setup": "Check the app client ID, secret and installation setup.",
    "insufficient_permissions": "Grant the app access in Benchling's App Workspace Access tab, then verify again.",
    "installation_or_resource_unavailable": "Installation or Canvas is not visible. Check IDs, app access and tenant capability; 404 alone cannot distinguish them.",
    "rate_limited": "Benchling rate limited the check. Wait before verifying again.",
    "benchling_unreachable": "Cannot complete the Benchling check. Check network, tenant URL and service availability.",
    "credentials_unreadable": "Credentials cannot be decrypted. Restore the connection key backup or replace credentials.",
    "access_verified": "Authentication and installation visibility checked. Canvas write access is established by an actual delivery.",
}


INGRESS_MESSAGES = {
    "accepted_canvas": "Signed Canvas delivery accepted.",
    "accepted_lifecycle": "Signed installation notice accepted.",
    "invalid_headers": "Delivery reached REBeCA but its signing headers or timestamp were missing or invalid. A test request is not proof of a real signed Canvas delivery.",
    "invalid_signature": "Delivery signature did not match this app's verification keys. Check that the webhook URL belongs to the selected Benchling app.",
    "keys_unavailable": "Cannot retrieve this app's verification keys. Check network access and retry.",
    "invalid_payload": "Delivery reached REBeCA but its message was not a supported Benchling app-signal envelope. Insert a fresh REBeCA workflows Canvas to send a real event.",
    "unsupported_event": "The signed delivery contains an unsupported message type. REBeCA currently accepts installation notices and Canvas events; a test or other event cannot complete setup.",
    "identity_mismatch": "The signed delivery belongs to a different tenant, installation or app. Check the selected app and the webhook URL.",
    "feature_mismatch": "The signed Canvas delivery uses a different feature. Insert the REBeCA workflows Canvas from the installed launcher manifest.",
    "route_mismatch": "The message does not match the /canvas or /lifecycle suffix. Copy the base webhook URL into Benchling; Stable and Suffixed routing are both supported.",
    "connection_unavailable": "Connection is unavailable or disabled. Reload Connections and check its settings.",
    "invalid_webhook": "Delivery was rejected by the webhook adapter. Check the app setup and retry with a real Canvas event.",
    "ingress_unavailable": "The receiver could not persist this delivery. Check the local service and retry.",
}


class OnboardingService:
    def __init__(self, root, *, public_url=None, adapter=None, clock=time.time):
        self.root = Path(root).resolve()
        self.adapter, self.clock = adapter or BenchlingSetup(), clock
        if public_url:
            p = urlsplit(public_url)
            if (
                p.scheme != "https"
                or not p.hostname
                or p.username
                or p.password
                or p.path not in {"", "/"}
                or p.query
                or p.fragment
            ):
                raise ValueError("Configure a permanent HTTPS origin for webhook hosting")
        self.public_url = public_url.rstrip("/") if public_url else None

    def credentials(self, data):
        if (data.client_id is None) != (data.client_secret is None):
            raise ValueError("Supply both client ID and secret, or leave both unchanged")
        if data.client_id is None:
            return None
        values = {k: getattr(data, k).get_secret_value() for k in ("client_id", "client_secret")}
        if any(
            not 1 <= len(v) <= 4096 or any(ord(c) < 33 or ord(c) > 126 for c in v)
            for v in values.values()
        ):
            raise ValueError("Supply bounded client credentials without whitespace")
        return values

    def encrypt(self, values):
        return (
            credential_cipher(self.root, create=True).encrypt(json.dumps(values).encode())
            if values is not None
            else None
        )

    def create(self, data):
        from .authoring_api import AuthoringFailure
        from .canvas_client import validate_origin
        from .compute import OperationStore

        data = ConnectRequest(**data)
        if not data.name.strip():
            raise ValueError("Choose a connection name")
        base_url = validate_origin(data.base_url)
        credentials = self.credentials(data)
        try:
            installations = self.adapter.discover(base_url, credentials)
        except Exception as exc:
            code = diagnose_error(exc)
            raise AuthoringFailure(code, MESSAGES[code], 422) from None
        if not installations:
            raise AuthoringFailure(
                "no_installed_apps",
                "No installed shareable app is visible. Install the launcher version in Benchling, then retry.",
                422,
            )
        if data.installation_id is None and len(installations) > 1:
            return {"needs_selection": True, "installations": installations}
        selected = next(
            (i for i in installations if i["installation_id"] == data.installation_id),
            installations[0] if data.installation_id is None else None,
        )
        if selected is None:
            raise ValueError("Choose an app from the discovered installations")
        installation = {
            "tenant_id": None,
            "installation_id": selected["installation_id"],
            "app_definition_id": selected["app_definition_id"],
            "base_url": base_url,
            "feature_ids": ["rebeca_workflows"],
        }
        with OperationStore(self.root) as compute:
            modal_app = compute.policy()["app"] or "rebeca-development"
        target_id = "connection-" + uuid.uuid4().hex
        route = json.dumps([base_url, selected["installation_id"], selected["app_definition_id"]])
        encrypted = self.encrypt(credentials)
        with prepare_store(self.root) as store, store.db:
            store.db.execute("BEGIN IMMEDIATE")
            duplicate = store.db.execute(
                "SELECT id FROM pending_connections WHERE route=? UNION ALL "
                "SELECT id FROM deployment_targets WHERE json_extract(installation,'$.base_url')=? "
                "AND json_extract(installation,'$.installation_id')=? AND feature_id='rebeca_workflows'",
                (route, base_url, selected["installation_id"]),
            ).fetchone()
            if duplicate:
                raise AuthoringFailure(
                    "conflict", "This app is already connected. Edit the existing connection.", 409
                )
            store.db.execute(
                "INSERT INTO pending_connections VALUES (?,?,?,?,?,?,?,?)",
                (
                    target_id,
                    data.name.strip(),
                    1,
                    json.dumps(installation),
                    modal_app,
                    '"*"',
                    20,
                    route,
                ),
            )
            store.db.execute(
                "INSERT INTO benchling_connections(target_id,credentials,endpoint_id) VALUES (?,?,?)",
                (target_id, encrypted, secrets.token_hex(16)),
            )
        return self.read(target_id)

    def update(self, target_id, data):
        from .authoring_api import AuthoringFailure

        data = EditConnection(**data)
        current = self.read(target_id)
        t = current["target"]
        if data.expected_version != t["version"]:
            raise AuthoringFailure("conflict", "Connection changed; reload setup", 409)
        if not data.name.strip():
            raise ValueError("Choose a connection name")
        values = self.credentials(data)
        if current["ready"]:
            return self.save(
                target_id,
                {
                    "expected_version": data.expected_version,
                    "name": data.name,
                    **{k: v for k, v in t["installation"].items() if k != "feature_ids"},
                    "feature_id": t["feature_id"],
                    "modal_app": t["modal_app"],
                    "users": t["user_ceiling"],
                    "event_allowance": t["event_allowance"],
                    **(values or {}),
                },
            )
        encrypted = self.encrypt(values)
        with prepare_store(self.root) as store, store.db:
            store.db.execute("BEGIN IMMEDIATE")
            changed = store.db.execute(
                "UPDATE pending_connections SET name=?,version=version+1 WHERE id=? AND version=?",
                (data.name.strip(), target_id, data.expected_version),
            )
            if changed.rowcount != 1:
                raise AuthoringFailure("conflict", "Connection changed; reload setup", 409)
            store.db.execute(
                "UPDATE benchling_connections SET credentials=COALESCE(?,credentials),checked=NULL,diagnostic=NULL WHERE target_id=?",
                (encrypted, target_id),
            )
        return self.read(target_id)

    def settings(self, target_id, data):
        from .authoring_api import AuthoringFailure
        from .deployments import users

        data = ConnectionSettings(**data)
        ceiling = users(data.users)
        current = self.read(target_id)
        t = current["target"]
        if current["ready"]:
            with prepare_store(self.root) as store:
                private = store.target(target_id)
                store.configure(
                    target_id,
                    t["name"],
                    t["installation"],
                    t["feature_id"],
                    t["modal_app"],
                    ceiling,
                    data.event_allowance,
                    expected_version=data.expected_version,
                    enabled=t["enabled"],
                    scientific_policy=private["scientific_policy"],
                )
        else:
            with prepare_store(self.root) as store, store.db:
                changed = store.db.execute(
                    "UPDATE pending_connections SET user_ceiling=?,event_allowance=?,version=version+1 WHERE id=? AND version=?",
                    (json.dumps(ceiling), data.event_allowance, target_id, data.expected_version),
                )
                if changed.rowcount != 1:
                    raise AuthoringFailure("conflict", "Connection changed; reload settings", 409)
        return self.read(target_id)

    def finish_identity(self, target_id, installation, expected_version):
        """Promote only an identity already verified by the fixed-key webhook adapter."""
        from .authoring_api import AuthoringFailure

        with prepare_store(self.root) as store:
            pending = store.db.execute(
                "SELECT * FROM pending_connections WHERE id=?", (target_id,)
            ).fetchone()
            if pending is None:
                if store.target(target_id)["installation"] != installation:
                    raise ValueError("Connection identity changed")
                return
            expected = json.loads(pending["installation"])
            if any(installation[k] != expected[k] for k in expected if k != "tenant_id"):
                raise ValueError("Webhook does not match selected installation")

            def finish(db):
                changed = db.execute(
                    "DELETE FROM pending_connections WHERE id=? AND version=?",
                    (target_id, expected_version),
                )
                if changed.rowcount != 1:
                    raise AuthoringFailure("conflict", "Connection changed; retry delivery", 409)
                db.execute(
                    "UPDATE deployment_targets SET version=? WHERE id=?",
                    (expected_version + 1, target_id),
                )
                db.execute(
                    "UPDATE benchling_connections SET checked=NULL,diagnostic=NULL WHERE target_id=?",
                    (target_id,),
                )

            store.configure(
                target_id,
                pending["name"],
                installation,
                "rebeca_workflows",
                pending["modal_app"],
                json.loads(pending["user_ceiling"]),
                pending["event_allowance"],
                expected_version=0,
                prepare=finish,
            )

    def save(self, target_id, data):
        data = SetupRequest(**data)
        installation = {
            k: getattr(data, k)
            for k in ("tenant_id", "installation_id", "app_definition_id", "base_url")
        }
        installation["feature_ids"] = [data.feature_id]
        encrypted = self.encrypt(self.credentials(data))
        with prepare_store(self.root) as store:
            existing = store.target(target_id) if data.expected_version else None

            def save_credentials(db):
                db.execute(
                    "INSERT INTO benchling_connections(target_id,credentials,endpoint_id) VALUES (?,?,?) "
                    "ON CONFLICT(target_id) DO UPDATE SET credentials=COALESCE(excluded.credentials,credentials),checked=NULL,diagnostic=NULL",
                    (target_id, encrypted, secrets.token_hex(16)),
                )

            # Identity, credentials and diagnostic invalidation share one transaction.
            store.configure(
                target_id,
                data.name,
                installation,
                data.feature_id,
                data.modal_app,
                data.users,
                data.event_allowance,
                expected_version=data.expected_version,
                prepare=save_credentials,
                enabled=existing["enabled"] if existing else True,
                scientific_policy=existing["scientific_policy"] if existing else None,
            )
        return self.read(target_id)

    def list(self):
        with prepare_store(self.root) as store:
            ids = [t["id"] for t in store.targets()]
            ids += [
                r[0]
                for r in store.db.execute("SELECT id FROM pending_connections ORDER BY name,id")
            ]
        return {
            "connections": [self.read(target_id) for target_id in ids],
            "public_url": self.public_url,
        }

    def read(self, target_id):
        with prepare_store(self.root) as store:
            pending = store.db.execute(
                "SELECT * FROM pending_connections WHERE id=?", (target_id,)
            ).fetchone()
            if pending:
                target = dict(pending)
                target.pop("route")
                target["installation"] = json.loads(target["installation"])
                target["user_ceiling"] = json.loads(target["user_ceiling"])
                target.update(
                    feature_id="rebeca_workflows",
                    enabled=False,
                    events_reserved=0,
                    events_remaining=target["event_allowance"],
                    observations={
                        r[0]: r[1]
                        for r in store.db.execute(
                            "SELECT kind,observed FROM deployment_observations WHERE target_id=?",
                            (target_id,),
                        )
                    },
                )
            else:
                target = store.target(target_id, public=True)
            row = store.db.execute(
                "SELECT * FROM benchling_connections WHERE target_id=?", (target_id,)
            ).fetchone()
            ingress = store.db.execute(
                "SELECT checked,status,code FROM connection_ingress_diagnostics WHERE target_id=?",
                (target_id,),
            ).fetchone()
        observations = target["observations"]
        now = self.clock()
        configured = bool(row and row["credentials"])
        diagnostic = json.loads(row["diagnostic"]) if row and row["diagnostic"] else None

        def alive(kind):
            seen = observations.get(kind)
            return bool(seen and 0 <= now - seen < 15)

        return {
            "target": target,
            "ready": pending is None,
            "credentials_configured": configured,
            "endpoint_id": row["endpoint_id"] if row else None,
            "webhook_url": f"{self.public_url}/webhook/{target_id}" if self.public_url else None,
            "checked": row["checked"] if row else None,
            "last_delivery": {**dict(ingress), "message": INGRESS_MESSAGES[ingress["code"]]}
            if ingress
            else None,
            "diagnostic": diagnostic
            or {
                "code": "missing_credentials"
                if not configured
                else "awaiting_webhook"
                if pending
                else "not_checked"
            },
            "receiver": "running" if alive("receiver_seen") else "stopped",
            "worker": "running" if alive("worker_seen") else "stopped",
            "compute_worker": "running" if alive("compute_seen") else "stopped",
            "signed_delivery_seen": observations.get("signed_ingress"),
            "canvas_delivered": observations.get("delivered"),
        }

    def record_ingress(self, target_id, status, code):
        """Store only a fixed diagnostic code; never a payload, header or exception."""
        if code not in INGRESS_MESSAGES:
            code = "invalid_webhook"
        with prepare_store(self.root) as store, store.db:
            store.db.execute(
                "INSERT INTO connection_ingress_diagnostics(target_id,checked,status,code) "
                "SELECT target_id,?,?,? FROM benchling_connections WHERE target_id=? "
                "ON CONFLICT(target_id) DO UPDATE SET checked=excluded.checked,status=excluded.status,code=excluded.code",
                (self.clock(), status, code, target_id),
            )

    def verify(self, target_id, canvas_id=None):
        current = self.read(target_id)
        try:
            credentials = runtime_credentials(self.root, target_id)
        except Exception:
            code = (
                "credentials_unreadable"
                if current["credentials_configured"]
                else "missing_credentials"
            )
            diagnostic = {"code": code}
        else:
            try:
                diagnostic = self.adapter.probe(
                    current["target"]["installation"], credentials, canvas_id
                )
            except Exception as exc:
                diagnostic = {"code": diagnose_error(exc)}
        diagnostic["message"] = MESSAGES.get(diagnostic["code"], "Verify setup")
        diagnostic["webhook"] = self.probe_endpoint(target_id, current)
        with prepare_store(self.root) as store, store.db:
            store.db.execute("BEGIN IMMEDIATE")
            # Do not attach old credentials' successful probe to a newer configuration.
            version = store.db.execute(
                "SELECT version FROM deployment_targets WHERE id=? UNION ALL "
                "SELECT version FROM pending_connections WHERE id=?",
                (target_id, target_id),
            ).fetchone()
            if version is None or version[0] != current["target"]["version"]:
                from .authoring_api import AuthoringFailure

                raise AuthoringFailure(
                    "conflict", "Connection changed during verification; retry", 409
                )
            store.db.execute(
                "UPDATE benchling_connections SET checked=?,diagnostic=? WHERE target_id=?",
                (self.clock(), json.dumps(diagnostic), target_id),
            )
        return self.read(target_id)

    def probe_endpoint(self, target_id, current):
        if not current["webhook_url"] or not current["endpoint_id"]:
            return "hosting_not_configured"
        try:
            request = Request(
                current["webhook_url"] + "/health", headers={"Accept": "application/json"}
            )
            with build_opener(NoRedirect()).open(request, timeout=3) as response:
                data = response.read(4097)
            value = json.loads(data) if len(data) <= 4096 else {}
            return (
                "reachable"
                if value == {"endpoint_id": current["endpoint_id"]}
                else "wrong_endpoint"
            )
        except Exception:
            return "unreachable"
