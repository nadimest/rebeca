# ADR 006: API-first authoring with external AI clients

Status: accepted product direction from the 2026-10-22 planning conversation; implementation details and hosting choices remain proposed in the build plan.

REBeCA supplies a workflow platform: authoring contracts, Canvas preview, project management, publication/deployment, isolated Python execution and operations. Customers connect their own AI assistant through MCP. A built-in AI chat or agent runtime is outside initial scope.

CLI, HTTP API, MCP and the control panel use shared application services and policy. MCP is an adapter, not a second application model. Canonical source remains the declarative document and Python actions plus dependency metadata. Static rendering and validation never import application code; explicit test execution requires isolation when hosted.

The initial control panel includes workflow CRUD, simulator, releases/deployments, connections/secret metadata, execution diagnostics and usage. This replaces the earlier broad dashboard deferral with a small operational panel, not a visual programming editor.

Execution contracts remain independent of Canvas so API/MCP and future interfaces can invoke the same release. Sandboxes run only when customer code requires execution, with state persisted separately. Builds and tests also consume compute; an open Canvas must not hold a sandbox alive.

Start with a measured standard resource profile and bounded execution allowances. Minutes/add-on packs are proposed commercial packaging; exact accounting, profile sizes and prices require pilot measurement. Typed custom dependencies/images follow proven demand. Do not run arbitrary provider configuration in the control plane.

The self-hosted runtime, public adapters and authoring contracts remain independent of Cloud. Hosted accounts, organization orchestration, billing and managed operations belong to the commercial layer in ADR 003. No private service dependency may be introduced into the public runtime.

See [build plan](../build-plan.md) for milestones, acceptance gates, first implementation slice and unresolved choices. The planning decision does not claim existing API/MCP, Modal execution or SaaS isolation.
