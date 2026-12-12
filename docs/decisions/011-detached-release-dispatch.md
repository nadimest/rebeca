# ADR 011: Durable local release dispatch and ordered Canvas completion

Status: implemented opt-in local pipeline; live Benchling validation and hosted storage remain pending.

Preserve the existing Processor/local runtime behavior. Add ReleasePipeline as a Benchling adapter with separate inbox admission, scientific worker and delivery operations. Modal invocation never occurs inside the HTTP acknowledgement path or inbox processing. The operator selects a trusted installation, default release and user policy; per-Canvas/feature bindings retain their pinned release.

Use an additive SQLite dispatch database for jobs, Canvas release/projection bindings and ordered delivery records. Save prepared inputs in the existing inbox before queue admission. Job identity derives from trusted installation partition plus event ID. Queue replay must match the same payload; admission and initial delivery insert atomically. Completion stores projection and final delivery in one transaction.

Do not require a transaction across the execution and dispatch databases. On a dispatch restart, call the existing invocation identity: a saved success returns its stored result; an unresolved receipt defers without executing again. A crash after provider effects cannot trigger automatic replay. Explicit recovery remains authoritative.

Serialize each Canvas's jobs through final delivery. Queued views are delivered before execution, use the latest prior projection and persist the exact payload before PATCH. Render-only events compute their output at their ordered turn. Delivery order is by job then phase, preventing a later queued view from overtaking an earlier final result. Failed delivery blocks that Canvas until an operator retries the saved payload. Claim tokens and expiry fence stale local completion.

An execution callback now also checks cancellation immediately after recording an allocation handle, before action start. Existing state-commit fencing remains in place. Tests explicitly assert that a pre-allocation cancellation cannot enter the action handler.

The first CLI route supports one pinned default release, not arbitrary per-tenant feature definitions or a managed workflow catalog. The original launcher remains available. Add a release registry/selection UX only after this boundary is verified live. Do not conflate signed synthetic events/fake HTTP service tests with live Benchling proof.

See [dispatch guide](../detached-dispatch.md) for process setup, operational recovery, known limits and evidence.
