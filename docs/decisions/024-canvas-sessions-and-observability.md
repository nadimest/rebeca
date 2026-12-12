# ADR 024: Canvas sessions and the observability convenience boundary

Status: accepted 2026-11-01. Local Sessions inspection is implemented; System logs and managed observability remain planned work. Extends ADR 014/020/023.

Polish the open-source core UI and backend before resuming Cloud delivery. The open-source product includes useful session/run diagnostics, structured system events and basic local inspection. Cloud adds operated collection, aggregation across installations/environments, indexed search at scale, retention/archive, saved queries, dashboards and alerts. Shared event contracts and stdout output must allow self-hosters to operate their own collectors. The paid value is managed convenience; diagnostic information remains available in the core.

## Canvas identity and presentation

Replace the flat Runs page with Sessions. A REBeCA Canvas session groups the persistent history for one trusted installation/tenant/app/feature/Canvas scope. It survives page reloads and later visits and can include interactions by different authorized users. Preserve the existing hashed binding identity and release pins; no new login/session lifetime or execution authority is introduced.

Benchling's `canvasId` identifies the Canvas in interaction events. Its optional App Status `sessionId` is a separate, app-managed, time-bounded unit of work that may be attached to a Canvas. These are distinct concepts. The official [Canvas guide](https://docs.benchling.com/docs/introduction-to-app-canvas), [Canvas API](https://docs.benchling.com/docs/api/v2/benchling-api/apps/get-app-canvas) and [App Status guide](https://docs.benchling.com/docs/introduction-to-app-status) were reviewed during the planning discussion. This change adds no Benchling APIs, components, permissions or App Status integration.

Sessions lists project, connection, pinned release, first/latest known activity and action-run outcomes. Details show admission-ordered creation, selection, navigation and action activity with per-event delivery status. An idle session means no currently recorded pending work; it does not imply the entire Canvas has completed. Failed delivery and interrupted actions can independently require attention. Fixture tests and executions without a Canvas history remain separately inspectable.

Navigation receipts remain part of the durable execution protocol, deduplication and state progression. The UI excludes navigation from action-run counts. New receipts save the declared action/flow and whether its flow requires application actions. Historical dispatch-backed receipts are classified from the immutable source using static parsing only; a provider allocation establishes a run when source is unavailable. Missing evidence stays unclassified instead of assuming that zero duration or no provider handle proves navigation. No application imports or action evaluation occur during inspection.

## Capture and retention

List/timeline APIs return allowlisted metadata, not queued inputs, Canvas blocks, scientific state or raw provider results. Run detail reads existing dispatch/fixture inputs and saved completion inputs, validated outputs/state, Python logs and recovery records for the local authenticated operator. Credential-like keys and recognizable credential assignments are masked on that response. Arbitrary application text can contain sensitive data; the masking is best effort and does not claim semantic redaction of scientific content. Values are rendered as text under the existing CSP.

This slice adds action/type metadata to execution receipts and creation/update timestamps to dispatch/delivery records. Legacy timestamp fields remain null; replay does not change their creation time. It creates no additional input/output/log payload store, copies no credential records, and retains existing receipts without deletion or new automatic expiry. GET inspection opens existing databases read-only and does not migrate schemas, initialize an executor or contact upstream services. Runtime startup owns the additive schema changes.

The future System logs slice must define bounded capture and local retention before adding persistence, and must keep credentials and raw production webhook bodies out of logs. Scientific inputs/outputs must not be automatically copied into the general log stream. Cloud collection/retention is a separate private adapter and cannot become a runtime requirement.

## Verification

Synthetic integration checks cover scoped grouping even when Canvas IDs coincide across installations, full-history counts/pagination beyond 100 records, navigation/action classification, replay/reopening, fixture separation, interrupted execution versus delivery failure, detail redaction, old-schema read-only inspection, and browser session/Origin boundaries. Existing workspace records were reviewed in the browser without action execution, provider allocation or deployment edits. Browser checks exercise session selection, run details, filters and fixture inspection. These checks establish the local inspection experience, not new live Benchling compatibility or managed observability.

Verification: 232 public tests, Ruff lint/format, JavaScript syntax, source/wheel builds and packaged Sessions assets pass. Browser review passed session search, attention-filter empty state, session timeline/run inspection, fixture detail and a compact 760-pixel layout. The local panel was reloaded; existing receiver/workers, connection, tunnel and deployments were retained. This visual check allocated no live Modal compute.
