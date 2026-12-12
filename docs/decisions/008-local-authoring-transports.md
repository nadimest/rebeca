# ADR 008: Optional local HTTP and stdio MCP adapters

Status: implemented for one trusted local workspace; hosted use remains deferred.

Use the official MCP Python SDK 2.x (`MCPServer`) for stdio rather than hand-writing JSON-RPC. Use FastAPI and Uvicorn for a small versioned HTTP API. Dependencies live in the optional `authoring` extra; the base CLI and publication services do not import them. Versions and transitive dependencies are locked.

`AuthoringWorkspace` is the common operation boundary. Each request opens short-lived SQLite connections in its executing thread; transports do not share a DraftStore connection across threads. The explicitly configured state directory is a workspace authority, never a caller-supplied path. No organization/tenant authentication is claimed.

HTTP binds to loopback through the CLI and requires a random, operator-supplied bearer token for every route. Non-loopback Host and browser Origin headers are rejected. The token grants this workspace's full authoring access. There is no browser session or remote MCP auth. The MCP process obtains access by being launched by its trusted client. Neither adapter exposes deployment, execution or secret operations.

Shared input models reject unknown fields and enforce strict draft versions. HTTP maps service errors to stable status codes; MCP marks failed operations with protocol isError plus structured error data. Validation returns diagnostics without claiming code correctness. Both return capability/reference discovery and an escaped static preview. The reference reuses component field definitions from the validator; semantic binding checks remain authoritative in validation.

Publication writes source snapshots into the existing registry. It is synchronous and content-addressed. Mutation recovery uses expected versions/read-back, not a new general idempotency store. Async operation records, pagination, per-client scopes and durable idempotency belong to a future hosted contract. Limits and gaps are documented rather than implying that the local adapter completes those hosted requirements.

HTTP tests run through ASGI; MCP acceptance uses the official client and an actual stdio child process. Two desktop clients and live AI-driven authoring are manual gates still pending. No new Benchling/Modal API behavior is asserted. See [transport guide](../authoring-transports.md).
