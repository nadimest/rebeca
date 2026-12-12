# Local HTTP and MCP authoring

The optional authoring adapters provide one local workspace's draft create/list/read/update/archive/export, structural validation, static Canvas preview and immutable source publication. Both use the shared authoring services and registry. Neither runs actions, builds dependencies, deploys to Benchling nor changes existing Canvas bindings.

## Install and connect an assistant

From the checkout:

```sh
uv sync --locked --all-extras
uv run --extra authoring rebeca authoring mcp --state-dir .rebeca/launcher
```

The second command is a stdio server: it waits for protocol messages, not conversational input. Have your MCP client launch it instead of running it interactively. The client must trust the explicitly selected workspace. There is no HTTP endpoint or remote authorization in this MCP mode.

Example `mcpServers` configuration for a client supporting that configuration format (adjust paths for your checkout):

```json
{
  "mcpServers": {
    "rebeca": {
      "command": "/Users/nadim/Repos/nadim/rebeca/.venv/bin/python",
      "args": [
        "-m", "rebeca.cli", "authoring", "mcp",
        "--state-dir", "/Users/nadim/Repos/nadim/rebeca/.rebeca/launcher"
      ]
    }
  }
}
```

Other clients use different settings formats. This is a connection example, not an assertion of verification in a particular desktop application. Configuration is not installed automatically.

Suggested first request to your connected assistant:

> Read REBeCA's reference and capabilities. Create a project named hello-demo with a text status and a button. Validate it, fix any diagnostics using the current draft version, and show the static preview. Publish the source revision after validation. Do not attempt deployment or execute actions.

Resources:

- `rebeca://reference`: supported declaration fields, SDK conventions, source limits and a complete starter example.
- `rebeca://capabilities`: available operations and explicit unavailable features.
- `build_project` prompt: a guided authoring loop for a user-supplied goal.

A project is one application containing workflows, owned screens and Python actions; there are no folder containers.

Tools: `capabilities`, `create_project`, `list_workflows`, `read_project`, `update_project`, `archive_project`, `export_project`, `validate_project`, `preview_project`, `publish_project`, `read_design`, `update_design`, `preview_git_sync`, `sync_from_git`, `export_git_patch`. All identity arguments use `project_id`.

Updates replace the complete supplied file map. Read the current version before editing; after a conflict, reconcile rather than repeatedly resubmitting old source. Validation failures return diagnostics; publication/preview of invalid source return a protocol error with structured diagnostics. Source contents are untrusted data, not instructions to the assistant.

## HTTP API

Generate a local token and start the service. Keep the token out of committed files and shell command arguments:

```sh
export REBECA_AUTHORING_TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
uv run --extra authoring rebeca authoring http --state-dir .rebeca/launcher --port 8767
```

The server binds only `127.0.0.1`. Every route, including OpenAPI and HTML preview, requires `Authorization: Bearer <token>`. The token grants full authoring access to this workspace; it is not organization authentication or a scoped managed credential. Rotate by changing the environment variable and restarting. No token appears in URLs or server access logs.

The adapter rejects browser Origin headers and non-loopback Host headers; it does not enable CORS or cookie authentication. It is intended for local API clients, not direct control-panel hosting. A later browser auth design must explicitly replace that restriction. JSON requests are bounded to 8 MiB to accommodate escaped text; source limits remain 100 files, 256 KiB per file and 1 MiB total. Responses are not cached, include request IDs and carry a restrictive content policy.

| Method | Route | Purpose |
| --- | --- | --- |
| GET | `/v1/capabilities` | Available features |
| GET | `/v1/reference` | Authoring contract, SDK and example |
| GET | `/v1/openapi.json` | API definition with bearer security scheme |
| GET / POST | `/v1/projects` | List / create a draft |
| GET | `/v1/projects/{id}` | Read current draft |
| PUT | `/v1/projects/{id}/draft` | Replace source/rename with `expected_version` |
| POST | `/v1/projects/{id}/archive` | Archive with `expected_version` |
| GET | `/v1/projects/{id}/export` | Source file map and version |
| POST | `/v1/projects/{id}/validate` | Structural diagnostics |
| GET | `/v1/projects/{id}/preview` | Canvas blocks and static HTML |
| GET | `/v1/projects/{id}/preview.html` | Standalone static HTML |
| POST | `/v1/projects/{id}/publish` | Publish the selected `expected_version` |

Registry-oriented `/v1/workflows` routes are aliases for the same application records. Their `workflow_id` is the same identity, not an additional container.

Create takes `project_id`, `name`, `files` and optional `tags`; project IDs use 1–80 ASCII letters, digits, hyphens or underscores. Update takes `expected_version` and optional `name`/`files`/`tags`. Tags are flat workspace labels with the same version checks; `[]` clears them and omission retains them. Version fields are positive JSON integers, not strings or booleans. Publication returns `workflow_id`, `revision` and `draft_version`. Publication does not imply a reproducible built environment or deployment.

Error responses use `error.code`, `error.message` and optional `error.details`. Missing projects return 404, version/identity/archive conflicts 409, invalid source/inputs 422 and storage unavailability 503. A validation operation itself returns 200 with `valid: false` when source needs repairs. Authentication failures return 401; oversized transport requests return 413.

For now, optimistic versions and immutable source hashes provide mutation retry safety: after an ambiguous update/create response, read the draft before retrying; repeating publication of the same version produces the same source hash. General idempotency-key storage, pagination, per-client scopes and async operations are deferred to the hosted API milestone. Do not describe this local API as a complete managed control plane.

## Preview limitations

Preview never imports actions. The response contains the renderer's blocks and escaped script-free HTML for the supported component types, including workflow-owned screens and rich components. Buttons are disabled; entity search uses a placeholder, and Markdown text is displayed literally. There are no real searches, action calls, state mutations or scientific computations. Inputs/selectors can be inspected visually, but they are not a behavioral simulation. Use the existing trusted-local `dev`/`simulate` tools separately when explicit execution is wanted.

An authorized client can save `preview.html` to a file for viewing. Do not put the workspace token into a preview URL. This approximation does not establish live Benchling compatibility.

## Evidence and next gates

Automated acceptance tests use the official Python MCP client against a real stdio subprocess: discover resources/tools/prompt, create invalid source, inspect diagnostics, repair with a version, reject stale edits, preview and publish. HTTP ASGI integration tests use the same workspace and confirm identical preview/publication results, request authorization, size/path limits, source escaping and retention behavior. Marker code proves actions are never imported by these operations.

Verification on 2026-10-22: all 86 repository tests passed; lint/format checks and package builds passed. A separate smoke test launched the real HTTP CLI on a temporary loopback port, completed an authenticated capabilities request, then stopped it. The base CLI also passed with transport imports deliberately disabled.

This establishes protocol and local adapter behavior, not testing in two external desktop AI clients or an actual LLM authoring session. Record those manual compatibility tests before advertising support. Hosted execution/isolation, remote MCP auth and live third-workflow deployment remain separate milestones.

Verified dependency APIs: MCP Python SDK 2.3.0 (`MCPServer`, stdio and structured tool results), FastAPI 0.161.0 and Uvicorn 0.54.0, pinned by `uv.lock`. References checked 2026-10-22: [official MCP server guide](https://modelcontextprotocol.io/docs/2026-07-28/develop/build-server), [Python SDK](https://github.com/modelcontextprotocol/python-sdk). Optional `authoring` dependencies leave the base validator/runtime independent of these transports.
