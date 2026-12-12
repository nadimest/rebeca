# Implementation backlog

> Superseded launch direction (December 12, 2026): [ADR 030](decisions/030-mit-services-led-release.md) selects MIT, a useful public developer preview, and scoped implementation services. No additional features, Cloud delivery, or open-core packaging are prerequisites for release. The plans and licensing references below record earlier decisions.

> Licensing update (2026-11-08): the owner selected Elastic License 2.0 for the public core. [ADR 029](decisions/029-source-available-license.md) supersedes earlier license proposals and pending-license statements. Current product claims use source-available terminology; historical open-source descriptions below retain their dated context.

> Priority update (2026-11-07): the [adoption and launch plan](launch-plan.md) now sequences work around one useful starter and a complete first-use journey. Earlier polish/expansion lists remain backlog; resolve defects needed for that journey and preserve all execution, isolation and publication gates.

The [build plan](build-plan.md) is the current forward plan. The historical M0–M5 sections below retain earlier scope/evidence and are not the sequencing authority. ADR 006 supersedes the earlier broad dashboard deferral with a small operational panel.

## Current priority (2026-11-01)

Polish the open-source core UI and backend before resuming Cloud delivery. Sessions now groups scoped Canvas history with activity timelines and action-run inspection, separates navigation from computation counts, and keeps fixture/other executions separately inspectable. The project editor now uses a single workspace with contextual controls, a page/flow picker, an on-demand property drawer and optional Code preview (ADR 025). The separate structured System logs viewer and capture/retention policy remain next. Cloud adds managed observability convenience while useful diagnostics remain in the core. See the [active UI checklist](control-panel-build-plan.md#current-priority--open-source-core-polish-2026-11-01) and [ADR 024](decisions/024-canvas-sessions-and-observability.md). Older milestone checklists below retain their dated scope/evidence.

## Forward delivery checklist (2026-10-25)

Active customer-experience work is tracked in [the control-panel build plan](control-panel-build-plan.md).

- [ ] P0: Inspect legacy canvas-builder provenance/reuse; resolve publication rights and pilot prerequisites; record stack/provider decisions and platform spikes.
- [ ] P1: Complete release/environment and executor contracts. Local draft CRUD (without deletion), optimistic concurrency, diagnostics and shared publication services are implemented; see ADR 007.
  - [x] Local draft create/list/read/update/archive/export and publication from an expected version.
  - [x] Shared publication/deployment service used by the existing CLI.
  - [x] Boundary tests for stale edits, path/size limits, static validation and retained published artifacts.
  - [x] Implement pinned release/environment/executor contracts and explicit recovery/completion boundaries (ADRs 009–013).
- [ ] P2: Complete manual authoring/client compatibility evidence.
  - [x] Optional loopback HTTP API and stdio MCP tools/resources/prompt over shared services.
  - [x] Static HTML/Canvas preview, strict versions, local authorization and structured errors.
  - [x] Official-client stdio acceptance loop and HTTP parity/security tests.
  - [x] User verified Codex Desktop capability/listing and counter create/validate/preview/publication (2026-10-23).
  - [ ] Verify a second named external client and deliberate validation-error repair in a live assistant session.
- [ ] P3: Complete detached completion and live scientific/Benchling integration.
  - [x] CLI release manifests, isolated public-wheel resolution and hash-verified Modal image builds.
  - [x] Network-blocked direct actions with limits, confirmed cleanup, local durable state and event deduplication.
  - [x] Live counter and NumPy execution proofs across separate sandboxes, including event replay.
  - [x] Local operator cancellation/reconciliation, late-result fencing and audit history.
  - [x] Local detached dispatch, ordered Canvas outbox, crash/replay and saved-output retry checks.
  - [x] Live Benchling button-to-Modal-to-Canvas counter completion, worker restart and browser reload.
  - [x] Narrow local scientific connection broker/CLI with explicit app-level grants, durable receipts and uncertain-write recovery (ADR 012).
  - [x] Live app-authenticated scientific broker read/compute/write and restart/replay proof on synthetic records.
  - [x] Declarative scientific reads/state-to-field assignments connected to Modal, CLI and detached Canvas dispatch; direct live Modal-to-Benchling proof.
  - [x] Live signed Canvas-to-Modal scientific read/write/completion, worker restart and browser reload on synthetic Optical Density records.
  - [ ] Hosted storage/queues.
  - [x] Connect release execution to verified Benchling ingress and prove the narrow scientific workflow end to end on sandbox records.
- [ ] P4: Managed organizations, hosted persistence/queues, secret controls, remote MCP authorization and tenant-isolation/restore evidence.
  - [x] Initialize the private sibling local repository and initial membership/workspace boundary.
  - [x] Supabase provider decision and initial private verified-token/read-only organization API with Postgres fixtures.
  - [x] Cloud browser/session, organization selection, Postgres drafts/private source adapters and SDK/browser fixture acceptance (ADR 016).
  - [x] Live restricted database/Auth/Storage authoring acceptance with two approved synthetic organizations, restart, refresh/logout and foreign-route denial.
  - [x] Live membership revocation/restoration with the existing signed-in session; draft and immutable source remain intact.
  - [ ] Public hosting, orchestration and full isolation/restore gates.
- [ ] P5: Control panel and complete customer journey.
  - [x] First local workflow workspace, editing/validation/static preview, publication/history and read-only operations (ADR 014).
  - [x] Browser acceptance and regression checks for C1 (136 public tests and real UI authoring flow).
  - [ ] Isolated test/build operations, deployment activation and connection management; hosted account experience.
- [ ] P6: Concurrency-safe usage allowances, optional minute packs and three paid pilots with support/cost/renewal measurements.
- [ ] P7: Expand environments, templates and distribution only after pilot evidence.

Detailed deliverables, dependencies, acceptance tests and stop/continue criteria are in the build plan. This checklist does not assert that any future capability is implemented.

## Historical milestones

## M0 — Verify a real integration

- [x] Add a V3 beta lifecycle adapter and CLI for inspection and metadata-only definition/version writes, with synthetic HTTP integration tests.
- [x] Verify development-tenant definition creation/version updates and read-back with delegated user credentials; record the top-level listing 404 and installed-app discovery workaround. See benchling-lifecycle.md.

- [ ] Locate legacy canvas-builder and record reusable fixtures, lifecycle handling, rendering details, and licensing.
- [ ] Verify current Benchling app installation, permissions, webhook authentication, acknowledgement deadlines, retries, input retrieval, and Canvas update behavior.
- [ ] Record Modal endpoint behavior, execution boundary, secret scope, persistent storage options, and deployment permissions from official documentation.
- [ ] Deploy a minimal text/button Canvas workflow; capture sanitized event fixtures.
- [ ] Prove an interaction causes an authenticated Canvas update; deliberately replay an event and record behavior.

Exit: a reproducible live example, sanitized fixtures, setup instructions, and a short findings report. Local simulations alone do not pass this gate.

## M1 — Define the authoring contract

- [x] Write one declarative hello example and one plate-analysis example.
- [ ] Define stable IDs, component/action bindings, context, update result, secret declarations, and schema version.
- [x] Implement structure validation without importing customer code.
- [x] Test invalid bindings, duplicate IDs, and unsupported schema versions.

Exit: one application definition feeds the local and Benchling renderers without separate authoring formats.

## M2 — Local authoring loop

- [x] Demonstrate a shared-feature launcher with two projects, pinned per-Canvas bindings, restart recovery and installation/user authorization checks.
- [x] Complete the shared-launcher live Canvas test: two workflows through one installed feature, seven signed deliveries, reload and receiver restart.

- [x] Implement init/check/dev and a small supported component set.
- [x] Simulate normalized interactions and show readable action errors (durable job lifecycle remains pending).
- [x] Add authoring instructions using implemented public APIs; live compatibility remains pending.
- [x] Initialize this checkout with uv, lock dependencies, verify CLI packaging, and configure CI.
- [x] Add ephemeral background jobs with completion, failure, timeout, and submission deduplication.
- [x] Add single-owner SQLite development persistence, atomic event/job checkpoints, and explicit interrupted-job recovery after a crash.
- [x] Verify and normalize Benchling Canvas events with synthetic cryptographic fixtures and trusted installation scoping.
- [x] Add a local durable inbox, lease recovery, loopback receiver, Canvas GET/PATCH client, app token caching, and full pipeline tests against fake HTTP services.
- [ ] Exercise the loop with an AI-generated app and record corrections.

Exit: a fresh project can be authored and debugged locally without Benchling credentials.

## Independent workflow publication — local milestone

- [x] Give example projects their own declaration, Python actions and dependency metadata.
- [x] Add SQLite workflow identities, published revisions and installation-scoped deployments behind a storage interface.
- [x] Publish statically validated immutable source artifacts and deploy from the CLI.
- [x] Make a third workflow available to the running router without backend changes or restart.
- [x] Prove old/new Python behavior remains pinned per Canvas, including signed synthetic ingress and restart recovery.
- [ ] Repeat the third-workflow publication/update proof against live Benchling; local tests do not establish this.

Next under the forward plan: shared services and draft lifecycle, API/MCP, then isolated dependency builds/execution and persistent receiver/worker hosting. The operational panel follows those boundaries; a visual editor remains deferred. See [workflow publication](workflow-publication.md).

## M3 — Self-hosted release

- [ ] Implement Modal packaging/deployment and explicit installation instructions.
- [ ] Implement durable state, duplicate handling, job recovery, logs, and execution limits.
- [ ] Pin reproducible deployment artifacts and verify redeployment.
- [ ] Run the plate-analysis flow end to end, including failed and repeated submissions.

Exit: a fresh checkout runs on user-owned infrastructure without Cloud.

## M4 — Managed pilot

- [ ] Implement the smallest authenticated control plane: installation, deployment, secrets, version records, and logs.
- [ ] Prove tenant isolation and failure recovery before onboarding a second tenant.
- [ ] Set pilot usage caps and collect actual compute/support cost.
- [ ] Onboard two scientists; collect workflow and willingness-to-pay evidence.

Exit: the public example runs unchanged under the managed runtime and users complete it without operating Modal.

## M5 — Visual editor

- [ ] Add component tree and properties editing over the canonical document.
- [ ] Preserve action code and unsupported extension data; detect conflicting edits.
- [ ] Validate saved output through the existing check command.

Exit: alternating AI and visual edits retains one valid source of truth.

## 2026-10-25 — Projects, Git and application designer

The user accepted Git-backed projects, folder organization, multi-page apps, reusable flow graphs and GUI/MCP authoring over one source model, and removed backward compatibility as a requirement. [ADR 017](decisions/017-projects-git-application-flows.md) supersedes earlier visual-editor deferrals for this bounded scope. Implemented local project/folder CRUD and assignment, operator-linked exact-commit Git import/diff/sync with conflict checks, patch export, CI publication/provenance, schema-2 pages/branches/subflows, persisted release page/inputs, pure navigation without compute, and visual page/graph editing. New starters use schema 2.

The synthetic Lab tools app demonstrates Fill Plate and Hitpick sharing a subflow. Existing release/installation isolation, cancellation/replay and source-vs-deployment boundaries remain. The local services expose the same operations through CLI/HTTP/MCP and the panel. Managed project storage, remote Git-provider authentication/webhooks, automatic PR creation and live multi-page Benchling/Modal acceptance remain open; browser build/deployment and hosted operations gates above are unchanged.

## 2026-10-25 — One application per project; tags replace folders

[ADR 018](decisions/018-application-projects-and-tags.md) supersedes the grouping model above. Projects now are application drafts, with source, pages/flows/actions, Git and release history on one identity. Removed the separate Workflows navigation, folder controls and assignment operations. Flat tags use the same versioned writes as source across local panel/HTTP/MCP/CLI; filtering/grouping views remain deferred. Managed transports must enable tags explicitly.

## 2026-10-26 — Local Build & Test delivered

Durable pinned builds, synthetic interaction fixtures, request/event allowances, history, errors/logs, cancellation and conservative restart recovery are available from the project UI. 174 public tests and browser-to-Modal build/test/failure/restart acceptance pass. See [usage](build-test.md), [ADR 019](decisions/019-browser-builds-and-fixture-tests.md) and the delivery log. Deployment/rollback, hosted adapters and remote MCP remain pending.


## 2026-10-26 — Local deployment/rollback delivered

Project UI activation, disable and rollback of tested releases, operator targets/access ceilings, dynamic project catalog, atomic release pins, audit/recovery and durable invocation reservations are implemented. Live development Benchling/Modal multi-page upgrade/rollback/restart/disable acceptance and 189 public tests pass. The temporary route was restored and test deployment disabled. Guided connection/secret setup, independent customer installation and hosted operations remain pending; see [ADR 020](decisions/020-release-deployment-controls.md).

## Connection and CI follow-through (2026-10-28)

- [x] Guided local Benchling setup, encrypted credentials/rotation and distinct access/webhook/process diagnostics.
- [x] Public signed ingress with per-target durable queues and a supervised single-host runtime.
- [x] Reviewable systemd/Caddy stable-HTTPS package; operator panel remains private.
- [x] Exact-commit CI through durable build/test/activation receipts, plus CLI/API rollback.
- [ ] Deploy the permanent host and verify TLS renewal, reboot, failure recovery and backup restore there.
- [ ] Complete a fresh user/tenant installation → build/test/deploy → real Canvas without private scripts or database edits.

See [ADR 021](decisions/021-connections-and-self-hosted-operation.md). The implementation is self-hosted; managed multi-organization connection provisioning remains separate.

## Personal Fly deployment (2026-10-28)

- [x] Create and deploy the new app in `personal`, independently of UniteLabs applications.
- [x] Add authenticated HTTPS browser access, persistent encrypted volume and always-running supervision.
- [x] Verify live access controls, static authoring and exact source persistence across deploy and Machine restart.
- [x] Configure personal Modal credentials and cumulative allowances; verify a hosted build, two stateful isolated actions, idempotent receipt replay and restart persistence.
- [ ] Configure the Benchling installation, then complete real Canvas acceptance.
- [ ] Verify full backup restore and certificate renewal operationally.

See [ADR 022](decisions/022-personal-fly-workspace.md) and [Fly hosting](fly-hosting.md).

## Local onboarding revision (2026-10-31)

The personal Fly deployment is paused at the user’s request, with the volume retained and autostart disabled. Local development uses an inspection-disabled ngrok tunnel to the receiver and a private loopback panel. Initial Benchling setup asks for name, URL and app credentials; generated IDs, read-only app discovery and a fixed-key signed first delivery handle installation identity. Optional access and explained action limits move to later settings. See [ADR 023](decisions/023-local-development-and-simple-connections.md). Fresh live Canvas acceptance remains open.

Local follow-up acceptance passed on 2026-10-31: the existing development installation completed guided connection setup, signed Canvas delivery, a successful starter build/fixture test, panel activation and six live Canvas actions. Regression passes 221 tests. Independent customer installation and managed sign-in/organization onboarding remain open; see ADR 023 for the bounded evidence.
