# ADR 007: Versioned local drafts and shared publication services

Status: implemented for local use; execution and hosted transport contracts below are proposed.

`DraftStore` stores one workspace's text projects in SQLite, separately from the existing publication registry. Every mutation increments an integer version. Callers must supply the expected version for updates, archive and publication. An immediate transaction checks that version across independent connections before mutation/publication. HTTP can later map this to ETags; MCP should pass the explicit version.

Drafts may be structurally invalid while being edited. They are bounded to 100 files, 256 KiB per file and 1 MiB total UTF-8 contents. Relative POSIX paths only; hidden files, traversal, conflicting file/directory paths and unsupported paths are rejected before materialization. Import/export currently uses a file-to-text mapping, not archive extraction or arbitrary filesystem paths. Binary assets and larger project limits are deferred.

Validation materializes source in a temporary directory and calls the existing YAML/AST/dependency-metadata checks. It returns structured diagnostics with file/line/column where known. It never imports actions, invokes a build backend or installs dependencies. Valid means structurally valid, not scientifically correct or executable.

`PublicationService` centralizes the existing content-addressed publication and deployment checks. The current CLI calls it with unchanged arguments/output. Draft publication requires the selected version, then uses that same publication service; artifacts remain compatible with existing Canvas revision pins. There is no new release/environment implementation yet.

Draft archival blocks editing and publication but does not modify the deployment registry or runtime authorization. Previously deployed revisions remain available. There is no destructive deletion API. An operator must manage deployment access separately. Draft archive alone does not yet hide a workflow from the existing Canvas launcher; a later lifecycle adapter must implement that product behavior explicitly.

The draft transaction covers publication registration. A failure may leave an unreferenced immutable source artifact; repeating publication is safe. This is not a distributed transaction across artifact and registry storage. Hosted publication will need operation identities and reconciliation.

This local store is not organization-aware and must not be exposed directly as a multi-tenant service. HTTP/MCP must resolve a trusted workspace and authorization before calling these services. No authentication or remote API is implemented in this slice. SQLite and future hosted storage should share operation semantics, not require sharing their transaction implementation.

## Proposed next contracts

An optional HTTP adapter will expose these use cases, stable error codes, expected draft versions and async operation IDs. Local stdio MCP calls the same services. Add storage protocols when introducing a second implementation; do not imply the existing full-state runtime store supports distributed concurrency.

A future immutable release identifies source revision, runtime, environment image/lock, configuration and state-contract version. A source snapshot from this slice is not yet such a release.

An execution request will identify release, action, immutable inputs, scoped binding/state version, execution/attempt identity, deadline, resource profile and permitted output/connection references. The executor returns a provider handle and bounded terminal result; the scheduler owns polling/completion, leases, cancellation reconciliation and persistence. No provider credentials or Modal objects cross this interface. Customer output must be validated before state commits. Existing local Context behavior remains unchanged until a separate tested migration.

See [build plan](../build-plan.md). This change provides no new Benchling or Modal compatibility claim.
