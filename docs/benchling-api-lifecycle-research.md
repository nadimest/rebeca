# Benchling V3 and remote lifecycle research

## Shared launcher feature publication: 2026-10-18

Added and locally verified the two-workflow router described in ADR 004, including persisted bindings, source revision pinning, user/installation checks, signed ingress and HTTP Canvas delivery. Browser proof selected different workflows in two Canvases, ran a hello action and a simulated analysis, and preserved the first choice/action state after reload.

Verified the manifest upload encoding against the official published benchling-api-client 2.0.445 source (retrieved from PyPI without installation/execution): `_get_kwargs` sends JSON to the V2 beta manifest path and parses YAML responses. Used that verified format to publish the canonical synthetic launcher manifest to version 0.1.0 of the disposable, uninstalled test definition. Read-back matched `rebeca_workflows`, generic `CANVAS` at `ENTRY`, and the two Canvas subscriptions; V3 version listing confirmed 0.1.0. No existing REBeCA definition was modified.

The definition is labelled REBeCA workflow launcher (development). Its separate runtime client ID is configured in the ignored .env, with a runtime-secret placeholder. User action to install the test version and generate/save its client secret is pending. No live Canvas, installation webhook, public receiver or tenant-sharing compatibility is claimed. See [live setup](shared-launcher.md).


## Live definition writes: 2026-10-18

With the delegated user session, created one uniquely labelled disposable, uninstalled app definition derived from a local declarative probe source. No existing REBeCA app was modified. The source and private recovery receipt are under ignored `.rebeca/lifecycle-probe/`; identifiers and tenant records are not included in this note.

| Operation | Read-back result |
| --- | --- |
| `POST /api/v3/app-definition`, initial version `0.0.1` | Definition ID matched direct GET; initial name/version matched version listing |
| `POST /api/v3/app-definition/{id}:upsert-version`, new `0.0.2` | New version name/number matched version listing |
| Same upsert for unshared `0.0.2`, changed name from declarative source | Updated name matched version listing |

All three writes completed and were verified through V3 reads. The test definition remains uninstalled and unshared, with metadata-only versions and no feature declarations. No automatic write retries were used. This proves definition creation and unshared version metadata updates for the configured caller/tenant; it does not prove feature/configuration writes, sharing, installation, upgrade, or cross-tenant behavior.

The official [upsert reference](https://docs.benchling.com/docs/api/benchling-api/app-definition/upsertversion) establishes replacement semantics. Its nested feature request variants were not fully retrievable during this session, so no guessed V3 feature payload was sent. The [App Manifest Reference](https://docs.benchling.com/docs/app-manifest-reference), [App Configuration](https://docs.benchling.com/docs/app-configuration), [Canvas guide](https://docs.benchling.com/docs/introduction-to-app-canvas) and [Shareable Apps FAQ](https://docs.benchling.com/docs/global-apps-faq) support the proposed architecture in ADR 004. No documented remote installation write was established by this research; absence from the search is not proof it does not exist.


## Identity verified; working discovery path: 2026-10-18

The delegated token subject is a user entity, not an app, and its client ID matches backend configuration. `GET /api/v3/user/{subject}` returned 200, the response ID matched the subject, the returned name matched the expected local user, and status was ACTIVE. Values were compared in memory; no identity values are retained here. This confirms the user account, not a tenant-admin role field (the user has stated they are a tenant admin).

The working `GET /api/v2/apps` response includes `appDefinition.id` and `versionNumber`. Using a real returned definition reference with the same delegated token:

| Operation | Result |
| --- | --- |
| `GET /api/v3/app-definition/{actual-definition-id}` | 200 |
| `GET /api/v3/app-definition/{actual-definition-id}/versions/items?pageSize=1` | 200 |
| `GET /api/v2-beta/app-definitions/{actual-definition-id}/versions/{actual-version}/manifest.yaml` | 200, YAML response |

Thus the 404 is specific to top-level V3 definition listing in the tested path, not all definition reads or a failure to use the user's identity. Its exact server-side cause remains unknown. Do not infer that all definition endpoints require different authentication or are unavailable.

`rebeca lifecycle discover-definitions` now explicitly discovers references through V2 apps, retaining V2 pagination and reporting its incomplete coverage: visible installed apps only, not uninstalled definitions. Direct definition lookup and version inspection stay on V3. This path was smoke-tested live. Creation, updates, sharing and installation writes remain untested.

References: [Get User](https://docs.benchling.com/docs/api/benchling-api/user/get), [V2 list apps](https://docs.benchling.com/docs/api/v2/benchling-api/apps/list-benchling-apps), [V3 definition get](https://docs.benchling.com/docs/api/benchling-api/appdefinition/get), [V3 versions](https://docs.benchling.com/docs/api/benchling-api/app-definition/versions-list), [V2 beta manifest get](https://docs.benchling.com/docs/api/v2-beta/benchling-api-beta/app-definitions/get-benchling-app-definition-version-manifest).


## Delegated login comparison: 2026-10-18

The [local backend login](benchling-login.md) completed real browser authorization, received a state-validated localhost callback, exchanged the code, and saved encrypted OAuth tokens. Retrying `GET /api/v3/app-definition/items?pageSize=1` with the delegated user token and `EARLY-ACCESS: true` returned **404**, matching app-only authentication. No tenant identifiers, records or tokens are retained here. No lifecycle writes were performed.

This weakens the app-identity-only hypothesis below. It does not establish the consenting user's exact administrative privileges; a user-permission issue remains possible. Endpoint rollout/routing or a public-reference mismatch are now stronger alternatives. Browser OAuth works, but definition management remains unverified and is not fixed by login alone.


## Working hypothesis after reference review: 2026-10-18

The leading authorization hypothesis is that the client-credentials token represents an installed app, while app-definition administration requires a suitable user identity. This is an inference, not an endpoint-specific documented requirement: the [authentication guide](https://docs.benchling.com/docs/authentication) distinguishes app identity from delegated user identity, and [Getting Started with Apps](https://docs.benchling.com/docs/getting-started-benchling-apps) says definitions in Developer Console can be edited by tenant admins and the app owner. The [definition list reference](https://docs.benchling.com/docs/api/benchling-api/app-definition/list) documents Bearer auth without establishing which principals or roles may call it. It does not establish that a 404 is permission masking.

The best discriminating next check is the identical read-only request, same origin and beta header, authenticated as a user who can manage definitions in Developer Console (personal API key for a short diagnostic, or delegated OAuth). Success would implicate caller identity; a matching 404 would increase the likelihood of endpoint rollout/routing or reference mismatch. General V3 failure and missing beta header are already contradicted by the successful controls. No user-authenticated comparison has yet been run.

## Live read-only diagnostics: 2026-10-18

Using locally configured app client credentials, with no tenant identifiers or response records retained:

| Operation | Result |
| --- | --- |
| `POST /oauth/token` (client credentials) | Successful token acquisition; token withheld |
| `GET /api/v2/apps?pageSize=1` | 200 |
| `GET /api/v3/app-installation/items?pageSize=1`, beta header present | 200 |
| `GET /api/v3/entry/items?pageSize=1`, beta header absent | 403, beta-related error |
| Same entry request, `EARLY-ACCESS: true` | 200 |
| `GET /api/v3/app-definition/items?pageSize=1`, beta header absent | 403, beta-related error |
| Same definition request, `EARLY-ACCESS: true` | 404, not-found error |

This establishes successful authentication and some live V3 read compatibility. It does not establish definition-management access. The documented definition-list operation remains unavailable to this tenant/caller combination despite sending the beta header. Endpoint rollout/availability versus authorization masking remains unresolved; verify the tenant reference and ask Benchling to confirm this operation for app-credential callers. No writes were attempted. Do not infer that all V3 beta is disabled or that the credentials are invalid. The CLI now explains the beta header on 404 and omits write-retry guidance for GET failures.

## Follow-up: 2026-10-17

Implementation: [lifecycle CLI and live check guide](benchling-lifecycle.md). The adapter now supports paged definition/version/installation inspection, definition lookup, and metadata-only create/upsert. Public request text was recovered through official search results at the corrected URLs in that guide. The upsert description explicitly says omitted optional fields are cleared; the CLI requires a replacement acknowledgement. Caller roles and delegated-token acceptance for management operations remain unverified. No Benchling environment variables or local `.env` files were configured, so no live tenant calls were made. Browser OAuth, installation provisioning, and full feature/configuration translation are not implemented.

Official public API search results now expose additional V3 beta operations, correcting the limited V3 coverage established below:

- [Create AppDefinition](https://docs.benchling.com/docs/api/benchling-api/appdefinition/create): `POST /api/v3/app-definition`, with an initial version.
- [List AppDefinition items](https://docs.benchling.com/docs/api/benchling-api/appdefinition/list): `GET /api/v3/app-definition/items`.
- [Update AppDefinition](https://docs.benchling.com/docs/api/benchling-api/app-definition/update): `PATCH /api/v3/app-definition/{app_definition_id}`.
- [Upsert App Definition Version](https://docs.benchling.com/docs/api/benchling-api/app-definition/upsertversion): `POST /api/v3/app-definition/{app_definition_id}:upsert-version`.
- [List AppInstallation items](https://docs.benchling.com/docs/api/benchling-api/app-installation/list): `GET /api/v3/app-installation/items`.

These are documented beta operations, not verified tenant capabilities. Search excerpts were available; full create/upsert pages failed to open during this check. Caller permissions, full request schemas, and tenant availability still require verification. Installation creation, upgrades, sharing, and credential provisioning remain unverified. Absence from these searches is not proof that an operation is unsupported.

Recommended first implementation slice: a lifecycle adapter plus a CLI to inspect app definitions, versions, and installations, followed by a live development-tenant create/version/read-back check after schemas and authorization are verified. Keep declarative source authoritative and lifecycle transport inside adapters. Do not build the entire onboarding UI before confirming its required operations.

## Original research: 2026-10-13

Checked 2026-10-13 against official public documentation. No authenticated tenant reference or live API calls were available; these findings do not establish live compatibility.

- The [June 2026 V3 changelog](https://docs.benchling.com/changelog/v3-rest-api-unified-api-new-stability-guidelines-and-breaking-changes) supersedes the older early-access overview: use `/api/v3`, with `EARLY-ACCESS: true` for beta endpoints. Stable endpoints receive at least 90 days notice of breaking changes; beta endpoints can change without notice.
- [Authentication](https://docs.benchling.com/docs/authentication) documents `/oauth/token`, shared tokens for V2/V3, and delegated authorization-code OAuth with user permissions. Delegated access tokens last 15 minutes; rotating, single-use refresh tokens last 30 days. Initial user sign-in/consent and a configured non-legacy app with redirect URIs are required. The Python SDK currently targets V2 and does not implement delegated OAuth.
- The [V2 beta App Definition SDK service](https://benchling.com/sdk-docs/1.24.0/benchling_sdk.services.v2.beta.v2_beta_app_definition_service.html) documents reading a version manifest and creating/updating an app definition version from a manifest. This does not establish initial app creation, sharing, installation, or upgrading through V3.
- [Managing and Sharing Apps](https://docs.benchling.com/docs/managing-and-sharing-benchling-apps) documents UI flows for creation-related management, sharing, installation, upgrades, activation, and archiving. Shared versions are immutable and installing tenants explicitly upgrade. The [Shareable Apps FAQ](https://docs.benchling.com/docs/global-apps-faq) documents tenant-admin installation using the app listing URL.

Product implication: a Connect Benchling authorization flow is supported in principle, but authorization alone does not establish complete remote lifecycle management. Keep deployment/runtime management in REBeCA and expose Benchling installation/upgrade handoffs until supported endpoints and caller permissions are verified against the target tenant's current API reference. Use app credentials for background runtime and Canvas updates; separately evaluate delegated identity for user-driven control-plane operations. The current repository's installation provisioning and delegated auth remain unimplemented.

Next verification: inspect authenticated tenant OpenAPI/reference for initial definition creation, version creation, sharing, installation, upgrade, activation/deactivation, archive/unarchive, credential management, and app-access grants. Record exact endpoints, stability, authorization requirements, and sanitized integration outcomes before implementing each capability. Do not infer endpoint availability from authentication documentation's general permissions statement.
