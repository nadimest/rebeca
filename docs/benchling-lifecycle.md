# Benchling lifecycle spike

Live check on 2026-10-18: user identity was confirmed through the User API. Top-level V3 definition listing returns 404, but direct definition lookup and version listing return 200 using IDs discovered from V2 apps. Use `discover-definitions` for visible installed-app references. A disposable definition was subsequently created, versioned and updated with matching read-backs; feature/configuration writes and installation remain unverified. See the [sanitized diagnostic record](benchling-api-lifecycle-research.md).

The experimental `rebeca lifecycle` CLI targets documented V3 **beta** app metadata operations. It sends `EARLY-ACCESS: true`. It works independently of REBeCA Cloud and does not import or execute application actions. This is not a full app deployment or installation command.

## Inspect and preview

Preview a create request without credentials or network access:

```sh
uv run rebeca lifecycle plan examples/hello-canvas/rebeca.yaml --version 0.1.0
```

The app name comes from the validated `rebeca.yaml`; the version is an explicit release argument. Generated request bodies are derived artifacts. For now they contain only name and version number. Canvas blocks are not app-definition features; this spike does not translate components into feature declarations or subscriptions.

Supply a trusted tenant origin as `BENCHLING_URL` (for example `https://your-development-tenant.benchling.com`) and either:

- `BENCHLING_ACCESS_TOKEN`: a bearer token acquired outside this CLI, including a delegated user token; or
- `BENCHLING_CLIENT_ID` and `BENCHLING_CLIENT_SECRET`: existing app credentials. The token provider uses `/oauth/token` and caches tokens in memory for this command.

Configure these through your shell or secret manager. Do not pass secrets as CLI arguments or commit them. The CLI does not load `.env` files automatically. For browser login, encrypted sessions and delegated refresh, use [user auth mode](benchling-login.md). App-credential support is not proof that an installed app has permission to manage app definitions. Caller authorization must be verified on the development tenant.

```sh
# The top-level V3 definitions list currently returns 404 on the tested tenant.
uv run rebeca lifecycle discover-definitions --page-size 10
uv run rebeca lifecycle installations --page-size 10
uv run rebeca lifecycle get appdef_EXAMPLE
uv run rebeca lifecycle versions appdef_EXAMPLE
```

`discover-definitions` uses V2 apps and returns definition references with installation IDs, source and coverage metadata. It excludes uninstalled definitions, and counts visible apps without a definition reference separately. It is not a silent fallback for `definitions`.

Lists return one page, including `nextToken` when present. Pass it unchanged using `--next-token 'TOKEN'`; the adapter encodes it as a query value and never follows API-supplied URLs. Inspection prints tenant data to stdout: keep live output out of Git and shared logs.

## Development-tenant write/read check

Use a disposable application definition on a development tenant. First confirm that V3 beta is enabled and the chosen caller can perform these operations. A 403 does not by itself distinguish missing permissions from tenant availability. These requirements remain unverified locally.

```sh
uv run rebeca lifecycle create examples/hello-canvas/rebeca.yaml --version 0.1.0
# Take the returned definition ID, then read it and its initial version:
uv run rebeca lifecycle get appdef_EXAMPLE
uv run rebeca lifecycle versions appdef_EXAMPLE
# Preview and then write another disposable metadata-only version:
uv run rebeca lifecycle plan examples/hello-canvas/rebeca.yaml --version 0.2.0 --definition-id appdef_EXAMPLE
uv run rebeca lifecycle upsert-version appdef_EXAMPLE examples/hello-canvas/rebeca.yaml --version 0.2.0 --replace-metadata-only
uv run rebeca lifecycle versions appdef_EXAMPLE
```

Check that the returned names/version numbers match source and release arguments. **Upsert clears omitted optional fields**, including features, description, configuration and message subscriptions. Do not use this metadata-only command on a configured version. The explicit flag acknowledges this API behavior; it does not preserve omitted fields. Shared-version mutability must also be checked against the tenant contract.

There are no automatic retries, including on 429/5xx. A timed-out or failed write may already have taken effect. List definitions/versions and reconcile before repeating a create or upsert. Error messages include HTTP status but omit remote bodies and tokens; response sizes, timeouts, origins, identifiers and redirects are bounded.

Record sanitized outcomes: date, operation, HTTP status, auth method, caller role, tenant beta availability, and whether read-back matched. Replace actual names/IDs and exclude credentials and tenant records. Live read-only diagnostics are recorded above; no definition or version writes have been attempted.

## Verified documentation and remaining boundary

Checked 2026-10-17 using official public API documentation:

- [Create AppDefinition](https://docs.benchling.com/docs/api/benchling-api/app-definition/create): `POST /api/v3/app-definition`, initial version name/number.
- [Get AppDefinition](https://docs.benchling.com/docs/api/benchling-api/app-definition/get): `GET /api/v3/app-definition/{id}`.
- [List definitions](https://docs.benchling.com/docs/api/benchling-api/app-definition/list) and [list versions](https://docs.benchling.com/docs/api/benchling-api/app-definition/versions-list): `pageSize` (maximum 100), `nextToken`, `items` responses.
- [List installations](https://docs.benchling.com/docs/api/benchling-api/app-installation/list): read-only installation inspection.
- [Upsert version](https://docs.benchling.com/docs/api/benchling-api/appdefinition/upsertversion): version identified by `versionNumber`; optional omissions clear values.

Public reference text establishes request shape, not caller roles or live compatibility. The local integration tests use a synthetic HTTP server, not Benchling. Creation of installations, sharing, upgrades, activation, archiving, credential provisioning and access grants are outside this adapter pending endpoint and authorization verification. The [local browser login](benchling-login.md) works, but a live definition-list request still returned 404 with delegated credentials; hosted multi-user onboarding remains pending.
