# Adoption and launch plan

> Direction update (2026-12-12): publish the existing self-hosted framework as a developer preview and use it to demonstrate implementation expertise. The first public release includes a working example, accurate setup instructions, known limitations, and an implementation-help contact. Managed Cloud, open-core packaging, and additional framework features are deferred until specific customer demand justifies them. Earlier managed-pilot phases below remain historical planning, not launch prerequisites or current service availability. The owner selected MIT for this release; [ADR 030](decisions/030-mit-services-led-release.md) supersedes the earlier licensing and launch decisions.

## Release scope

Ship the current self-hosted runtime, authoring workspace, supported Benchling Canvas adapter, and dilution starter. Describe existing live development-tenant evidence with its limits. Independent customer installation and independent first use remain unverified and are disclosed in the preview.

The release check is a clean source snapshot without credentials or runtime state, verified package contents and notices, documented local setup, existing regression checks, and a working starter. Keep rights and third-party notices intact. Repository publication is separate from changing or deploying any live installation.

## Business hypothesis

The public repository demonstrates the work and gives users a way to try and modify it. Paid work is scoped implementation and handover for a particular laboratory workflow. Maintenance and support responsibilities are agreed per engagement. The contact route is [implementation help](implementation-help.md).

Count concrete workflow inquiries and paid implementations as business evidence. Further framework work needs a reproducible defect, a real user workflow, or an agreed customer deliverable. A new component library, managed hosting product, and another general redesign are outside this release.

## Earlier adoption plan

> Licensing update (2026-11-08): the owner accepted ELv2 for the public core; see [ADR 029](decisions/029-source-available-license.md). This settles the license choice and authorizes adding the license. Repository publication and the remaining launch checks are separate steps. Historical verification entries below retain their original scope.

Accepted direction: 2026-11-07. This is the active prioritization for launch work, ahead of broad page-by-page polish. Existing correctness, authorization and execution boundaries remain required. Fix shared-foundation defects that block the chosen journey; do not require every future panel feature before demonstrating the product.

## Outcome and audiences

A Python-capable scientist or scientific software developer can understand Rebeca, try a useful application, change it, and choose self-hosting or a conversation about managed operation. Colleagues consume the application in Benchling. Managed organizations buy infrastructure ownership and support; bespoke application development is scoped separately. Open adoption, consulting/speaking opportunities and eventual managed revenue are complementary outcomes.

## Phases and exit evidence

| Phase | Work | Exit evidence | Invitation enabled |
| --- | --- | --- | --- |
| 1 — Useful first experience | Working dilution starter, sample data and numerical checks; first-tool guide; prominent starter; outcome-first README | Local example calculates correct results, handles invalid inputs and supports a subsequent edit; static authoring never executes Python | Private demos and feedback |
| 2 — Guided adoption | Reduce first-run decisions; clear saved/tested/deployed status and next steps; easier source import; sample fixtures without JSON authoring; record a short real demonstration | Participant opens the webapp, edits the same project through GUI and LLM, then creates projects through each; verify round-trip source visibility, time and interventions; browser error/empty states reviewed | Credible developer-preview demonstration |
| 3 — Publication and offer | Apply ELv2 (selected); review provenance; publish installable version and matching docs; clarify workload limits; self-host/managed-interest/implementation-help routes; reconcile outdated docs | ELv2 included; provenance reviewed; fresh-checkout install works; every public claim has current evidence; contact route is real | Public source-available preview and managed-pilot recruitment |
| 4 — One managed journey | Complete necessary shared-UI compatibility work; private organization-scoped build/test, connection, deployment and execution; define source ownership, update approval, support and exit process | Same starter and pinned runtime operate for an independent installation; two-org isolation, limits, restart/recovery, retention and backup restoration verified before real customer data | Scoped paid managed pilot |
| 5 — Learn and expand | Follow up usage, independent edits, support effort, costs and renewal; consider notebook runner from observed demand | Useful recurring runs, understandable ownership, viable support burden and renewal evidence | Broader managed availability only when earned |

Phases 2 and 3 can overlap. Recruitment is not an assertion that Cloud execution is available. A manually assisted pilot can precede automated checkout and remote Git integration, but cannot skip operational/data protection gates. Commercial implementation belongs in the private repository; the public runtime remains independent.

The [landing page build brief](landing-page-plan.md) defines the public demo and closed beta request flow for Phase 3.

## First slice — 2026-11-07

- [x] Add a real dilution application with explicit units, correction journey and useful results.
- [x] Supply trusted-local events and isolated-fixture assertions for success, impossible dilution and correction.
- [x] Offer the example as the first browser starter without removing the structural demo.
- [x] Add a no-credentials first-tool guide and accurate workload-fit notes.
- [x] Lead the README with outcomes and paths to adoption; retain technical evidence below.
- [x] Surface sample inputs, expected results and the first suggested edit inside the project workspace.
- [x] Verify that the documented first edit changes the reminder without changing numerical results.
- [x] Fresh visual browser acceptance of the changed create-project flow.
- [x] Record a real Canvas demonstration of this starter; see the [live dilution verification](verification/2026-11-07-live-dilution-canvas.md).
- [ ] Observe an external person completing the first-tool guide and changing one rule.

Verification results are recorded below after checks, with limitations. No source publication, license grant, hosted launch or customer-data execution is implied by this checklist.

## Guided first run — implemented locally

The workspace shows a starter-specific next-step card with sample inputs, expected outputs and the distinction between static preview and running. Isolated tests offer the supplied scenario first and keep fixture JSON as an advanced option. Disabled controls explain how to unblock them. Source publication is available from the build flow, and a source-scoped status strip links to the next review. File/export import avoids JSON authoring. No execution path was added inside preview.

Review this journey in both the local workspace and Cloud's currently supported authoring subset. Cloud must not show execution as available. Preserve version conflicts, source ownership and no-import validation. Existing Canvases keep their pinned release; explain that a new deployment does not silently update their calculations.

## What not to build yet

No notebook engine, generalized script importer, marketplace, additional execution providers, new graph features, advanced observability or automated billing solely for launch. Implement an item when the selected adoption journey or a concrete pilot requires it. A no-Modal production runner is separate from the already available trusted-local demo.

## Decisions and external evidence still needed

- Owner: ELv2 selected and authorized on November 8, 2026. Complete the publication review, including any applicable third-party provenance questions; the license decision alone is not a provenance audit.
- Product: name the supported managed responsibility, source portability and customer-code support boundary before offering a pilot.
- Independent participant: complete first use and a subsequent edit; record blockers rather than coaching invisibly.
- Independent Benchling installation: confirm actual access/permissions and end-to-end use; do not infer customer entitlement from the development tenant.
- Managed operations: establish data/log lifecycle, isolation, spending controls and recoverability before customer workloads.

## Adoption review record

For each observer/pilot record: audience, intended task, installation time, first useful result, manual interventions, independently completed edit, useful repeat runs, support hours, direct costs, and decision to continue. Also track qualified consulting inquiries or speaking opportunities attributable to the project. Stars and page views are supporting signals, not exit criteria.

## Verification — first slice, 2026-11-07

- Four new starter tests passed through the actual trusted-local runner: numerical outputs, invalid/non-finite inputs, no-dilution and small-transfer cases, correction with old-result clearing, and packaged-source parity/no-import authoring.
- Static `check` and the documented CLI simulation passed. All five supplied isolated fixture definitions were accepted by the existing fixture validator; no Modal run was allocated.
- Ruff lint/format and JavaScript syntax passed.
- Full suite: 246 tests attempted, 200 passed, 46 errored. Every error included `Operation not permitted` from the environment's socket restrictions. This is not a full passing regression gate.
- Fresh browser server startup is blocked by the same local binding restriction. Visual acceptance remains open.
- Package build is unverified: the default uv cache is sandbox-inaccessible; a fresh offline cache lacks setuptools. Repeat the package build in an environment with the build dependency available and verify inclusion of `panel_assets/dilution-calculator.json`.
- No live Benchling test, managed execution, public release or independent-user trial was performed. Cloud uses the shared starter reference/assets, but its current authoring subset still needs compatibility acceptance; the shared overview keeps deployment wording disabled for transports without that capability.

Maintainer note: `examples/dilution-calculator` is the editable starter source. After changes, regenerate `src/rebeca/panel_assets/dilution-calculator.json` as its file-name/text map, excluding directories. The parity test rejects a stale packaged copy.


## Phase 1 continuation — 2026-11-07

The dilution project now includes optional `getting-started.json` guidance, displayed in a collapsible project card. It supplies sample inputs, the expected recipe and a concrete first edit. Guidance is bounded untrusted text rendered with DOM text nodes; malformed/oversized metadata is ignored. It grants no execution authority and is not part of the runtime schema. Existing projects without it are unaffected. Cloud authoring hides the execution shortcut and states that managed execution is unavailable.

Verification: five starter tests and six panel HTTP tests passed; Ruff, JavaScript syntax and diff checks passed. A focused DOM-stub check covered sample rendering, disabled Cloud execution, literal markup and malformed/oversized metadata. This is not visual browser acceptance. The documented 1-to-2 µL reminder edit was executed on a disposable source copy and preserved the expected 1.5/98.5 µL volumes.

The original session could not commit because repository metadata was read-only. This was resolved in the subsequent session with authorized Git access: commit `8d2a0fd` contains the launch plan, starter and first-run guidance.

## Phase 1 continuation — build review and acceptance, 2026-11-07

Build & test now offers source publication directly, with the same confirmation and expected-version checks as the project menu. It distinguishes unpublished saved changes from selectable older revisions. The sample scenario is displayed as readable inputs, expected screens and state assertions; raw JSON editing is an advanced option with an explicit restore action. Missing configuration, releases, allowances and unresolved operations explain disabled controls. Publication and review do not admit compute or deploy source.

Scenario edits survive refresh of the same revision. Switching revisions loads that revision’s fixtures, and late review responses cannot replace a newer selection. Authoring-only Cloud transports keep compute unavailable. These changes use existing local publication/compute services and do not add an execution path to preview.

Verification superseding the earlier environment limitations:

- Full Python regression suite: **247 passed**, with authorized loopback socket access. The extended starter check also verifies that publication and compute review preserve supplied numerical assertions without importing Python, and labels malformed fixture fallback as generated.
- Four focused Node checks cover publication prerequisites without implicit compute admission, Cloud capability restrictions, scenario edits across refresh/revision changes, and delayed responses plus invalid/excessive event input. Run with `node --test tests/panel_compute.test.cjs`.
- Fresh browser acceptance: empty workspace, default dilution starter, guidance, static Design entry, Build & test before publication, publication confirmation returning to build review, sample assertions, disabled compute without operator setup, malformed JSON and restore. The documented reminder edit was saved in a disposable draft; its new publication selected the current revision while retaining the older revision as an option. No build/test request was admitted.
- The trusted-local development browser produced **20/80 µL**, rejected a **20 mM** target while clearing old results, and recovered to **10/90 µL** after correction to **1 mM**. This is local simulation evidence.
- Ruff lint/format, JavaScript syntax and diff checks passed. Source/wheel builds and packaged starter verification passed.
- **Still open:** real Benchling Canvas demonstration, independent first-use observation, and acceptance of the shared changes through the private Cloud application. No Modal build or live Benchling operation was performed for this slice.

## Phase 2 — source import, 2026-11-07

The create-project dialog now accepts selected root source files or a Rebeca JSON export, with pasted JSON retained as an advanced option. It reviews filenames and sizes before submitting to the existing create service. Exports preserve nested relative paths, optional name and tags; deployment and permission metadata is not imported. The dialog states whether the destination is the local or current external workspace.

Six focused Node checks cover literal source preservation, nested exports, pre-read path/size/duplicate rejection, invalid UTF-8 and binary input, late read cancellation and JSON error recovery. The six panel HTTP checks pass, including the new packaged asset. Browser acceptance imported the dilution example from selected files into a new editable schema-3 draft. Source imports and static previews allocate no compute. Private Cloud integration, live Canvas use and independent-user observation remain open.

## Phase 2 — source-specific status, 2026-11-07

The project status strip now distinguishes saved, published, built, tested and deployed source. It directs users to the existing publication, compute or deployment review. Unsaved edits are labeled separately; an older active deployment does not label new source as tested or deployed. A newer failed test remains visible alongside an earlier passing receipt. Authoring-only transports report execution as unavailable, and stale draft/project responses cannot claim current success.

The local history endpoint reads project/source-scoped metadata without initializing compute/runtime stores or contacting providers. Publication lookup is no longer dependent on the workspace’s latest 100 global revisions. Compatible build metadata and nonempty successful fixture receipts are checked before showing success; input/state/log payloads are not returned in the status summary. Deployment records distinguish current, earlier and unavailable source and do not establish live delivery. Existing Canvas pins are unchanged.

Verification: **251 Python tests and 15 focused Node checks passed**, including a fixture build/test/deployment journey, source edits, restart readback, foreign-project receipts, corrupt artifacts and a workspace with more than 100 publication records. Fresh browser acceptance covered file import, editable Design entry, status-guided publication, unsaved/saved source changes and next-step navigation. At 430px the compact status and initially collapsed starter guide preserve usable Design space; expanding guidance remains bounded and creates no horizontal page overflow. Ruff, JavaScript syntax, diff checks and source/wheel packaging passed. No live Modal or Benchling operation was performed.

## Next bounded slice — observed first use and real Canvas evidence

- Prepare the webapp URL, starter and a same-workspace LLM connection before the trial. Ask an independent participant to follow `first-tool.md`: open the webapp, edit through the GUI, edit the same project with the LLM, create through the GUI, then create through the LLM. Verify each change from the other interface. Record time, interventions and blockers in `walkthrough-observation.md`; importing files or running terminal commands does not replace these tasks.
- In an explicitly selected development installation, demonstrate the starter’s 20/80 µL calculation, impossible-dilution correction and 10/90 µL result. Record sanitized evidence and the pinned source/runtime identities; retain no credentials, tenant data or raw webhooks in Git.
- Verify the shared import/status assets through the private Cloud authoring application, including organization switching and execution remaining unavailable. Public transport fixtures alone do not satisfy this gate.
- Keep publication rights/license clearance and customer operational gates open until their owners supply the required evidence.


## Walkthrough correction — 2026-11-07

The user clarified that first-use acceptance is a webapp walkthrough followed by GUI edits, LLM edits of that same project, and new-project creation through both interfaces. The earlier terminal-first guide mixed operator setup and developer verification into the participant journey. `first-tool.md` now follows those five stages, `walkthrough-setup.md` separates maintainer preparation, and `walkthrough-observation.md` records each GUI/LLM round trip.

At this correction, the complete five-stage walkthrough remained unverified. Existing Python/Node results, static GUI browser checks and local calculator execution were supporting evidence for their stated boundaries; they did not establish the missing live LLM round trips or independent usability. Browser calculation tests also require a prepared compute environment. Design/Code preview remains static; an interactive type-and-calculate experience inside that workspace preview is not implemented and must not be represented by a terminal simulator.

## Actual browser ↔ LLM/MCP walkthrough — 2026-11-07

The user requested performing the round trip using the available browser and connected MCP tools. **All five authoring stages passed**: open an existing project, edit through Design and read it over MCP, edit that same project over MCP and reload it in the browser, create/edit a project through the GUI and read it over MCP, then create a project over MCP and edit/read it through both interfaces. Final draft versions were 3 / 2 / 2. Existing projects were unchanged. See the [observed walkthrough record](verification/2026-11-07-browser-mcp-walkthrough.md) for exact edits, readbacks and limits.

This establishes an actual agent-driven webapp/MCP authoring journey. An independent human trial, numerical execution of the newly edited source, real Canvas acceptance and private Cloud compatibility remain open. No publication, build, execution or deployment request was made in this walkthrough.

## Project checks after GUI, MCP and external source edits — 2026-11-07

The shared project contract now checks declaration references, every Python file's syntax, declared handler call shape and dependency metadata without importing application code. Build & test exposes file/line diagnostics and behavioural-test suggestions. The same static report is available through MCP; CLI, Git/CI and publication enforce the shared structural contract. External source remains editable and Git-managed; no additional Python DSL is introduced.

Explicitly admitted tests separate execution checks from expected-result assertions, report checked/declared assertion counts and actions completed, and distinguish execution-only scenarios from behavioural passes. New execution-only receipts and navigation-only tests of projects declaring actions cannot qualify a deployment. Malformed supplied fixtures now receive a preparation diagnostic instead of silently falling back to generated events; this supersedes the earlier fallback behaviour recorded above.

Verification: **266 Python tests and 17 Node checks passed**, including an external Git edit → diagnostic → repair → Design edit → exported patch round trip and fresh HTTP/stdio validation parity. Actual browser testing exercised a handler-signature diagnostic, repair, passing assertions, a deliberately wrong expected result and an execution-only run. The execution browser used a disposable provider fixture with real trusted subprocesses, not live Modal. Source/wheel packaging and static checks passed. See the [verification record](verification/2026-11-07-project-checks.md) and [project-checks guide](project-checks.md). Live Modal, Benchling, private Cloud and independent-user acceptance remain separate open gates.

## Restart and real Modal follow-up — 2026-11-07

Restarted the existing local panel and repeated GUI creation/edit, source failure/repair and fresh stdio MCP read/write against its workspace. A changed dilution source was published and built through the browser using the configured development Modal account. **Seven events, four Python action events and all 20/20 assertions passed**, including the new 2 µL reminder and 1.5/98.5 µL regression case. A second MCP-created project completed external Git failure → diagnostic → repair → GUI edit → exported patch → committed checkout → sync, preserving Python source. The five earlier projects were unchanged.

The real Modal result supersedes the provider-fixture-only limit for that exact tested source/runtime. Codex's attached MCP connection initially closed when its old process stopped; fresh official MCP client connections were used for the completed round trip. A subsequent follow-up verified the attached connector directly: both trial projects read and validated successfully at v4/v6 with the updated check metadata. The panel was restarted as a detached process, and the browser confirmed the earlier 20/20 passing receipt without admitting more compute. See the [restart/source verification record](verification/2026-11-07-restart-source-roundtrip.md). Real Canvas, private Cloud and independent-user acceptance remain open; no deployment was activated.

## Real Benchling Canvas acceptance — 2026-11-07

The user supplied a logged-in browser on the synthetic proof notebook. The existing development installation/connection and tested dilution release were reused; the receiver, supervised worker and temporary signed-webhook tunnel were started, and the release was activated through the webapp's reviewed deployment flow. A fresh real Canvas selected the project and completed **20/80 µL → impossible-dilution error → correction to 10/90 µL → 1.5/98.5 µL with the new 2 µL reminder**. The final recipe and exact release pin survived notebook reload.

Sessions and persisted receipts agreed: **nine completed activities, four successful Python action runs, three navigation steps and all 16 Canvas deliveries successful on their first attempt**. Seven interaction allowances were consumed. Synthetic inputs only; no scientific-record access or instrument operation. Evidence remains private; the [sanitized live verification record](verification/2026-11-07-live-dilution-canvas.md) records the source/runtime/release and limits. This closes the development-tenant Canvas demonstration for Phase 1. Independent human first use, independent customer installation and private Cloud compatibility remain open. The development runtime/tunnel and tested deployment were left running for inspection.
