# ADR 028 — Shared project checks and explicit test evidence

Status: implemented for local source, transport and compute paths at the user's request, 2026-11-07. Extends ADR 001/007/019/027.

Externally edited application source remains supported. Require the same structural contract through GUI, MCP, CLI, Git/CI and publication rather than restricting editing tools or translating arbitrary Python into another language.

Static validation checks every project Python file's syntax, declared top-level handler names/ambiguity and call shape, declaration/reference semantics, and dependency metadata. It returns file/line diagnostics plus explicit structure/execution/behaviour stage information. It never imports project code, evaluates decorators/defaults, installs dependencies or acquires execution permissions. Invalid drafts remain editable; invalid structure blocks publication. The optional fixture file has a separate preparation status.

Fixture normalization and static test planning live in provider-independent modules without the optional authoring/compute dependency. Broken fixtures are diagnosed instead of replaced silently; absent fixtures may still offer a generated starting event. Suggestions identify test-design gaps and require user-owned expected results. Static fixture references are not execution coverage.

Inside the existing explicitly admitted execution boundary, import the module and check actual callability/signatures of all declared handlers before invoking the selected action/flow. Do not invoke every handler speculatively: actions may have effects and require specific inputs or scientific fixtures. Navigation-only flows continue without importing Python. Modal APIs remain inside their adapter; the worker's handler-name list is internal protocol data, not an additional control-plane execution surface.

Compute receipts separate structural, execution and behavioural evidence, record checked/declared assertion counts, and identify action names completed by actual successful traces. Import/binding/output failures block behavioural success. An assertion mismatch fails behaviour independently of execution. Execution-only scenarios and action-bearing projects tested only through navigation cannot qualify a new detailed deployment receipt. Progress and deployment share this eligibility rule. Older receipts without detailed stage metadata retain their original interpretation; the feature does not invent retrospective coverage or silently migrate release pins.

Canonical source and derived runtime graphs remain unchanged. Worker/SDK changes alter the existing runtime fingerprint and require a compatible built release. The public self-hosted runtime remains independent of Cloud. Static authoring/MCP gains no execution, dependency-build, deployment or credential capability.

See [project checks](../project-checks.md) for the browser workflow, behavioural-test guidance and limits. Provider fixtures are distinct from live Modal and Benchling acceptance.
