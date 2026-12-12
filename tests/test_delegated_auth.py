import json
import socket
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import urlopen

from cryptography.fernet import Fernet

from rebeca.delegated_auth import (
    AuthError,
    DelegatedCredentials,
    LoginRequired,
    SessionStore,
    _callback_uri,
)


class DelegatedTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "auth.sqlite3"
        self.key = Fernet.generate_key().decode()
        self.store = SessionStore(self.path, self.key)
        self.clock = 1000
        self.auth = DelegatedCredentials(
            "https://example.com",
            "synthetic-client",
            "synthetic-secret",
            "http://localhost:8765/oauth/callback",
            self.store,
            clock=lambda: self.clock,
        )
        self.tokens = {
            "access_token": "synthetic-access",
            "refresh_token": "synthetic-refresh",
            "expires_in": 1100,
            "refresh_token_expires_in": 2000,
        }

    def save(self):
        with self.store.transaction() as db:
            self.store.write(db, self.auth.scope, self.tokens)

    def test_encrypted_reopen_and_scope_isolation(self):
        self.save()
        self.assertNotIn(b"synthetic-access", self.path.read_bytes())
        self.assertNotIn(b"synthetic-refresh", self.path.read_bytes())
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.auth(), "synthetic-access")
        self.auth.store = SessionStore(self.path, self.key)
        self.assertEqual(self.auth(), "synthetic-access")
        for origin, client, account in [
            ("https://other.com", "synthetic-client", "local"),
            ("https://example.com", "other", "local"),
            ("https://example.com", "synthetic-client", "other"),
        ]:
            other = DelegatedCredentials(
                origin, client, "secret", self.auth.redirect_uri, self.store, account=account
            )
            with self.assertRaises(LoginRequired):
                other()
        self.auth.store.delete(self.auth.scope)
        with self.assertRaises(LoginRequired):
            self.auth()

    def test_refresh_rotation_serialized_between_callers(self):
        self.save()
        self.clock = 1090
        replacement = {
            **self.tokens,
            "access_token": "next-access",
            "refresh_token": "next-refresh",
            "expires_in": 1500,
        }
        results, errors = [], []

        def use():
            try:
                results.append(self.auth())
            except Exception as exc:
                errors.append(exc)

        with patch.object(self.auth, "_exchange", return_value=replacement) as exchange:
            threads = [threading.Thread(target=use) for _ in range(2)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            exchange.assert_called_once_with(
                {"grant_type": "refresh_token", "refresh_token": "synthetic-refresh"}
            )
        self.assertEqual(errors, [])
        self.assertEqual(results, ["next-access", "next-access"])
        with self.store.transaction() as db:
            self.assertEqual(self.store.read(db, self.auth.scope)["refresh_token"], "next-refresh")

    def test_wrong_key_and_expired_session(self):
        self.save()
        self.clock = 2001
        with self.assertRaises(LoginRequired):
            self.auth()
        self.auth.store = SessionStore(self.path, Fernet.generate_key().decode())
        with self.assertRaisesRegex(AuthError, "decrypt"):
            self.auth()

    def test_exchange_request_contract_and_no_response_leak(self):
        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *_):
                pass

            def read(self, _):
                return json.dumps(
                    {
                        "access_token": "synthetic-access",
                        "refresh_token": "synthetic-refresh",
                        "expires_in": 900,
                        "refresh_token_expires_in": 2592000,
                        "token_type": "Bearer",
                    }
                ).encode()

        with patch("rebeca.delegated_auth.build_opener") as opener:
            opener.return_value.open.return_value = Response()
            self.auth.save_code("synthetic-code")
            request = opener.return_value.open.call_args.args[0]
            form = parse_qs(request.data.decode())
            self.assertEqual(request.full_url, "https://example.com/oauth/token")
            self.assertEqual(form["grant_type"], ["authorization_code"])
            self.assertEqual(form["redirect_uri"], [self.auth.redirect_uri])
            self.assertEqual(form["client_secret"], ["synthetic-secret"])
            opener.return_value.open.side_effect = HTTPError(
                "private-url", 401, "private-body", {}, None
            )
            with self.assertRaises(LoginRequired) as caught:
                self.auth._exchange({"grant_type": "refresh_token", "refresh_token": "secret"})
            self.assertNotIn("private", str(caught.exception))

    def test_callback_requires_exact_path_host_state_and_single_code(self):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        self.auth.redirect_uri = f"http://localhost:{port}/oauth/callback"
        statuses, errors, browser_threads = [], [], []

        def open_browser(url):
            params = parse_qs(urlsplit(url).query)
            self.assertEqual(params["client_id"], ["synthetic-client"])
            self.assertNotIn("synthetic-secret", url)

            def callbacks():
                try:
                    state = params["state"][0]
                    queries = [
                        ("/wrong", {"state": state, "code": "code"}),
                        ("/oauth/callback", {"state": "wrong", "code": "code"}),
                        ("/oauth/callback", {"state": state, "code": ["a", "b"]}),
                        ("/oauth/callback", {"state": state, "code": "valid-code"}),
                    ]
                    for path, values in queries:
                        try:
                            with urlopen(
                                f"http://localhost:{port}{path}?" + urlencode(values, doseq=True),
                                timeout=5,
                            ) as response:
                                statuses.append(response.status)
                        except HTTPError as exc:
                            statuses.append(exc.code)
                            exc.close()
                except Exception as exc:
                    errors.append(exc)

            thread = threading.Thread(target=callbacks)
            browser_threads.append(thread)
            thread.start()
            self.addCleanup(thread.join)
            return True

        with patch.object(self.auth, "save_code") as exchange:
            self.auth.login(open_browser=open_browser, timeout=10, announce=lambda _: None)
            exchange.assert_called_once_with("valid-code")
        for thread in browser_threads:
            thread.join()
        self.assertEqual(statuses, [400, 400, 400, 200])
        self.assertEqual(errors, [])

    def test_callback_rejects_external_and_ambiguous_uris(self):
        for uri in (
            "https://external.com/callback",
            "http://localhost/callback",
            "http://localhost:8765/callback?query=1",
            "http://user@localhost:8765/callback",
        ):
            with self.subTest(uri=uri), self.assertRaises(AuthError):
                _callback_uri(uri)
