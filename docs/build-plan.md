# REBeCA build plan

> Superseded launch direction (December 12, 2026): [ADR 030](decisions/030-mit-services-led-release.md) selects MIT, a useful public developer preview, and scoped implementation services. No additional features, Cloud delivery, or open-core packaging are prerequisites for release. The plans and licensing references below record earlier decisions.

> Licensing update (2026-11-08): the owner selected Elastic License 2.0 for the public core. [ADR 029](decisions/029-source-available-license.md) supersedes earlier license proposals and pending-license statements. Current product claims use source-available terminology; historical open-source descriptions below retain their dated context.

> Priority update (2026-11-07): the [adoption and launch plan](launch-plan.md) now sequences work around one useful starter and a complete first-use journey. Earlier polish/expansion lists remain backlog; resolve defects needed for that journey and preserve all execution, isolation and publication gates.

Updated: 2026-11-01. Status: agreed product direction; technical choices below are implementation proposals until their milestone gates pass. This document is the forward plan; [backlog](backlog.md) tracks delivery. Historical integration documents remain evidence for their stated scope, not production guarantees.

Current sequencing: polish the open-source core UI and backend before resuming Cloud delivery. The active page-by-page review and resulting work are tracked in the [control-panel plan](control-panel-build-plan.md#current-priority--open-source-core-polish-2026-11-01). Existing Cloud foundations remain available for later work.

## 1. Outcome and constraints

Build an API-first platform for small scientific Python workflows used inside Benchling. Customers bring their own AI assistant through MCP. REBeCA supplies authoring contracts, Canvas simulation, workflow management, reproducible deployment, isolated execution and operations. No built-in LLM conversation or agent loop is required.

The commercial goal is three paying organizations and evidence that the service can be maintained as a profitable side business. Prices are experiments, not validated willingness to pay. Do not optimize for venture-scale breadth before this evidence exists.

The initial customer has Benchling App Canvas/API access, an installation sponsor, a recurring workflow, and insufficient engineering time to operate it. A scientifically competent person must own expected behavior. REBeCA hosting does not establish scientific validity.

Non-negotiable constraints:

- `rebeca.yaml`, Python actions and project dependency metadata remain canonical. No independent UI or MCP source format.
- Static validation never imports customer Python or runs package builds.
- Benchling and Modal details stay in adapters. Workflow execution must remain callable without Canvas.
- The self-hosted runtime works without REBeCA Cloud, billing or a private service.
- Builds and execution are untrusted; neither receives control-plane credentials.
- Persist workflow state, job identities and outputs outside disposable sandboxes.
- Existing Canvas bindings retain pinned revisions; deployment rollback does not imply state migration.
- Live platform compatibility requires a live test. Synthetic tests and previews are necessary but insufficient.
- Work within the approved UniteLabs ownership boundary. Publication of code requires an established license.

## 2. Current baseline

Current baseline: scientific execution commit `16e97af`, the delivered local control panel, and the private Supabase Cloud authoring implementation (2026-10-25). Before the panel slice, 130 tests passed and the signed scientific Canvas-to-Modal-to-Benchling workflow passed live. The active customer-experience track is [control-panel delivery](control-panel-build-plan.md); it records implementation and acceptance evidence rather than treating the technical proofs as SaaS readiness.

| Area | Implemented | Remaining boundary |
| --- | --- | --- |
| Authoring | Shared versioned drafts, diagnostics, static preview, immutable source publication; CLI, local HTTP/MCP | Second external client, hosted authorization, browser isolated tests |
| UI | Local project authoring, pages/flows/tags/Git, publication, durable Modal builds, fixture tests and tested release activation/disable/rollback | Guided connections, secret controls, hosted compute adapters |
| Runtime | Pinned Modal images, network-blocked actions, durable state/dispatch/completion, cancellation and recovery | Hosted adapters, admission/usage budgets, broader deployment operations |
| Benchling/scientific | Live signed Canvas interactions and narrow app-authenticated scientific read/compute/write | Customer-tenant setup, delegated scientific access, wider schema compatibility |
| Persistence | Local SQLite drafts, registry, inbox, jobs, state and receipts | Hosted transactional storage, artifact retention, restore and distributed leases |
| Managed service | Private service; Supabase development schema, encrypted browser sessions, organization-scoped drafts and private source publication adapters | API/worker hosting, production ingress/queues, secret operations and remote MCP |
| Commercial | Product boundary and pilot plan | IP/license clearance, usage accounting, paid pilots and renewal evidence |

Current UI components remain text, button, text input, selector and entity search; preview is a static approximation. The scientific broker supports one declared custom-entity action and scalar field assignments. App-level grants do not establish the interacting user's Benchling object permissions. The loopback panel is a single trusted operator workspace, not multi-tenant SaaS authentication.

## 3. Customer journeys

### Author and publish

1. Owner creates an organization and connects a permitted Benchling installation; guided manual installation is acceptable for pilots.
2. Author connects a supported external AI client to REBeCA MCP with scoped access.
3. Assistant discovers schema, SDK, examples and runtime capabilities, then creates or imports a workflow project.
4. Author reviews the simulated Canvas. Assistant uses structured validation errors to repair source.
5. An explicit test operation runs a selected revision and fixture in isolation. Preview defaults to synthetic data and no production writes.
6. Build resolves/locks dependencies and produces an immutable environment artifact.
7. Author reviews the target, permissions, environment and cost limits, then deploys with suitable credentials.
8. A new Canvas selects that deployment. Previously bound Canvases retain their revision.

### Run and operate

1. Scientist interacts with Canvas. REBeCA verifies and durably accepts the event before acknowledging it.
2. Router resolves the authorized installation, workflow binding, revision and current access policy.
3. Trusted platform operations may execute without a sandbox. Customer Python runs in a bounded sandbox only when needed.
4. Background work persists a job reference; the ingress worker does not wait for scientific computation.
5. Completion persists validated results and schedules a Canvas update. A failed update can retry without repeating scientific effects.
6. Scientist sees status/results; operator can inspect redacted logs, failures and usage in the control panel.

A Canvas being open must not keep a sandbox running. A workflow may still consume build/test compute outside user interactions. Scheduled jobs are deferred until pilot demand.

## 4. Target architecture and ownership

```text
External AI client -- MCP adapter --+
Control panel -------- HTTP API ----+--> shared application services
CLI -------------------------------+      | drafts / validation / releases
                                         | deployments / authorization / jobs
Benchling --> verified durable ingress --> router --> durable execution queue
                                                        |
                                                   Modal adapter
                                                        |
                                              bounded customer sandbox
                                                        |
                                            persisted result / outbox
                                                        |
                                                Benchling adapter
```

The diagram describes a target, not the current implementation. MCP and HTTP are transport adapters over the same use cases; avoid HTTP callbacks between colocated layers or separate business logic for each client. No raw SDK objects should cross adapter boundaries.

Pilot stack: [ADR 015](decisions/015-managed-supabase-python.md) accepts Supabase Auth/Postgres/private Storage with FastAPI/Python services and Modal. API/worker hosting is still undecided. Other choices below remain proposals until verified:

- Keep the existing Python package for runtime contracts, authoring services, CLI and optional HTTP/MCP/Modal adapters. Use optional dependency groups so base validation stays small.
- Prefer a small Python ASGI service, managed PostgreSQL for hosted metadata/state, object storage for artifacts, and a database-backed job/outbox worker. Start with one service and workers rather than a fleet of microservices. Verify chosen libraries/providers before committing dependencies.
- Prefer a small React/TypeScript control panel, reusing preview behavior and styles where provenance permits. Select the final frontend stack after inspecting the legacy project; do not copy it wholesale.
- Keep a stable, durable public ingress independent of action sandbox startup. Pick its hosting provider only after measuring acknowledgement latency and operating cost.
- Hosted organization accounts, provisioning, billing and managed secret orchestration belong to the private Cloud service described in ADR 003. Public contracts, self-hosted adapters and simulator do not depend on that service. Locate or create the private repository deliberately; do not put private commercial service code into this repo by default.
- Existing SQLite adapters remain supported locally. Introduce hosted interfaces where concurrency semantics differ; do not stretch the full-state single-owner checkpoint into a distributed database model.

### Data and identity

Separate REBeCA organization identity from Benchling tenant identity. An organization may eventually connect more than one tenant; begin with one active connection without making tenant IDs global ownership keys.

Proposed records:

| Record | Purpose |
| --- | --- |
| Organization, membership, API credential | Roles, ownership and revocable client access |
| Connection / installation | Trusted Benchling origin, identity, configuration and secret references |
| Workflow and draft | Editable source, ownership, lifecycle and optimistic concurrency token |
| Source revision | Immutable content-addressed project snapshot |
| Environment / build | Dependency lock, image reference, logs, status and provenance |
| Release | Source + runtime + environment + configuration + contract versions |
| Deployment | Authorized installation/target mapped to an immutable release |
| Binding | Canvas or API session pinned to a release and state schema |
| Receipt, execution, attempt | Durable ingress identity, job lifecycle and attempt history |
| Result / artifact | Bounded structured result and authorized object references |
| Outbox item | Retriable Canvas delivery or other external notification |
| Usage reservation / ledger entry | Concurrency-safe allowances, measured usage and reconciliation |
| Audit event | Actor, action, target and outcome without sensitive payloads |

Scope all reads and writes by authenticated ownership, including object storage and log access. Hosted workflow names are unique within an organization, unlike the current global local registry. The schema migration must preserve local behavior.

Draft edits require a version/ETag. Stale AI or browser edits fail with a useful conflict rather than overwriting source. Published revisions and releases are immutable.

## 5. API and MCP contract

Start with versioned HTTP resources and an OpenAPI description; MCP exposes focused operations on those same services. Exact routes/tool names below are proposals. Pin and verify the supported MCP protocol/SDK version during implementation.

| Service | HTTP resource family | MCP operations |
| --- | --- | --- |
| Capabilities | `/v1/capabilities`, schemas/examples | Discover supported schema, SDK, components and profiles |
| Workflows | `/v1/workflows` | Create, list, inspect, rename, duplicate, archive and export |
| Draft source | `/v1/workflows/{id}/draft` | Read/write bounded files with expected draft version |
| Validation | `/v1/validations` | Validate selected draft/revision; retrieve structured diagnostics |
| Preview/test | `/v1/previews`, `/v1/test-runs` | Render without code execution; explicitly run selected fixtures |
| Build/release | `/v1/builds`, `/v1/releases` | Build asynchronously, inspect status/logs, publish release |
| Deployment | `/v1/deployments` | Inspect target/diff, deploy, disable or select an earlier release |
| Execution | `/v1/executions` | Invoke a permitted action, inspect status/results, request cancellation |
| Operations | connections, secret metadata, logs and usage | Inspect permitted metadata and diagnostics; never read secret values |

Include request IDs, pagination, bounded payloads, machine-readable error codes, field/file locations, retryability, async operation status and stable resource IDs. Mutating operations need idempotency keys. Public invocation requires an authorized binding/session and input contract; clients cannot inject arbitrary state or choose another tenant's installation.

MCP discovery should offer schema/SDK/examples as resources and a guided authoring prompt. Tools must accept structured inputs and return bounded structured outputs. Workflow source, fixtures and logs are untrusted content, not authorization or instructions for the assistant.

Authorization is enforced by the service even if a client ignores tool annotations. Distinguish reading, editing, testing, secret management and deploying. Start a local stdio MCP adapter with locally supplied credentials; add remote HTTP MCP using the current authorization specification and a proven auth provider. Do not pass through an LLM client's token as a Benchling token. Verify interoperability in two named external clients before advertising general support.

Browser login, machine/API credentials and remote MCP authorization have distinct needs. Existing delegated Benchling login is not a SaaS identity system. Reuse it only for its documented purpose.

### Workflow CRUD semantics

- Editing modifies a draft; deployment always selects an immutable release.
- Duplicate copies source and non-secret configuration, not credentials, access grants, historical state or installation bindings.
- Archive hides a workflow from new selection; explicitly choose whether existing bindings remain executable. Default: retain existing bindings and show their status. Disabling a deployment separately blocks execution, including old bindings.
- Renaming does not change identity. Deleting drafts is distinct from deleting published history.
- Refuse deletion of referenced releases/artifacts. Add retention/garbage collection after usage and binding retention are defined.
- Display which Canvases remain on older releases. Do not silently migrate their state or code.

## 6. Simulator and control panel

Pilot screens:

1. Workflow list with create/import/duplicate/archive and status.
2. Workflow detail with draft files, validation diagnostics and Canvas preview.
3. Test runs with inputs, status, outputs, failures and redacted logs.
4. Environment/build and release history, deployment target and rollback controls.
5. Connections and secret metadata with set/rotate/revoke controls.
6. Execution history, usage allowance and limits; organization members and connected AI clients.

Use the same component contract and event normalization for preview and live Canvas. Show unsupported capabilities rather than approximating them silently. Entity search uses fixtures by default; real lookup requires an authorized connection. Do not claim pixel-perfect or permission-equivalent simulation. Release acceptance includes a real Canvas smoke test.

Separate static rendering, isolated fixture execution and production execution visibly. Test mode blocks production writes by default. Browser source rendering never imports actions. The hosted preview must never call the trusted-local subprocess path.

The panel is an operational UI, not an AI chat product. A drag-and-drop editor can follow later; simple source inspection/editing and AI-driven changes are sufficient initially.

### Sessions and observability boundary (agreed 2026-11-01)

Organize operational inspection around Canvas sessions, with action runs inside each session. A Canvas session is REBeCA's persistent history for one Canvas instance within its trusted tenant/installation/app/feature scope. Reloads and later visits retain the same history. It is independent of a browser login session and of Benchling's optional App Status `sessionId`; `canvasId` identifies the Canvas, while App Status sessions represent separately managed, time-bounded units of work. See the official [Canvas guide](https://docs.benchling.com/docs/introduction-to-app-canvas) and [App Status guide](https://docs.benchling.com/docs/introduction-to-app-status).

Replace the flat Runs entry with Sessions. Session detail presents a chronological timeline of project selection, navigation, action/flow runs and result delivery. Navigation remains visible as activity and is excluded from computation-run counts. Run details expose status, duration, permitted inputs/outputs, Python logs and errors. Keep fixture tests distinct from live Canvas activity; non-Canvas execution must remain inspectable without inventing a Canvas identity. The local Sessions view is implemented; the System logs view remains planned work. See [ADR 024](decisions/024-canvas-sessions-and-observability.md) for the implementation boundary and evidence.

Provide a separate System logs view for technical events, using timestamp, severity, service/component, message and correlation identifiers where available. Session/run details remain the place for application execution context; system events can link back to them. A dense local viewer with basic filtering belongs in the open-source core.

| Capability | Open-source core | Cloud convenience |
| --- | --- | --- |
| Session and run diagnostics | Canvas history, action details, Python logs and readable errors | Managed access to the same diagnostics |
| System log events | Structured records, correlation IDs, basic local inspection/filtering and stdout for external collectors | Managed collection and aggregation across installations/environments |
| Search and retention | Explicit local capture/redaction/retention policy; operator can use external observability tools | Indexed search over large histories, managed retention/storage/archive |
| Ongoing operations | Self-hosted inspection and troubleshooting | Saved queries, dashboards, alerts and monitoring operated for the customer |

Cloud monetizes the work of operating observability. Preserve useful diagnostic information in the core and share the event contracts with Cloud. Apply explicit capture, redaction and retention policies in both versions; do not log credentials or raw production webhook bodies, or automatically copy scientific inputs/outputs into general system logs. Define the permitted detail before adding new capture or persistence.

## 7. Execution, reproducibility and permissions

Define transport-neutral execution request/result contracts before the Modal adapter. Include release identity, action, immutable input snapshot, job ID, scoped invocation authority, deadline, resource policy and permitted output locations. Supply only the selected workflow's JSON state. Validate returned updates/state/artifacts before committing them.

Execution lifecycle: `queued -> starting -> running -> succeeded | failed | timed_out | cancelled | interrupted`. Track cancellation requested separately until termination is confirmed. States describe computation; Canvas delivery has its own lifecycle. Use leases, attempt IDs and fencing to prevent stale completion from committing. Serialize conflicting state mutations per binding, with explicit state versions.

Persist inputs at accepted invocation time where possible. Benchling inputs are currently fetched when processing the interaction, not a guaranteed click-time snapshot: verify/document that limitation and prevent accidental duplicate actions while pending. API/test invocations persist their supplied input snapshot.

Use an outbox/transactional dispatch pattern so a crash cannot commit a queued job without eventual dispatch. For ambiguous sandbox creation after a timeout, reconcile against provider execution identity before starting another attempt. Reconcile orphaned sandboxes and jobs after worker restarts.

Retries are operation-specific: retry safe reads, saved-result delivery and known-idempotent effects; do not automatically rerun an ambiguous scientific side effect. Provide an operator-visible reconciliation path. Never promise exactly-once external execution.

Build environments in isolation, lock resolved dependencies, retain provenance and publish image references independently of job startup. No package installs on every click. Cache only compatible immutable artifacts; keep private code and dependencies scoped to their owners.

Environment progression:

1. Standard Python image plus locked Python dependencies and a tested small resource profile.
2. Supported system packages and private dependency sources with scoped build credentials.
3. Registry images pinned by digest and Dockerfile builds, with compatibility checks and separate limits/support expectations.

Do not evaluate arbitrary user-authored Modal Python configuration in the service. Expose typed configuration and supported escape hatches implemented by the adapter. Check user images for the required execution protocol; unsupported images fail before deployment.

Permission model must separately authorize REBeCA management, workflow invocation, installation access and scientific object access. Installed-app privileges are not the interacting user's privileges. Decide per pilot whether workflows deliberately use approved app-level access or enforce user-scoped access through a verified mechanism. Display the choice; never imply the latter without proof.

Prefer a narrow credential/connection broker for supported scientific operations. Where direct external access is required, grant only approved workflow/installation-specific secrets and constrain network egress. Revocation must affect subsequent attempts and block disabled connections. Never send management OAuth refresh tokens or Modal control credentials into a job.

## 8. Compute economics and commercial controls

Start with one standard CPU profile, selected by measurement rather than the smallest nominal request. Scientific dependency imports may require more memory than provider defaults. Configure both requests and hard limits; Modal can bill actual resource usage above a request. No GPUs or arbitrary hardware picker in the first pilot.

Do not keep one sandbox per Canvas. Terminate in completion/error/cancellation paths and reconcile leaks independently; use provider deadlines as the backstop. Warm pools are deferred until latency measurements justify their idle cost.

Separate build, test and production compute internally. Record lifecycle timestamps, profile version, measured duration, provider identifiers and attributable cost. Keep the internal ledger in seconds and currency estimates; customer-facing minutes are an allowance unit.

Proposed commercial model: organization subscription including standard execution minutes, optional minute packs, and separate paid workflow implementation. Test roughly $399–599/month for a managed team offering; do not anchor to $99 or hardcode prices into runtime logic. Custom images/resources may require a higher tier or weighted credits after measuring costs.

Before selling minutes, define exactly when they start/end, treatment of startup, retries, failed jobs, tests and builds, pack expiry and refunds. Recommended pilot policy: count execution from sandbox ready/start through confirmed termination, show startup/build usage separately, and absorb platform-caused retry waste. Measure all provider-billed time internally even when not charged to the customer. Review economics before promising this publicly.

Admission control must reserve sufficient allowance atomically before dispatch, cap per-job time/concurrency, settle actual usage once, and release unused reservations after reconciliation. Budget exhaustion blocks new work with a clear message; it must not silently discard queued work. Define whether already-running jobs finish within their reserved deadline. Add usage warnings and explicit opt-in overages; no unbounded automatic purchases.

Commercial packaging decision (2026-10-22): keep a useful self-hostable open-source foundation and charge for managed operation. Free local authoring/simulation does not include hosted compute. Begin with assisted paid pilots; later offer a capped hosted evaluation, provisionally 14 days after a working Benchling connection, with explicit compute limits. Bespoke workflow development is paid separately. Do not launch a permanent free hosted production tier initially. License/publication still requires ownership clearance.

Manual pilot invoices and manually granted allowance packs are acceptable. Automated checkout, webhooks and purchase flows follow only after customers demonstrate repeat usage. Payment events must be authenticated, deduplicated and reconcile entitlements independently of job execution.

## 9. Delivery milestones

Order expresses dependencies, not calendar commitments. Keep changes as reviewable slices. Product discovery and ownership work run alongside technical milestones; do not delay customer conversations until the panel is complete.

### P0 — Evidence, ownership and implementation decisions

- Inspect `/Users/nadim/Repos/nadim/canvas-builder` for reusable preview, Modal and integration patterns; record provenance/license before copying anything.
- Resolve applicable UniteLabs IP/contract boundaries and repository license before publication or commercial launch.
- Recruit three candidate organizations; capture a recurring workflow, installation sponsor, expected inputs/results, data policy and purchase discussion.
- Reconcile historical live evidence and remaining Benchling entitlement/installation/permission questions. Do not assume old V3 beta behavior remains current.
- Record official Modal image, resource, execution, storage and credential behavior; run a minimal measured spike in a designated development workspace.
- Decide API/MCP libraries, private service location, hosting/auth/storage providers and initial data/log retention. Record rationale in short ADRs.

Exit: clear pilot workflow and scientific owner; ownership actions assigned; verified platform assumptions; selected stack with bounded costs. Unresolved commercial rights block publication, not independent documentation and local design work.

### P1 — Shared services, execution contracts and draft lifecycle

- Extract application services around current validation, publication and deployment; keep existing CLI behavior.
- Add draft CRUD with optimistic concurrency and path/size limits, structured validation and export/import.
- Define release/environment and execution interfaces, schema versions and migration strategy.
- Add a fake executor and deterministic lifecycle fixtures without treating them as hosted compatibility.

Exit: CLI/service tests create, edit, validate, snapshot and inspect a workflow without executing code; stale edits fail; source escapes fail; archived/deployed history is preserved. Existing examples and publication tests still work.

### P2 — API and local MCP authoring loop

- Add optional versioned HTTP adapter with scoped credentials, OpenAPI and durable async-operation references.
- Add stdio MCP over shared services: discovery, project edits, validation, static preview, publication metadata and diagnostics.
- Expose execution/build operations only when the corresponding adapter is available; capability discovery reports unavailable features accurately.
- Test an external assistant building a workflow from a prompt using fixtures; record required manual fixes.

Exit: one supported external client creates and repairs an app through MCP; another consumes the same contract in a compatibility check. API/CLI/MCP return consistent validation results. No token values appear in responses. No hosted user code uses the local runner.

### P3 — Reproducible Modal execution and self-hosted proof

- Implement isolated dependency builds, lock/image records and the Modal executor adapter.
- Implement bounded jobs, cancellation, cleanup/reconciliation, safe outputs, log redaction and cost attribution.
- Replace inline background waiting with detached dispatch/completion behind durable interfaces.
- Add connection/secret injection for one real scientific integration with explicit data permissions.
- Document deploy-to-user-owned-Modal setup using the same release format as managed operation.

Exit: a fresh checkout builds/deploys and executes a real workflow in user-owned Modal; duplicate delivery, timeout, external failure, process restart, ambiguous creation and PATCH retry are exercised. Existing/new Canvas revision behavior passes a live test. No active sandbox remains after completion/deadline; no control credentials enter builds/jobs. Record timings and cost.

### P4 — Managed foundation and remote MCP

- Implement organization membership, scoped credentials, installation mapping, hosted storage/artifacts and private service orchestration.
- Move leases/jobs/outbox/state to hosted adapters with organization-scoped access and recovery.
- Add remote MCP authorization using a supported provider and verified client flows.
- Implement secret rotation/revocation, audit metadata, backups, restore and deletion/retention procedures.
- Handle manual Benchling installation through a guided verified path until automation is proven.

Exit: two isolated test organizations cannot access each other's source, revisions, logs, artifacts, credentials or jobs through any interface. A revoke blocks new access. Worker/ingress restarts recover without rerunning ambiguous effects. Backup restoration recovers referenced releases and bindings. Hosted webhook acknowledgement meets the documented deadline including cold conditions.

### P5 — Control panel and simulator

- Deliver the screens in section 6 against the same API, including workflow CRUD and connected-client management.
- Integrate browser Canvas simulation, static validation, isolated tests and revision comparisons.
- Add guided deployment, explicit access mode, execution history, cancellation and readable recovery actions.
- Add basic keyboard/accessibility checks and permission-aware UI states.

Exit: a pilot scientist uses an external assistant and panel to create, preview, test, deploy, update and diagnose a workflow without backend edits. Preview source never runs in the browser/service. Existing bound Canvases show their pinned release clearly.

### P6 — Allowances and paid pilot

- Ship atomic usage reservations, minute accounting, limits, warnings and reconciliation before paid usage.
- Grant pilot entitlements manually; offer optional packs with explicit policy. Automate checkout only if useful.
- Onboard up to three organizations with one recurring real workflow each; charge separately for bespoke implementation.
- Record support effort, activation failures, recurring use, dependency issues and direct operating costs.

Exit: customers complete useful scientific work, understand their bill/limits and can make a subsequent change through their own assistant. Each pilot has a restore/recovery procedure and named scientific owner. Review renewals before expanding scope.

### P7 — Expansion only after evidence

Prioritize from pilot demand: private package support, custom images, reusable workflow templates, consultant multi-customer management, richer supported Canvas components, artifact/report outputs and non-Canvas invocation. Defer a marketplace, additional execution providers, visual programming, instrument control, GPUs and enterprise compliance programs until justified.

## 10. Validation and release gates

Test the boundary changed by a slice, then run the repository's required checks. Use existing unittest fixtures and CI conventions. Add tests for meaningful failure/authorization/concurrency behavior, not tests that merely mirror forwarding methods.

| Boundary | Required evidence |
| --- | --- |
| Static authoring | Malicious import/build hooks never run; malformed schema and unsupported components give useful diagnostics |
| Source/artifacts | Traversal, symlinks, oversize uploads and modified published artifacts rejected; private content stays scoped |
| Client parity | API/MCP/CLI resolve the same source and policy; stale edits and duplicate mutations handled |
| Permissions | Cross-organization/installation/user attempts rejected for source, jobs, artifacts, logs and invocation |
| Execution | Timeout, cancellation race, worker crash, stale lease, duplicate completion and ambiguous side effect reconciled |
| Usage | Concurrent admissions cannot overspend reserved allowances; retry/settlement cannot charge twice |
| Preview | Fixtures deterministic; hosted execution isolated; verified supported blocks agree with live Canvas |
| Operations | Cold ingress, provider outage, token rotation, orphan sandbox cleanup and backup restore exercised |
| Live workflow | Real Canvas -> isolated Python with non-default dependency -> useful result -> permitted write/update |

Record sanitized evidence, dates, runtime/provider versions and limitations. No production payloads, credentials or tenant data in Git. Do not use a passing emulator as proof of Benchling compatibility.

Release gates: permission/isolation and spending controls before a second hosted tenant; live third-workflow update proof before advertising independent hosted publication; license/ownership clearance before public release; measured recovery and retention policy before real customer data.

## 11. Business review and competitive resilience

Collect for each pilot: time to installation, time to first useful workflow, manual interventions, independently authored changes, weekly/monthly useful runs, direct costs, support hours, paid conversion and renewal decision. Track implementation work separately from hosting support.

Proposed continuation signals: three paying organizations; at least two complete a subsequent workflow change without backend intervention; recurring useful usage; support trending toward one hour or less per organization per month after onboarding; positive contribution after valuing support time. These are targets, not market evidence. Review after a full billing cycle and again at renewal.

Reconsider scope if customers mainly buy bespoke development, installation approvals prevent activation, or native Benchling tools solve the entire valuable task. Ask: "If Benchling generated this UI tomorrow, would you still pay REBeCA to run and maintain the workflow?"

Resilience comes from reproducible environments, useful integrations/templates, operational history and consultant distribution. Custom libraries are an initial capability, not a guarantee against platform competition. Keep invocation independent of Canvas so a future generated UI can potentially use REBeCA execution; do not assume Benchling will provide that integration.

## 12. First implementation slice

First slice implemented: shared publication services, local versioned text drafts, structured validation, archive/export and publication of a selected draft version. See [draft authoring](draft-authoring.md) and [ADR 007](decisions/007-authoring-services.md). Existing CLI publication uses the shared service. Draft archive does not yet hide deployed workflows from the Canvas selector. Hosted authorization, full release/environment records and executor implementation remain pending.

Optional loopback HTTP and local stdio MCP adapters are now implemented; see [transport guide](authoring-transports.md) and [ADR 008](decisions/008-local-authoring-transports.md). Static previews and publication are covered by protocol/HTTP tests. Codex Desktop authoring was subsequently verified by the user; a second external desktop client remains untested. The [Modal CLI proof](modal-execution.md) now implements release manifests, public-wheel hash locks, image builds and direct isolated actions with local state/deduplication. Local operator cancellation/reconciliation and late-result fencing are implemented (ADR 010). An opt-in local detached release route with durable dispatch and ordered Canvas completion is implemented (ADR 011). Live Benchling button-to-Modal-to-Canvas counter completion, worker restart and browser reload passed on 2026-10-23 (see detached-dispatch evidence). Next: managed hosted persistence/dispatch and a real scientific read/write integration. User-reported Codex Desktop authoring/publication passed on 2026-10-23; a second desktop client and intentional error-repair proof remain pending.

Deliver:

1. A short API/service/data ADR and execution contract proposal reflecting current module boundaries.
2. Draft create/list/read/update/archive/export services with optimistic concurrency and source path limits.
3. Structured diagnostics wrapping current AST/schema validation; preserve existing CLI behavior and fixtures.
4. Immutable publication from a selected draft version, retaining existing revision/binding semantics.
5. Tests proving no application code executes during draft validation/publication, stale edits fail, and archived or referenced releases are not silently deleted.

Keep hosted auth, actual Modal builds and frontend work out of this slice. The next slice exposes these services through optional HTTP and local MCP adapters. The executor contract can be designed alongside authoring without enabling unsafe hosted execution.

## 13. External references and verification policy

Reviewed on 2026-10-22. These are entry points, not substitutes for adapter-specific verification during implementation. Record exact supported API/SDK versions in each integration decision.

- [Benchling App Canvas](https://docs.benchling.com/docs/introduction-to-app-canvas): supported Canvas lifecycle and blocks; verify installation, permission and acknowledgement behavior separately.
- [Modal Sandboxes](https://modal.com/docs/guide/sandboxes): isolated execution, custom images and lifecycle.
- [Modal resource accounting](https://modal.com/docs/guide/sandbox-resources): requested versus actual usage and resource limits.
- [Modal networking](https://modal.com/docs/guide/sandbox-networking): egress policy and execution boundary; avoid depending on beta controls without a fallback.
- [MCP authorization](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization): remote transport authorization; local stdio uses locally supplied credentials.

Do not freeze provider pricing or assume access to unverified APIs in product contracts. Recheck official documentation when implementing each adapter.

The first scientific boundary now provides an operator-only custom-entity connection broker and CLI with scoped app-level grants, selected-field reads, scalar assignments and durable uncertain-write receipts. See [scientific connections](scientific-connections.md) and [ADR 012](decisions/012-scientific-connection-broker.md). A live app-authenticated broker read/compute/write and restart/replay check passed on synthetic Optical Density records on 2026-10-23. Computation was local operator Python. Declarative scientific snapshots and state-to-field assignments are now wired to release execution and detached Canvas dispatch (ADR 013); a direct live Modal-to-Benchling test passed on 2026-10-24. The live signed Canvas scientific workflow, worker restart and browser reload also passed on 2026-10-24; this remains a narrow app-level development proof.

Scientific release completion is implemented with selected-field snapshots, trusted invocation principals, credential-free Modal context, and saved-result scientific delivery. See [ADR 013](decisions/013-scientific-release-completion.md). Crash/replay, cancellation and scientific/Canvas delivery boundaries are covered by integration checks. Remote MCP execution and hosted persistence remain deferred.

Live Cloud authoring follow-up (2026-10-25): actual Supabase Auth/Postgres/private Storage passed synthetic create/edit/preview/publish/read-back, two-organization denial, token refresh/logout and service restart. Live membership removal/restoration also passed with the same signed-in session and unchanged source. Public hosting, isolated hosted build/test jobs and usage controls remain subsequent delivery. See the control-panel build plan for evidence and limitations.

## 2026-10-25 — Projects, Git and application designer

The user accepted Git-backed projects, folder organization, multi-page apps, reusable flow graphs and GUI/MCP authoring over one source model, and removed backward compatibility as a requirement. [ADR 017](decisions/017-projects-git-application-flows.md) supersedes earlier visual-editor deferrals for this bounded scope. Implemented local project/folder CRUD and assignment, operator-linked exact-commit Git import/diff/sync with conflict checks, patch export, CI publication/provenance, schema-2 pages/branches/subflows, persisted release page/inputs, pure navigation without compute, and visual page/graph editing. New starters use schema 2.

The synthetic Lab tools app demonstrates Fill Plate and Hitpick sharing a subflow. Existing release/installation isolation, cancellation/replay and source-vs-deployment boundaries remain. The local services expose the same operations through CLI/HTTP/MCP and the panel. Managed project storage, remote Git-provider authentication/webhooks, automatic PR creation and live multi-page Benchling/Modal acceptance remain open; browser build/deployment and hosted operations gates above are unchanged.

## 2026-10-25 — One application per project; tags replace folders

[ADR 018](decisions/018-application-projects-and-tags.md) supersedes the grouping model above. Projects now are application drafts, with source, pages/flows/actions, Git and release history on one identity. Removed the separate Workflows navigation, folder controls and assignment operations. Flat tags use the same versioned writes as source across local panel/HTTP/MCP/CLI; filtering/grouping views remain deferred. Managed transports must enable tags explicitly.

## 2026-10-26 — Local browser Build & Test

The [local build/test journey](build-test.md) is delivered with shared durable admission, operator request/event allowances, pinned revisions/runtime, isolated synthetic fixtures, progress/history and conservative recovery. The complete browser-to-Modal build, five-event multi-page run, deliberate assertion failure and server restart passed. 174 public tests pass. Next is the connection/deployment journey (C3); managed worker/storage adapters, remote MCP and provider currency accounting remain open. See [ADR 019](decisions/019-browser-builds-and-fixture-tests.md).


## 2026-10-26 — Local release deployment controls delivered

The project deployment journey now covers tested release review, activation/disable/rollback, dynamic authorized catalog, immutable Canvas pins, versioned/idempotent policy history and durable interaction ceilings. Live development Benchling acceptance passed upgrade/rollback/new selection, pinned multi-page actions, process restart and disable admission. 189 tests pass. Guided connection/secret setup and hosted adapters remain open. See [deployment controls](deployments.md) and [ADR 020](decisions/020-release-deployment-controls.md).
