"""Benchling delegated OAuth and encrypted local backend sessions.

This local single-account backend is not a hosted multi-user authentication service.
"""

import hashlib
import json
import math
import os
import secrets
import sqlite3
import time
import webbrowser
from contextlib import closing, contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, build_opener

from .canvas_client import validate_origin
from .lifecycle import _NoRedirect


class AuthError(ValueError):
    pass


class LoginRequired(AuthError):
    pass


def _fernet(key):
    try:
        from cryptography.fernet import Fernet
    except ImportError:
        raise AuthError("Delegated auth requires the benchling extra") from None
    try:
        return Fernet(key.encode())
    except (ValueError, TypeError):
        raise AuthError("BENCHLING_SESSION_KEY must be a Fernet encryption key") from None


class SessionStore:
    """Encrypted session rows, scoped to origin/client/local account.

    SQLite write transactions serialize refreshes, since refresh tokens are single-use.
    The encryption key stays outside the database in server configuration.
    """

    def __init__(self, path, key):
        self.path = Path(path)
        self.cipher = _fernet(key)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Create with private permissions before SQLite writes any session bytes.
        descriptor = os.open(self.path, os.O_CREAT | os.O_RDWR, 0o600)
        os.close(descriptor)
        self.path.chmod(0o600)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS sessions (scope TEXT PRIMARY KEY, value BLOB)")

    @contextmanager
    def transaction(self):
        with closing(sqlite3.connect(self.path, timeout=30)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            yield db

    def read(self, db, scope):
        row = db.execute("SELECT value FROM sessions WHERE scope=?", (scope,)).fetchone()
        if row is None:
            return None
        try:
            return json.loads(self.cipher.decrypt(row[0]))
        except Exception:
            raise AuthError("Cannot decrypt session; check the server session key") from None

    def write(self, db, scope, value):
        encrypted = self.cipher.encrypt(json.dumps(value, allow_nan=False).encode())
        db.execute("INSERT OR REPLACE INTO sessions VALUES (?, ?)", (scope, encrypted))

    def delete(self, scope):
        with self.transaction() as db:
            db.execute("DELETE FROM sessions WHERE scope=?", (scope,))


def _callback_uri(uri):
    parsed = urlsplit(uri)
    if (
        parsed.scheme != "http"
        or parsed.hostname != "localhost"
        or not parsed.port
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or not parsed.path.startswith("/")
    ):
        raise AuthError("Local login requires a registered http://localhost:PORT/path callback")
    return parsed


class DelegatedCredentials:
    def __init__(
        self,
        origin,
        client_id,
        client_secret,
        redirect_uri,
        store,
        *,
        account="local",
        clock=time.time,
        allow_loopback=False,
    ):
        self.origin = validate_origin(origin, allow_loopback)
        self.client_id, self.client_secret = client_id, client_secret
        self.redirect_uri, self.store, self.clock = redirect_uri, store, clock
        self.scope = hashlib.sha256(
            json.dumps([self.origin, client_id, account]).encode()
        ).hexdigest()

    @classmethod
    def from_env(cls):
        required = (
            "BENCHLING_URL",
            "BENCHLING_CLIENT_ID",
            "BENCHLING_CLIENT_SECRET",
            "BENCHLING_REDIRECT_URI",
            "BENCHLING_SESSION_KEY",
        )
        for name in required:
            if not os.environ.get(name):
                raise AuthError(f"Set {name} for delegated login")
        return cls(
            *(os.environ[name] for name in required[:4]),
            SessionStore(
                os.environ.get("BENCHLING_SESSION_DB", ".rebeca/auth.sqlite3"),
                os.environ[required[4]],
            ),
            account=os.environ.get("BENCHLING_ACCOUNT", "local"),
        )

    def _exchange(self, grant):
        request = Request(
            self.origin + "/oauth/token",
            data=urlencode(
                {"client_id": self.client_id, "client_secret": self.client_secret, **grant}
            ).encode(),
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "Accept": "application/json",
            },
        )
        try:
            with build_opener(_NoRedirect()).open(request, timeout=15) as response:
                body = response.read(65537)
            if len(body) > 65536:
                raise ValueError()
            payload = json.loads(body)
            now = self.clock()
            result = {}
            for name, expiry in (
                ("access_token", "expires_in"),
                ("refresh_token", "refresh_token_expires_in"),
            ):
                token = payload[name]
                lifetime = float(payload[expiry])
                if (
                    not isinstance(token, str)
                    or not token
                    or any(ord(c) < 33 or ord(c) > 126 for c in token)
                    or not math.isfinite(lifetime)
                    or lifetime <= 0
                ):
                    raise ValueError()
                result[name] = token
                result[expiry] = now + lifetime
            if payload.get("token_type", "").lower() != "bearer":
                raise ValueError()
            return result
        except HTTPError as exc:
            status = exc.code
            exc.close()
            if status in {400, 401} and grant["grant_type"] == "refresh_token":
                raise LoginRequired("Session refresh rejected; log in again") from None
            raise AuthError(
                f"OAuth token exchange returned HTTP {status}; no retry attempted"
            ) from None
        except Exception:
            raise AuthError("OAuth exchange failed; no tokens logged or retry attempted") from None

    def save_code(self, code):
        with self.store.transaction() as db:
            value = self._exchange(
                {
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": self.redirect_uri,
                }
            )
            self.store.write(db, self.scope, value)

    def __call__(self):
        with self.store.transaction() as db:
            value = self.store.read(db, self.scope)
            if not value or value["refresh_token_expires_in"] <= self.clock():
                raise LoginRequired("No valid user session; run rebeca auth login")
            if value["expires_in"] > self.clock() + 30:
                return value["access_token"]
            value = self._exchange(
                {"grant_type": "refresh_token", "refresh_token": value["refresh_token"]}
            )
            self.store.write(db, self.scope, value)
            return value["access_token"]

    def login(self, *, open_browser=webbrowser.open, timeout=180, announce=print):
        parsed = _callback_uri(self.redirect_uri)
        state = secrets.token_urlsafe(32)
        result = {}

        class Callback(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass  # URLs contain authorization codes; never log them.

            def do_GET(self):
                query = urlsplit(self.path)
                values = parse_qs(query.query, keep_blank_values=True)
                valid_state = values.get("state", [])
                valid = (
                    query.path == parsed.path
                    and self.headers.get("Host") == parsed.netloc
                    and len(valid_state) == 1
                    and secrets.compare_digest(valid_state[0], state)
                )
                codes, errors = values.get("code", []), values.get("error", [])
                if not valid or not (
                    (len(codes) == 1 and codes[0] and not errors)
                    or (len(errors) == 1 and errors[0] and not codes)
                ):
                    status, message = 400, b"Invalid OAuth callback. Return to the terminal."
                else:
                    result.update({"code": codes[0]} if codes else {"denied": True})
                    status, message = 200, b"Authorization received. Return to the REBeCA terminal."
                self.send_response(status)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(message)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("Referrer-Policy", "no-referrer")
                self.end_headers()
                self.wfile.write(message)

        # Bind before opening the browser so a port conflict cannot lose the callback.
        class CallbackServer(HTTPServer):
            def get_request(self):
                connection, address = super().get_request()
                connection.settimeout(2)
                return connection, address

        with CallbackServer(("127.0.0.1", parsed.port), Callback) as server:
            server.timeout = 1
            authorization_url = (
                self.origin
                + "/oauth/authorize?"
                + urlencode(
                    {
                        "client_id": self.client_id,
                        "redirect_uri": self.redirect_uri,
                        "response_type": "code",
                        "state": state,
                    }
                )
            )
            announce("Opening Benchling login. Complete sign-in and consent in your browser.")
            if not open_browser(authorization_url):
                raise AuthError("Could not open browser; retry from a desktop terminal")
            deadline = time.monotonic() + timeout
            while not result and time.monotonic() < deadline:
                server.handle_request()
        if not result:
            raise AuthError("Benchling login timed out; no session saved")
        if result.get("denied"):
            raise AuthError("Benchling authorization was declined; no session saved")
        self.save_code(result["code"])
        announce("Benchling user session saved encrypted on the local backend.")
