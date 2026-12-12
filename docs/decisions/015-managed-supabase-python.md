# ADR 015: Supabase services with a Python Cloud control plane

Status: accepted by the user on 2026-10-25. Initial private Cloud identity/database foundation implemented; the hosted customer journey remains pending.

Use a dedicated REBeCA Cloud Supabase project for Auth, Postgres and private artifact storage. Keep FastAPI and Python workers for trusted application services, and Modal for isolated customer Python and dependency builds. Edge Functions are not required for this initial architecture. FastAPI hosting and worker supervision remain separate choices; selecting Supabase does not deploy the Python service.

This is a private `rebeca-cloud` integration. The public runtime, local panel, HTTP/stdio MCP adapters, validator, SDK, Benchling adapter and Modal adapter remain independently self-hostable. Do not add Supabase account checks or private dependencies to them. Consume shared application services rather than forking source validation or publication.

Supabase identity is not a REBeCA organization or a Benchling permission grant. Verify access-token signature, fixed project issuer, audience, lifetime and user/session claims before reading organization membership. Use asymmetric signing keys through the project's fixed JWKS endpoint; reject anonymous, service-role and unsupported-algorithm tokens. Initial local JWT verification accepts an issued token until expiry; it does not establish immediate Auth-session revocation. Recheck organization membership on each organization request. Remote MCP OAuth, consent and scopes still need their own client acceptance tests.

Keep workflow mutations behind the Python application services. The initial Postgres adapter uses a dedicated restricted role, transaction-local verified subject and row policies in a non-browser schema. Neither browser users nor the anonymous Data API role receive schema access. Migration/operator credentials must not be the API's database connection. Initial organization endpoints are read-only; membership provisioning/revocation is operator-managed. The previous SQLite workspace catalog remains local evidence and is not hosted shared durability.

Keep artifacts private. A bucket alone is not an artifact authorization service: writes, object naming, organization ownership, checksums, download authorization and retention must be implemented before workflow artifact access is enabled. Storage service credentials never enter customer sandboxes or browser configuration. No public bucket or long-lived public artifact URLs are part of this slice.

Supabase manages infrastructure; REBeCA still owns durable job admission, leases, cancellation, outbox completion, scientific effect receipts, budgets, backups/restore acceptance and authorization. Existing SQLite operations must not be relabeled as distributed Postgres operations. No source is executed while validating schema or authenticating requests.

## Evidence and remaining gates

A dedicated Stockholm development project was created under the user-selected Supabase organization. Four versioned private migrations establish organizations/membership, restricted read policies, policy initialization optimization and a private 16 MiB artifact bucket. The live schema/bucket/access grants and ES256 JWKS were inspected. Public/anonymous schema access is denied. The security adviser reported no findings; the performance adviser has no remaining warnings after the explicit cached-setting follow-up. An informational unused-index notice is retained on the empty development database. A real Postgres EXPLAIN ANALYZE check confirms the lookup InitPlans execute at most once per statement.

Eleven private tests cover signed identities, invalid tokens, missing/local-panel sessions, unavailable keys, real Postgres organization isolation, transaction-local identity cleanup, membership revocation, write denial, privileged-connection rejection and the previous workspace boundary. These use synthetic signing keys and a minimal local `auth.users` foreign-key fixture, not a live Supabase sign-in. The hosted operator cannot assume the API role by default; an additional persistent grant was rejected by automatic approval review and omitted. Live positive/foreign-organization checks through a restricted database connection remain pending.

Still required: restricted database credentials and deployment configuration, browser sign-in/session integration, hosted organization provisioning, Postgres draft/registry/job adapters, authorized artifact operations, public API/worker hosting, remote MCP interoperability and restore tests. The local panel at port 8769 remains the local operator workspace.

## Verified references

Reviewed 2026-10-25: [JWT verification](https://supabase.com/docs/guides/auth/jwts), [JWT claims](https://supabase.com/docs/guides/auth/jwt-fields), [direct Python/Postgres connections](https://supabase.com/docs/guides/database/connecting-to-postgres), [database roles](https://supabase.com/docs/guides/database/postgres/roles), [row policies](https://supabase.com/docs/guides/database/postgres/row-level-security), [private storage access](https://supabase.com/docs/guides/storage/security/access-control), and [PyJWT verification](https://pyjwt.readthedocs.io/en/stable/usage.html).
