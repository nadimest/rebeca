# Browser login for the local backend

`rebeca auth login` implements Benchling delegated authorization-code OAuth. The browser handles Benchling sign-in/SSO and consent. The local callback validates a random, one-time state value, exact host and path, and a single authorization code. Token exchange happens in Python; the app secret stays out of the browser.

The implementation follows [Benchling's authentication guide](https://docs.benchling.com/docs/authentication): authorization at `/oauth/authorize`, code exchange and refresh at `/oauth/token`, and registered localhost HTTP redirect URIs for development. It uses the documented confidential-client flow with a client secret, without assuming public-client support. Production callbacks must use HTTPS.

## Configuration

Set these backend environment variables; `.env` is ignored by Git and must be loaded explicitly:

- `BENCHLING_URL`: trusted tenant HTTPS origin.
- `BENCHLING_CLIENT_ID`, `BENCHLING_CLIENT_SECRET`: existing REBeCA app credentials.
- `BENCHLING_REDIRECT_URI`: registered exact callback, currently `http://localhost:8765/oauth/callback`.
- `BENCHLING_SESSION_KEY`: a Fernet key for encrypting token records. It has been generated in the local `.env`; preserve it to read existing sessions. Hosted deployment should inject a separately managed encryption key through backend configuration.
- `BENCHLING_AUTH_MODE=user`: use delegated user sessions for lifecycle commands. Set `app` to use app credentials instead. There is no automatic fallback between identities.

Optional: `BENCHLING_SESSION_DB` (default `.rebeca/auth.sqlite3`) and `BENCHLING_ACCOUNT` (default `local`, a local account slot). Do not set `BENCHLING_ACCESS_TOKEN` with user mode.

```sh
set -a
source .env
set +a
uv run --extra benchling rebeca auth login
uv run --extra benchling rebeca lifecycle definitions
uv run --extra benchling rebeca auth logout
```

In user mode, a lifecycle command initiates browser login when there is no valid user session or refresh is rejected. It refreshes expiring tokens silently, persists replacement refresh tokens, and serializes refreshes with SQLite transactions because refresh tokens are single-use. API 403/404 responses do not trigger login or change identity. Logout removes the local session, not Benchling consent.

## Storage and hosting boundary

No keychain is used. Token JSON is encrypted with Fernet in a private-permission SQLite file under the ignored `.rebeca` directory; the key remains in server environment configuration. Token exchange errors, callback codes, and tokens are not printed. Session lookup is scoped to tenant origin, app client ID, and local account slot.

This is a single-account development backend that models encrypted server-side storage. The slot is not a verified hosted user ID. Hosted REBeCA still needs its own authenticated user sessions, identity-bound OAuth state, HTTPS callbacks, a hosted encrypted token store, distributed refresh coordination and key management. Do not give users a shared client secret or make account-slot selection a hosted authorization boundary.

Refresh outcomes can be ambiguous if the network fails after Benchling consumes a token, or a new token cannot be committed. There are no automatic exchange retries; a rejected refresh requests fresh browser authorization. Runtime Canvas processing continues to use app credentials separately.

## Live result: 2026-10-18

Browser authorization, callback validation and token exchange succeeded, and tokens were stored encrypted. A read-only retry of `GET /api/v3/app-definition/items?pageSize=1` with the resulting delegated token and `EARLY-ACCESS: true` still returned 404. Switching from app-only identity to delegated user identity did not resolve the definition-list failure. Follow-up verified the user identity through the User API and successfully read individual V3 definitions and versions using references discovered from V2 apps (`rebeca lifecycle discover-definitions`). No definition/version writes were attempted. See the [research record](benchling-api-lifecycle-research.md).
