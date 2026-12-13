# Instructions for AI app authors

Use the installed REBeCA source and examples as API references. This is an experimental local SDK.

- Edit rebeca.yaml for declarative components and action references; edit actions.py for business logic.
- Use schema_version: 3: initial_workflow, workflows with owned screen/action/branch/subflow nodes, and optional reusable subflows. See [workflows and screens](application-flows.md) for supported components and node contracts.
- Give every component a unique, stable ID across screens. Each screen button uses next to a step in its owning workflow. Python handler references use actions:function_name. Reusable flow inputs appear in ctx.parameters.
- Write top-level sync/async handlers accepting a Context argument. Return ctx.update with text component IDs. Store only JSON values in ctx.state.
- Screen nodes wait for user input. A run stops at the next screen; loops must cross a screen wait. Workflow actions return text updates; do not use ctx.submit inside a workflow.
- Use ctx.input to read submitted values and validate necessary inputs inside actions.
- Do not add manual FastAPI, Modal, or Benchling SDK code to the happy path.
- Run rebeca check and simulate with an event fixture. Test failure cases and duplicate submissions where state changes.
- check does not execute handlers or verify their full behavior; simulate and dev execute trusted local Python.
- Distinguish static preview, trusted local simulation and isolated release execution. Do not claim live compatibility for a newly added component or flow solely from fixtures. Git import/publication never implies deployment.
- Do not add real credentials to examples or fixtures.

Scientific release actions can declare a narrow custom-entity read and scalar result assignment. See [scientific connections](scientific-connections.md) and `examples/scientific-hours`. Read the approved snapshot through `ctx.records["record"]`; put declared result values in `ctx.state`. The trusted broker performs writes after result validation. Static validation/preview never accesses scientific records. Local dev/simulate do not hydrate these snapshots; use the explicit release execution path with an operator-approved policy. Never put credentials, tenant policies or real entity IDs into published workflow source.

Use [project/Git services](git-projects.md) for repository sync, exact-commit CI and exporting edits. GUI and MCP write the same definition with expected versions.

A project is one application with workflows, owned screens and Python actions. Add flat tags in **Settings** or through `update_project`; tags are workspace metadata and do not change source or Git provenance. See [the project model](decisions/018-application-projects-and-tags.md).

For live plots or image sequences, see the [streaming recipe](live-streaming.md) and its standalone synthetic media server. It uses existing text/Markdown components and a separately hosted HTTPS stream; it does not add a Canvas block or execute a server inside an action.
