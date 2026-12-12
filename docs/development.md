# Developing Rebeca

For trying Rebeca and creating an application, start with the [README](../README.md). This guide covers work on the framework itself.

## Set up and check a change

Use Python 3.12+ and `uv`. From the repository root:

```sh
uv sync --locked --all-extras
uv run ruff check .
uv run ruff format --check .
uv run --all-extras python -m unittest discover -s tests -v
node --test tests/panel_*.test.cjs
uv build
```

Node.js is needed for the panel JavaScript checks. The Python transport integration tests need permission to bind loopback sockets. Packaging includes the browser assets; see [frontend build instructions](../frontend/README.md) when changing the syntax editor assets.

To open the local panel:

```sh
uv run rebeca panel --state-dir .rebeca/workspace --port 8769
```

Use the same state directory for the browser and MCP server when checking source round trips. The [walkthrough setup](walkthrough-setup.md) separates maintainer preparation from participant tasks.

## Application and execution boundaries

Read [the development contract](../AGENTS.md), [product brief](product-brief.md), and [architecture decisions](decisions/) before implementation. The [launch plan](launch-plan.md) sets the current priorities.

- Application declarations, Python actions, and dependency metadata are canonical. Generated runtime plans are derived.
- Static validation and preview must never import application Python. Explicit execution checks and expected-result assertions are separate evidence; see [project checks](project-checks.md).
- Keep Benchling payloads and Modal APIs in adapters. Verify platform support against current official documentation before adding a capability.
- Keep the self-hosted runtime independent of private Cloud services.
- Use synthetic fixtures. Keep credentials, tenant data, and raw production webhooks out of source control.

The local `dev` and `simulate` commands execute trusted application code with local filesystem and network access. They're useful for development; isolated release execution uses the Modal adapter. Local fixtures don't establish live Benchling compatibility.

## Technical guides

| Area | Reference |
| --- | --- |
| Application source and workflows | [Authoring](authoring-guide.md), [workflow model](application-flows.md) |
| Shared authoring services | [Drafts](draft-authoring.md), [HTTP and MCP](authoring-transports.md) |
| Builds, execution, and recovery | [Build and test](build-test.md), [Modal](modal-execution.md) |
| Benchling ingress and delivery | [Ingress](ingress-pipeline.md), [detached dispatch](detached-dispatch.md) |
| Scientific data access | [Scientific connections](scientific-connections.md) |
| Releases and deployment | [Publication](workflow-publication.md), [deployments](deployments.md), [CI](release-pipeline.md) |
| Hosting the runtime | [Connection and service setup](connections-onboarding.md), [Fly hosting](fly-hosting.md) |

Record acceptance results with their limits in [verification](verification/). Distinguish fixture checks, agent-driven browser checks, live development-tenant runs, and independent user trials.
