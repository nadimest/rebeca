# Control panel and managed SaaS delivery

> Superseded launch direction (December 12, 2026): [ADR 030](decisions/030-mit-services-led-release.md) selects MIT, a useful public developer preview, and scoped implementation services. No additional features, Cloud delivery, or open-core packaging are prerequisites for release. The plans and licensing references below record earlier decisions.

> Licensing update (2026-11-08): the owner selected Elastic License 2.0 for the public core. [ADR 029](decisions/029-source-available-license.md) supersedes earlier license proposals and pending-license statements. Current product claims use source-available terminology; historical open-source descriptions below retain their dated context.

> Priority update (2026-11-07): the [adoption and launch plan](launch-plan.md) now sequences work around one useful starter and a complete first-use journey. Earlier polish/expansion lists remain backlog; resolve defects needed for that journey and preserve all execution, isolation and publication gates.

Updated: 2026-11-01. This is the active customer-experience delivery track under [P4/P5 of the product plan](build-plan.md). The [README](../README.md) describes shipped capability; this file records steps, evidence and remaining gates. Keep both updated in the same change that delivers a capability.

## Current priority — Open-source core polish (2026-11-01)

Polish the self-hosted UI and backend before resuming Cloud delivery. Review the local pages with the user and turn accepted feedback into focused implementation work. Existing Cloud foundations remain retained. The older C1–C5 checklists and build log below describe their dated scope; use subsequent delivery evidence when assessing completion.

Project workspace redesign delivered 2026-11-01: a single project header/save action and four primary views (Design, Code, Build & test, Deploy). The designer now uses workflow graphs with owned screen nodes, button connections and screen breadcrumbs (ADR 027), insertion popovers and a contextual properties drawer. Code uses a file/folder explorer, a dark syntax-colored editor with line numbers and closable tabs opened on demand (ADR 026); preview remains optional; settings/history and project actions move to one menu. Browser acceptance on disposable projects covers edits/saves, navigation guards, creation, flow contracts, archived inspection and compact layouts. See [ADR 025](decisions/025-project-workspace-redesign.md).

Workflow-owned screens delivered 2026-11-01: schema-3 source, whole-journey graph editing, screen waits and per-button continuations compiled into the existing durable bounded execution protocol. New starters use the model directly; no old-draft upgrade layer. Reusable computation remains explicit. See [ADR 027](decisions/027-workflow-owned-screens.md).

Accepted Sessions/logging work (Sessions delivered; System logs pending):

- [x] Replace the flat Runs page with Sessions grouped by scoped Canvas identity, preserving history across reloads and later visits.
- [x] Show project, connection, pinned release, first/latest activity and action-run outcomes per session; provide a timeline of selection, navigation, runs and delivery.
- [x] Keep navigation as activity without counting it as a computation run. Keep fixture tests distinct and preserve inspection of non-Canvas executions.
- [x] Provide action/flow run details with status, duration, permitted inputs/outputs, Python logs and readable errors.
- [ ] Add a separate structured System logs stream and local viewer with time, severity, component/message filters and links to related sessions/runs. Emit records to stdout for optional external collectors.
- [ ] Define capture, redaction and local retention before adding log persistence; verify scoped grouping, replay handling, navigation counts, redaction and session/run correlation with meaningful fixtures and integration checks.

The open-source core includes useful diagnostics and basic local inspection. Cloud adds operated collection, aggregation, indexed search at scale, retention/archive, saved queries, dashboards and alerts. The commercial value is managed convenience; self-hosters retain diagnostic information and can operate their own observability tools. See the [agreed boundary](build-plan.md#sessions-and-observability-boundary-agreed-2026-11-01).

“Canvas session” is a REBeCA grouping of a persistent Canvas instance. Benchling's optional App Status `sessionId` remains a separate unit-of-work concept; adopting this UI does not implement that API integration.

Sessions delivered 2026-11-01: read-only scoped history, independently paginated lists/timelines, action-run classification, fixture separation, detail redaction and browser inspection. Existing local workspace history was inspected without executing actions or changing deployments. Timestamp/action metadata additions preserve older records with unknown fields; no new input/output/log payload persistence or retention policy is introduced. System-log capture/retention remains the next slice. See [ADR 024](decisions/024-canvas-sessions-and-observability.md).

## Outcome

A scientist connects Benchling and an external AI client, creates/edits a workflow, previews and tests it, publishes/builds/deploys a selected release, and diagnoses runs without private scripts, SQLite edits or manually operated tunnels. Source and bounded page/flow authoring share one application definition; built-in chat remains deferred.

The local panel is a self-hostable product foundation. Hosted identity, organization orchestration, secret provisioning and managed workers belong in the private sibling `rebeca-cloud`. Do not present local operator access as SaaS sign-in, static preview as test execution, source publication as deployment, or empty operational screens as healthy connections.

## C1 — Real browser authoring workspace

- [x] Separate loopback browser session/CSRF boundary; preserve the bearer HTTP API's origin rejection.
- [x] Workflow list, search, empty/loading/error states and archived filter.
- [x] Create starter/import source, duplicate, rename, archive and export.
- [x] Source-file editor, unsaved-change handling, expected-version saves and conflict diagnostics.
- [x] Static Canvas preview from the existing renderer; invalid source shows diagnostics without executing Python.
- [x] Explicit immutable source publication and source/release/deployment distinction.
- [x] Read-only recent run receipts/logs, releases, registry publication and Canvas delivery metadata.
- [x] Local MCP configuration for the same workspace; connection setup guidance without fake connected states.
- [x] Package assets with the Python distribution; no frontend build service or CDN dependency.
- [x] Browser create/rename/edit/error-repair/publish/duplicate/archive acceptance and compact-window visual review.
- [x] Final regression verification, JavaScript syntax and source/wheel asset packaging.
- [ ] Dedicated phone viewport/accessibility audit before hosted pilot.

Exit: in a fresh workspace, a user creates a workflow, introduces/fixes a validation error, previews, publishes, duplicates and archives through the UI. A concurrent service edit is rejected rather than overwritten. Source never executes in the browser/service. The panel truthfully exposes its local scope.

## C2 — Explicit isolated tests and asynchronous builds

- [x] Local shared durable operation services for source-revision build requests and isolated fixture tests; hosted adapters remain pending.
- [x] Local UI build/test history, inputs, progress, errors and cancellation; queued work survives restart and abandoned allocations require review.
- [x] Reserve operator-configured build/event allowances before allocating Modal; no compute on page load. Provider currency metering remains pending.
- [x] Synthetic scientific fixtures only; tests have no live broker or production assignment path.
- [x] UI review of selected source, declared dependencies, runtime and fixed action limits before build; inspect resolved lock in the built release before tests/deployment.

Exit: build/test a selected revision from the panel in real Modal, inspect output and failure, and prove repeated requests/restarts do not duplicate execution or spending. No trusted-local runner fallback.

## C3 — Connection and deployment journey

- [ ] Guided verified Benchling installation, connection health and explicit app/user access mode.
- [ ] Secret metadata/rotate/revoke controls without returning secret values.
- [x] Local release-backed project catalog and tested release activation/disable/rollback services.
- [x] Local UI target/release/access/limits review; source publication never silently activates execution.
- [x] Existing Canvas release pins are visible and retained through update/rollback/restart; scientific effects are explicitly not rolled back.

Exit: create/preview/test/deploy/update a workflow through the panel and external assistant, then use it in real Benchling without private script/SQLite/tunnel operation. Installation automation may remain guided manual until verified.

## C4 — Managed foundation (private repository)

- [x] Initialize sibling private local repository; no remote publication.
- [x] Initial operator-managed organization membership and server-selected workspace resolution.
- [x] Select Supabase Auth/Postgres/private Storage with FastAPI/Python and Modal (ADR 015).
- [x] Initial private token-verification/read-only organization API, migrations and Postgres isolation tests.
- [x] Browser sign-in/session and organization selection implementation with encrypted durable sessions.
- [x] Organization-scoped Postgres drafts and private source artifact adapters using shared public authoring services.
- [x] Browser/real-Postgres/official-SDK fixture acceptance, including logout, restart, revocation and cross-organization denial.
- [x] Configure the restricted live connection/Storage credential and verify actual Supabase Auth/Storage with approved synthetic pilot accounts.
- [x] Live membership revocation immediately denies an existing session; restoring the original membership restores access with source intact.
- [ ] Hosted transactional state/queue/artifact adapters, public ingress and supervised workers.
- [ ] Remote MCP authorization/scopes/client revocation and second-client acceptance.
- [ ] Secret isolation, retention/restore and cross-organization negative tests across all interfaces.

Exit: two test organizations use the product independently, including restart/revocation/restore evidence, without access to each other's drafts, artifacts, jobs, credentials or logs. Initial workspace-path separation alone does not pass this gate.

## C5 — Paid pilot readiness

- [ ] Atomic usage allowances and warnings before paid compute; explicit optional overages.
- [ ] Pilot entitlements, onboarding, operating/support cost measurement and renewal conversations.
- [ ] Resolve IP/license rights before publication or commercial launch.

## Build log

### 2026-10-24 — C1 implementation

Created `rebeca panel` and packaged browser assets. The panel uses the existing authoring application services through a separate browser boundary; the original HTTP/MCP contract stays authoring-only. It never imports actions or automatically builds/executes/deploys. Added focused checks for sessions, Origin/Host/CSRF, oversized requests, stale edits, static validation/publication, metadata minimization and read-only operational inspection. Browser acceptance passed create/rename/edit/invalid-source repair/preview/publication/duplicate/archive using real service records. All 136 public tests passed, including six new panel integration tests. JavaScript syntax, Ruff lint/format, local documentation links and source/wheel asset packaging passed. The private membership boundary passed two tests. A dedicated phone viewport/accessibility audit remains a pilot gate.

The user selected a sibling private `rebeca-cloud` repository. It contains a concrete membership/workspace boundary and its tests, not deployed accounts/hosting. Provider decisions and credential setup are still needed for managed sign-in, storage and deployment.

### 2026-10-24 — Design correction from user feedback

Inspected canvas-builder `src/index.css`, AppSidebar/AppTopBar, DashboardPage and shadcn-style button components. The user requested this visual direction. Replaced the initial green theme with dark slate navigation, blue primary actions, neutral cards, compact tabs/toolbars, line icons and grid/list workflow views. Added collapsible editor navigation and improved source text sizing. The implementation uses the same component patterns in packaged HTML/CSS/JavaScript; it does not import the legacy React business logic, Supabase data model or secrets. Legacy provenance/license clearance remains a release gate.

C1 is delivered locally. The product journey is not complete: C2 browser builds/isolated tests, C3 connection/deployment services and C4 hosted identity/operations remain pending. Hosted identity/storage provider selection has been requested; canvas-builder uses Supabase, but no legacy project credentials or data have been reused.


### 2026-10-25 — Managed provider decision and first Supabase foundation

The user accepted Supabase Auth/Postgres/private Storage alongside FastAPI/Python and Modal. Created the dedicated development project in Stockholm under the selected organization. The private repository has asymmetric JWT verification, read-only identity/organization discovery, restricted-role Postgres access, four versioned migrations and a private artifact bucket. Eleven private tests passed, including signed-token/API-to-Postgres and isolation/revocation cases. Live inspection verified schema/grants, private bucket and ES256 JWKS; no hosted sign-in or workflow storage is claimed. The public runtime gained documentation only in this slice.

Automatic approval review rejected an additional persistent operator role grant for live policy testing; it was omitted. Real Postgres integration passed locally; positive/cross-organization checks through a live restricted connection remain pending. Next: configure that connection, browser Auth/session flow and organization-scoped authoring storage before connecting the hosted panel. Artifact authorization, workers and remote MCP remain gates.


Follow-up provider-guidance review: an explicit cached-setting subquery cleared both policy performance warnings without changing permissions. The local real-Postgres suite verifies InitPlan execution count; all 11 private tests still pass. Live security findings and performance warnings are clear, with only an informational unused-index notice. The restricted live connection/browser sign-in gates and rejected operator grant status are unchanged.


### 2026-10-25 — Cloud authoring journey implementation

Added private browser sign-in/out and organization selection, eight-hour encrypted Postgres sessions with serialized token refresh, Postgres drafts/revision metadata and verified immutable source snapshots in private Storage. The browser reuses the public panel through a transport/bootstrap interface. The public service gained injectable storage factories and a canonical snapshot helper; local defaults and its independent boot were verified. Pilot membership provision/revoke is an explicit operator-only command with a separate connection. No builds, execution, connections, remote MCP or deployment were enabled.

All 136 public tests and 28 private tests passed. Manual browser acceptance passed sign-in, create/edit/preview/publish, switching organizations, reload, logout and reopening saved source using real Postgres with synthetic provider fixtures. Official SDK wire checks cover password/refresh/logout and multipart immutable upload/read-back. Both distributions build with packaged assets. Six development migrations are applied; anonymous/browser roles cannot read the private source/session tables. See ADR 016 and the private setup guide for boundaries.

**At implementation handoff**, private configuration and pilot accounts were pending. The subsequent live check below supersedes that status. These application organizations are distinct from the Supabase account organization. The prior rejected operator-role grant remains omitted; it is not needed by the restricted application connection. No live scientific records were touched.

Credential setup follow-up: added a private interactive helper that prepares app-role password SQL for the operator to run, takes the dashboard Connect host/port and accepts the Storage `sb_secret_` key through a hidden terminal prompt. It protects `.env`, avoids the administrative `postgres` credential and resumes safely after a pause. Three dedicated secret-handling checks passed. The Supabase dashboard sign-in and app Auth sign-in are separate steps.

## 2026-10-25 live configuration check

The private service connects to the development project as the restricted app role using full TLS certificate/hostname verification and Supabase’s dashboard-linked CA. Private bucket metadata access, anonymous authoring denial and cross-origin rejection passed. Added an explicit trusted-CA setup option; the private regression suite now passes 28 tests. Actual signed-in publication/reopen and two-organization acceptance subsequently passed after explicit synthetic account/organization approval. Public hosting and managed execution remain unfinished.

## 2026-10-25 live Cloud authoring acceptance

The browser signed in against actual Supabase Auth, created/edited/saved/previewed a workflow, published source to private Storage and reopened it after service restart and logout/sign-in. Two independently authenticated organizations kept different source under the same workflow ID. Eighteen foreign-organization route checks returned 404; stale edits returned 409. Immutable publication retry/read-back, actual refresh rotation and logout/cookie-replay/refresh-revocation passed. Validation/publication did not execute the Python marker fixture. The running API is still local loopback, not a publicly hosted service.

After explicit approval, live membership removal/restoration passed: an existing session immediately lost draft/history/artifact access, then regained original owner access without source changes. The development security adviser reports leaked-password protection disabled (a Pro+ feature); production password/account policy remains a gate. No scientific data or compute was involved. Next delivery remains durable hosted jobs/workers, isolated builds/tests/deployment and usage controls.

## 2026-10-25 source editor highlighting

Added packaged Prism grammars for Python, YAML/YML, TOML and JSON with a restrained light theme: blue keys, purple keywords/booleans, green strings, amber functions/sections, warm numbers and muted comments. Unknown extensions remain plain text; large files and forced-colors mode retain the native editor. Workflow text is rendered through text nodes, never parsed as HTML. The native textarea preserves editing/selection/undo, Tab and save shortcuts, read-only/busy controls and synchronized scrolling. Cloud serves the same asset. No CDN, injected style policy exception or Node runtime is required. Maintainer asset builds are pinned and reproducible in frontend/.

Verification: six panel integration checks pass, including delivery of the new script under the unchanged CSP; Cloud asset-route smoke check passes. The Python wheel includes the syntax bundle and MIT license. Browser review passed YAML/Python/TOML file switching, live editing/dirty state, literal HTML-like comments, long-source vertical scrolling and restoring the unchanged saved v2 draft. No workflow source was saved or published during this UI-only check.

## 2026-10-25 — Projects, Git and application designer

The user accepted Git-backed projects, folder organization, multi-page apps, reusable flow graphs and GUI/MCP authoring over one source model, and removed backward compatibility as a requirement. [ADR 017](decisions/017-projects-git-application-flows.md) supersedes earlier visual-editor deferrals for this bounded scope. Implemented local project/folder CRUD and assignment, operator-linked exact-commit Git import/diff/sync with conflict checks, patch export, CI publication/provenance, schema-2 pages/branches/subflows, persisted release page/inputs, pure navigation without compute, and visual page/graph editing. New starters use schema 2.

The synthetic Lab tools app demonstrates Fill Plate and Hitpick sharing a subflow. Existing release/installation isolation, cancellation/replay and source-vs-deployment boundaries remain. The local services expose the same operations through CLI/HTTP/MCP and the panel. Managed project storage, remote Git-provider authentication/webhooks, automatic PR creation and live multi-page Benchling/Modal acceptance remain open; browser build/deployment and hosted operations gates above are unchanged.

Verification completed: 155 public tests pass. New fixtures cover real stdio project/design tools, exact-commit CI publication, Git conflicts/ref movement/patch application, malformed-fixture admission before compute, source-byte preservation, page/flow worker protocol, saved-completion recovery and stale-page dispatch. Ruff lint/format, both JavaScript syntax checks, source/wheel builds and packaged designer/demo assets pass. Browser acceptance created a project in Research/Plates, created the multi-page demo, saved a component change while preserving Python, reviewed/applied a synthetic Git commit, dragged a graph node, saved/reopened its position and inspected the branch controls. The preview uses disposable local state; no production data, live compute or deployment was used. New remote-Git and hosted operational capabilities are not claimed.

### 2026-10-25 — Automatic graph layout, browser-only preferences

The user requested automatic layout and at most browser-local positioning. The graph now follows its edges left to right, with branches on separate rows and an Auto layout reset. Dragging persists only in session storage and never marks the source dirty or increments its version. The design API accepts/returns structure only. Retired layout files are omitted from import/read/export and new publications, removed on draft save, and ignored in Git merge baselines. Existing immutable revisions retain their hashes.

## 2026-10-25 — One application per project; tags replace folders

[ADR 018](decisions/018-application-projects-and-tags.md) supersedes the grouping model above. Projects now are application drafts, with source, pages/flows/actions, Git and release history on one identity. Removed the separate Workflows navigation, folder controls and assignment operations. Flat tags use the same versioned writes as source across local panel/HTTP/MCP/CLI; filtering/grouping views remain deferred. Managed transports must enable tags explicitly.

Verification: 158 public tests pass, including existing-draft migration, one-application project identity, tag normalization/rejection, shared source/tag versions, CLI create/edit/clear, HTTP and real stdio MCP parity, and Git provenance preservation. Ruff lint/format, JavaScript syntax, package builds and diff checks pass. Browser acceptance created a tagged multi-page project, opened its designer, saved tags on the existing Git-linked demo, reopened after a full reload and verified tag chips on the single Projects catalog. The extra acceptance project was archived; no code executed, compute was allocated or source deployed.

## 2026-10-26 — Durable local Build & Test

[ADR 019](decisions/019-browser-builds-and-fixture-tests.md) and [the usage guide](build-test.md) describe the separate local compute surface. SQLite records request IDs, pinned source/runtime/policy, cumulative reservations, build phases and incremental fixture receipts. An exclusive OS worker lock serializes execution. Queued work survives restart; abandoned running work becomes interrupted and requires provider review, without automatic allocation retries. Cancellation fences late results and stops further events; blocking image layers may finish before acknowledgement. Scientific test records are synthetic and no broker is configured. Managed compute remains a separate adapter.

Verification: 174 public tests pass. New checks cover atomic concurrent allowances, immutable request IDs, no imports during review/build, cross-project revision denial, process-lock ownership/takeover, queued and abandoned operation restart behavior, image/action cancellation, late-result fencing, synthetic scientific records, strict page/state assertions, action failure logs, ambiguous cleanup receipt inspection, browser CSRF and static authoring capabilities. The real Modal SDK stdin boundary now carries flow/flow_spec; source/flow execution fixture tests alone had not covered that missing field. Ruff lint/format, JavaScript syntax, wheel/source builds and packaged service/worker/UI asset checks pass.

Live local-browser-to-Modal acceptance on 2026-10-26 used the synthetic Lab tools project, one build allowance and ten event allowances. One environment build succeeded. Five ordered interactions passed, including two isolated Python subflow computations and navigation through fill/results/home/hitpick/results with state assertions. A separate navigation fixture intentionally expected home after opening fill and reported the exact page mismatch. A real server restart preserved one succeeded build, one succeeded test and one failed test, six execution receipts, two action sandbox receipts, and the same reservations (one build, six events). No deployment, Benchling request or scientific connection was made. Cancellation/ambiguous worker-loss behavior is covered by provider fixtures; this check does not claim new live Benchling compatibility or hosted operations.


## 2026-10-26 — Local release deployment controls delivered

Project **Deployments** now reviews operator-configured targets, exact successful fixture receipts, source/runtime/resources/dependency locks, current access and event allowance. Activation, disable and rollback use version checks, idempotent request recovery and append-only history. A dynamic shared launcher atomically pins selected releases; current authorization applies at admission, work and delivery. Invocation reservations persist across replay/restart and concurrent admission.

Real development-tenant acceptance passed two Modal releases, A/B activation, old-pin preservation, rollback, fresh post-rollback selection, actual receiver/worker/panel restart, a pinned B hitpick action after restart, and disable rejection without new work. Both releases passed five fixtures; 189 public tests pass. The temporary routing was restored and verified, the relay/dispatcher stopped, and the deployment left disabled. See [deployment guide](deployments.md) and [ADR 020](decisions/020-release-deployment-controls.md). C3's guided connection/secret journey remains open: this check used explicit local operator setup. Hosted execution/storage, independent customer installation and remote MCP remain separate gates.


## 2026-10-26 — Rendered page and flow editor

Replaced the page component rows with a Canvas surface, render previews for all supported controls, a draggable component library, inline section children and property inspection. Flow cards include page previews, branch ports/arrows, pointer connections with cycle rejection, pan/zoom/Fit and browser-only arrangement. Added an expanded editor and accessible movement/connection alternatives. Shared source preview now uses the same safe renderer. Current official Benchling visual examples inform the approximation; external data remains unresolved and controls remain inert. Browser drag/edit/save/reload/layout/read-only checks and 189 regression tests pass. See [usage](application-flows.md) and ADR 017 for evidence.


## 2026-11-01 — Workflow-owned screens

Delivered schema-3 whole-journey authoring with owned screens, per-button continuations, conditions, computation subflows and explicit workflow switches. Design opens on the graph; screens open with a return breadcrumb. Compilation derives bounded interaction plans while source, Python and Git/publication identity remain canonical. Runtime/release result validation fences worker output to the selected interaction's terminal screens. No draft migration layer was added.

Verification: 242 regression tests pass, including new schema/ownership/wait/cycle cases, static no-import preview/publication, canonical HTTP and real stdio MCP edits, local persistent resume/replay, subprocess computations, detached retry/recovery and forged result-screen rejection. Ruff lint/format, JavaScript syntax, package builds and wheel asset checks pass. Disposable browser checks cover screen/graph edits and saves, workflow/screen/button creation, keyboard connections, archived inspection and 430/760px layouts without horizontal document overflow. Saved-source readback preserves Python and leaves the import marker absent. The untouched synthetic Lab tools draft now uses the new demo at version 2. The panel was refreshed; no source was published, no provider compute allocated and no deployed Canvas bindings changed.
