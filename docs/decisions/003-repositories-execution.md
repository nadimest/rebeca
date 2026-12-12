# ADR 003: Repositories and execution

Status: proposed.

Public rebeca contains a single Python distribution with internal modules for model, runtime, Benchling, Modal, CLI, and devtools. Split packages only when release or dependency requirements justify it.

Private rebeca-cloud consumes pinned public releases. It owns service orchestration, not a runtime fork. No private dependency is required for self-hosting.

Self-hosting deploys into a user-owned Modal account. Proposed managed pilots deploy into provider-managed compute; confirm feasibility, permissions, isolation, and cost before implementation.

Application code and dependency builds are untrusted execution. Neither runs inside the control-plane process or receives its credentials. Provision only installation-specific credentials, isolate storage access, enforce compute limits, and scope deployment-worker permissions.

Local development exception: dev/simulate execute the explicitly selected trusted local project through a subprocess with a timeout and minimal environment. This is a developer tool, not a hosted execution adapter or security sandbox. Local state is ephemeral; no durability is promised.

Rollback pins source revision, runtime version, dependency artifact, and configuration version. Secret values are not stored in deployment artifacts. Stateful migrations require a compatibility decision; swapping code alone does not guarantee rollback.
