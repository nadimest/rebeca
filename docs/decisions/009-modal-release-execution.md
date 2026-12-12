# ADR 009: Pinned releases and explicit self-hosted Modal execution

Status: implemented as a local CLI proof; managed execution and Benchling receiver integration remain pending.

Separate source publication from environment building and invocation. `ReleaseStore` identifies immutable manifests by content hash. A release pins published source, runtime files, Python, provider image, dependency lock, app, resource profile and configuration version. The current checkout must match the pinned runtime fingerprint. This extends ADR 005's source revision without redefining old Canvas bindings as environment releases.

`Executor` is provider-neutral. `ModalAdapter` alone owns Modal SDK calls. Resolve dependencies remotely using a generated requirements input, then install only hash-verified public wheels in an image build. Never run project metadata build hooks or import actions during validation or publication. Bake source and minimal runtime into the final image; do not upload the repository or control-plane credentials. Restrict the initial environment to Python 3.12; private packages and custom images follow later.

Explicit CLI invocation executes declared actions in fresh network-blocked sandboxes with fixed request/hard limits and lifetime bounds. State is supplied by the local coordinator and validated on return, not retained in sandbox storage. Success requires confirmed sandbox termination. Direct actions are supported; background submissions and artifact/connection contracts are deferred.

Local SQLite admission records event identity before provider calls, pins one release per binding, rejects conflicting concurrent events and atomically commits validated results/state. Duplicate events return the original receipt. On ambiguous completion or failure, block the binding and require reconciliation rather than automatic re-execution. A crash after provider allocation may leave a running record; its execution ID is also the sandbox name. The subsequent local recovery slice adds cancellation and explicit reconciliation; distributed leases, outbox and hosted queues remain pending. See ADR 010.

HTTP and MCP remain authoring-only. Their `execution: false` capability describes those transports and is still correct. A separate authorized execution surface must be designed with budgets, identities and recovery before exposing remote action/build operations. The Benchling processor still uses its original local runtime.

A manually configured user-owned Modal workspace and a development app were used for live evidence. A counter preserved state across separate sandboxes and event replay did not increment twice. See [Modal execution guide](../modal-execution.md) for setup, limits and evidence. Managed pilots still require permission/secret design, hosted persistence, cleanup reconciliation, detached completion and a real scientific integration.
