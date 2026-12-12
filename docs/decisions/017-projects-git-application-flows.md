# ADR 017: Git-backed projects and declarative application graphs

The workflow/screen authoring model and Design navigation are superseded by [ADR 027](027-workflow-owned-screens.md).

Status: accepted by the user on 2026-10-25; implemented for the self-hosted workspace. The user explicitly removed backward compatibility as a requirement. This extends ADR 001 and supersedes the visual-editor deferral in ADR 006/014 for the bounded editor below. Existing schema-1 fixtures remain useful regression evidence; new starters use schema 2.

The original organizational model below is superseded by [ADR 018](018-application-projects-and-tags.md): one project is one application, with flat tags and no folders.

## Product model and source

A workspace contains projects grouped by slash-separated folder paths. A project groups applications (existing stable workflow identities), each with an optional Git repository/subdirectory mapping. Projects and folders are authoring organization; moving an application does not alter published source, deployment permissions or Canvas pins. These folders are not Benchling folders and do not create filesystem directories.

`rebeca.yaml`, Python actions and dependency metadata remain canonical source. Schema 2 adds named pages, an initial page and named flow graphs. Buttons start a declared action or flow. Graph nodes invoke Python, branch using explicit JSON values, call a reusable subflow, navigate to a page or return outputs. There is no eval/template language or arbitrary Python round-trip through the designer. Subflows declare parameter/output names; call sites map inputs explicitly and map returned values into state. Python reads parameters through `ctx.parameters`.

The visual page/graph editor, source editor, HTTP, MCP and CLI use shared authoring services, static validation and expected-version writes. Designer saves reserialize YAML, so formatting/comments are not preserved. Python and other source files are preserved. Updated at the user’s request: graph layout is automatic, following connections from left to right. Manual positions live at most in browser session storage, scoped to the workflow and graph structure. Rearranging/resetting nodes never edits the draft. Layout is absent from source, design API payloads, exports and new publications; retired `rebeca.editor.json` files are ignored/removed from authoring paths. Previously published immutable artifacts keep their original hashes. Invalid design saves and stale writes do not replace source. Source edited in another client must be reloaded; unsaved designs can be exported separately.

## Event and execution semantics

A flow describes one event invocation. Reaching a page ends it; the persisted current page determines the buttons and input IDs accepted on the next event. Navigation cycles happen across user interactions, not as uncontrolled graph loops. Within an invocation, graphs are acyclic, subflow recursion is rejected, nesting is limited to 16 levels and evaluation to 500 steps. Each graph has at most 100 nodes; an application has at most 100 pages and flows. Static validation does not import actions.

Pure navigation/condition flows evaluate without importing customer Python or allocating compute. Graphs containing action nodes run as one bounded invocation in the existing network-blocked sandbox. Intermediate node execution is not a durable external workflow scheduler. On ambiguity, the existing invocation remains blocked for reconciliation; actions are not automatically replayed. Expected business failure paths use state plus branch nodes. Background `ctx.submit` is not supported inside graph actions.

Page, saved inputs and user state commit atomically with the validated release result and survive process restart. A saved completion resumes delivery without executing the flow again. Results cannot name an undeclared page or text component. Detached dispatch retains ordered deliveries, release pins, cancellation fencing and scoped installation authorization. A queued button from a page already left is rejected without execution and cannot block later events. Duplicate delivery after navigation returns the original operation.

Scientific snapshots/assignments still use the broker. Its declared operation can name a flow; Python receives snapshots without credentials. No HTTP/Benchling/Modal SDK calls are added to the application coordinator. No new live multi-page/Modal or Benchling compatibility claim follows from fixture tests.

## Git and CI

The operator links a checkout, ref and source subdirectory through the CLI. Browser/MCP requests cannot select arbitrary local paths or remote URLs. The Git adapter resolves exact commits and reads trees/blobs without checkout, hooks, filters, dependency installation or application imports. Symlinks/submodules and sources exceeding authoring limits are rejected. The UI does not return local checkout paths or credentials.

Sync previews a diff and commit. Applying requires that exact commit and draft version. A file-level three-way merge preserves independent local edits; competing edits to the same file fail without writes. Deletions participate in the same conflict checks. Ref movement requires another review. Remote fetch remains the operator/CI checkout's responsibility. Outbound edits export as an applicable Git patch and a source map; automated branch/PR creation is deferred.

Publication records whether source exactly matches its imported commit. Built release manifests capture source origins alongside existing source/runtime/image/dependency identities. Source edited after import is truthfully marked as differing from that commit. The CI command statically validates a selected commit, optionally publishes, explicitly builds in Modal and optionally runs ordered synthetic fixture events. No compute or deployment occurs on a normal sync/publication. The repository's CI demonstrates commit-to-source publication and retains a receipt/source artifact. Live deployment still uses the existing explicit release/installation tooling.

## Verified external contracts

Reviewed 2026-10-25 against official documentation:

- [Canvas lifecycle](https://docs.benchling.com/docs/introduction-to-app-canvas): interactions trigger webhooks; updating a Canvas replaces its blocks. REBeCA page navigation uses replacement within the same Canvas, not an invented native page API.
- [Canvas block reference](https://docs.benchling.com/docs/app-canvas-block-reference): sections group inline children; chips reference entities; selectors/search/dropdowns have distinct multivalue types; uploads carry blob references and allow at most ten files. Tables reference existing data frames using `DATA_FRAME`/`dataFrameId`; this does not implement data-frame creation or live table editing. Markdown remains within Benchling's supported formatting.
- [Git tree inspection](https://git-scm.com/docs/git-ls-tree) and [patch application](https://git-scm.com/docs/git-apply): exact object reads and source patch semantics.
- [Official artifact action](https://github.com/actions/upload-artifact): current documented major is v7; matrix artifacts require distinct names.

These references establish adapter design inputs, not customer-tenant installation or live compatibility evidence.

## Scope and evidence

The page/flow designer and project/Git routes ship in the public local panel and stdio MCP. Managed Postgres project storage, remote repository credentials/webhooks, remote MCP and hosted durable operations need their own private adapters. They are not provided by creating these local tables. External transports enable the new panel controls explicitly through capability flags; existing managed authoring keeps its working source/preview journey. The independent self-hosted runtime acquires no Cloud/Supabase dependency.

The application demo contains Fill Plate and Hitpick review paths plus a shared computation subflow. It uses synthetic data and never controls instruments. Fixtures exercise real subprocess action protocol, release commits/recovery, stale events, restart/replay, invalid graph output, Git histories/conflicts/patches, HTTP authoring and static no-import boundaries. Browser review exercises project creation, component and graph authoring and Git review. See the delivery log for final verification and remaining live gates.


## 2026-10-26 — Rendered Canvas designer

At the user's request, replaced component text rows and arrow controls with inert rendered Canvas blocks, a component palette, pointer insertion/reordering/reparenting, visible inline section children and selection-based properties. The page editor, source preview and graph page cards share a packaged DOM renderer. Reviewed the current official block descriptions and visual examples; styling is an approximation, with placeholders for unresolved external data and no new supported block claims. Basic Markdown is rendered without source HTML injection or active links.

Flow graphs now use typed cards with rendered page previews, distinct branch ports/arrows, drag-to-connect with cycle rejection, header dragging, pan/zoom/Fit and links into pages/subflows. Automatic layout and browser-only manual position storage remain unchanged as a source boundary. Added an expanded editor view and keyboard property/movement/connection alternatives. Canonical definitions, version checks, Python preservation, no-import validation and the self-hosted/Cloud boundary remain intact.

Browser acceptance on disposable local drafts passed palette insertion into a section, drag reorder and save/reload, property edits, supported-component gallery save, branch port drag and accessible reconnection, manual layout reload/reset without dirtying source, literal unsafe HTML with zero image elements, and archived read-only inspection. Shared-source readback confirmed exact hierarchy/connection edits, unchanged Python bytes and no layout file. All 189 public regression tests pass; package and asset checks include the shared renderer. The working Lab tools project was not edited, and no action/provider/Benchling execution was involved in these UI checks.
