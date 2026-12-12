# Product brief

Current direction: [ADR 030](decisions/030-mit-services-led-release.md), accepted December 12, 2026. Publish the existing tool under MIT and invite scoped implementation work. No additional features are prerequisites for this release.

## User and purpose

Rebeca helps Python-capable scientists and scientific software developers build small applications that run inside Benchling. Its local workspace combines visual screen and workflow editing with Python actions. External AI assistants can edit the same saved source through MCP.

The interface uses Benchling App Canvas blocks and inherits their limits. Rebeca provides the application runtime, state, and execution adapters behind those screens. It does not extend AI Artifacts or provide arbitrary HTML inside Benchling.

## Current scope

The MIT-licensed repository includes the declarative application schema, Python SDK and runtime, event normalization, supported Canvas renderer, state/job contracts, static validator, local runner, CLI, authoring services, self-hosted HTTP/MCP and Modal adapters, examples, and workflow/screen editor. Optional transports have optional dependencies. The runtime works independently of private Cloud services.

The dilution starter is the first-use example. Creating or previewing a project does not execute Python. Trusted local execution and isolated Modal build/test/deployment remain separate, explicit operations. The isolated runner uses Python 3.12 and supported public binary-wheel dependencies; actions have no arbitrary network access. Scientific access uses separately configured connections.

Notebook import, extra Canvas block types, additional runtime providers, managed hosting, and billing are outside this release.

## Implementation offer

Nadim Morhell can scope and deliver a particular lab workflow or Benchling integration, using Rebeca when it fits. Each engagement agrees its acceptance examples, source rights, infrastructure, operating instructions, maintenance, and handover. See [implementation help](implementation-help.md).

The repository demonstrates the work and lets users try, inspect, and modify it. Specific workflow inquiries and paid implementations are the business evidence. Further framework work follows concrete demand.

## Preview evidence and limits

The dilution starter has passed real Modal execution and run in a real development-tenant Benchling Canvas. GUI and connected-assistant source edits have been verified against saved projects. See [verification records](verification/).

Independent human first use and an independent customer installation remain unverified. These limits are disclosed in the public README. No production service or low-maintenance guarantee is implied.
