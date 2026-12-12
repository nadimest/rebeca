# ADR 030: MIT release and implementation services

Status: accepted by the owner on December 12, 2026. Supersedes ADR 029 and the earlier open-core and managed-Cloud launch priorities.

## Decision

Publish the current Rebeca self-hosted tool under the unmodified MIT License. The SPDX license expression is `MIT`. Keep the bundled Prism MIT attribution and include LICENSE, NOTICE, and the third-party notice in distributions.

The public repository is a useful developer preview and a demonstration of implementation expertise. Its invitation is to contact Nadim Morhell for specific lab software and Benchling implementations, with source, deployment, handover, and support responsibilities agreed for each engagement.

No new features are required before this release. Additional components, runtime providers, managed hosting, billing, and open-core packaging are deferred until concrete demand justifies them. Existing Cloud-specific code remains outside this repository; no private service is required for self-hosting.

## Publication scope

Publish a clean snapshot of the current tool, examples, and documentation. Exclude credentials, local runtime state, generated marketing images, and private Git history. Keep existing working-tree changes in the original checkout intact.

State the preview's verified capabilities and limits. Existing real development-tenant evidence does not establish independent customer installation or production readiness. A local demo and static preview have distinct execution behavior.

## Ongoing work

Accept fixes and contributions under MIT. Framework changes need a reproducible defect, a concrete user workflow, or an agreed implementation deliverable. Publishing does not promise a feature schedule or a managed hosting service.
