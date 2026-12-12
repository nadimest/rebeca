# ADR 010: Explicit cancellation and conservative provider reconciliation

Status: implemented for the local coordinator. Hosted queue/lease/outbox work remains pending.

Cancellation races with allocation, execution and state commit. Commit a persistent `cancel_requested` status before contacting the provider. Worker completion may commit state only while its receipt is still `running`, checked inside the same transaction as the state update. Exceptions cannot overwrite cancellation/resolution with `interrupted`. Recording a late allocation handle must commit before refusing to start the action, so future recovery can find it.

The provider adapter resolves a sandbox by saved ID or unique execution name. It reports terminal status after optional termination. Not-found and network errors are not evidence that an ambiguous allocation never happened. Unresolved receipts continue blocking new binding events. Retrying recovery never reruns customer code.

A confirmed cancellation becomes `cancelled`. Manual reconciliation of an already-terminal running/interrupted receipt requires a note and explicit acknowledgement of external effects, then becomes `resolved`. Pending cancellation reconciles to `cancelled`. Neither operation changes scientific state or adopts lost output. Replaying any old event retains its receipt. A distinct new event may run once the prior receipt is terminal; there is no automatic retry.

Store recovery operations and notes in an additive SQLite table, returned by inspect. Existing databases migrate by creating that table; no existing invocation rows or release identities change. Cleanup reads a hash-verified manifest without requiring current runtime/source compatibility, preserving the ability to stop older releases after an upgrade. Action invocation still verifies source/runtime normally.

Tests cover cancellation before allocation returns, cancellation racing valid completion, missing provider objects, blocked follow-up events, repeated recovery and cleanup after source loss. This contract is not distributed scheduling or proof that termination reverses scientific effects. See the Modal execution guide for CLI commands and live evidence.

## Next Benchling integration boundary

The existing Processor waits for local jobs and checkpoints results before PATCH. Do not replace its local executor with a synchronous Modal call and declare detached execution complete. Introduce durable dispatch records plus completion/outbox records first; queue admission must survive a processor restart, terminal results must be applied once, and PATCH retries must use persisted output. Carry trusted installation identity and pinned release/state versions through this boundary. Preserve the existing local path while adding an explicit release-backed route.

Acceptance for that next slice: signed synthetic ingress queues work without waiting for computation, a separate worker executes it, completion survives restart, and a retried Canvas PATCH cannot repeat the scientific action. Only a subsequent live Benchling test establishes platform compatibility.
