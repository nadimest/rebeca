# Local ingress and Canvas processing

The integration layer now provides a complete locally testable path:

signed bytes → verified installation → committed inbox receipt → worker → Canvas GET → action → saved result → Canvas PATCH.

No account credentials, tenant mutation, or public endpoint are needed for the tests. Run `uv run --extra benchling python -m unittest discover -s tests -v`.

## Assembly

Ingress accepts bytes and headers against one trusted installation. create_receiver(ingress) exposes a loopback test server at /webhook and /webhook/canvas. A request returns 200 only after successful verification and inbox commit. Rejection returns 403; unavailable acceptance returns 503. It never executes actions in the request path.

Processor.process_one claims one eligible receipt, obtains current input values through the client, executes a Canvas interaction through LocalRuntime, and PATCHes the renderer output. It recursively reads section inputs and only passes declared input IDs into actions. Created events render the initial UI. Assay initialization requiring creation/resolution is explicitly failed pending a verified adapter.

Each event progresses through accepted, prepared, invoking, and patch checkpoints. Inputs are saved before invocation. Results are saved before PATCH. Transient API failures (429, 5xx, transport failures) retry up to three total attempts with backoff. PATCH retries use the saved result and do not repeat the action. Earlier pending events block later events on the same installation/Canvas to preserve update order.

Claims have a 60-second lease. Expired accepted/prepared/patch claims requeue; expired invoking claims become interrupted for reconciliation. Updates are fenced by claim attempt. The development runtime still has one owner; this is not a hosted distributed-worker implementation. A crash between an external effect and its local checkpoint cannot establish exactly-once execution.

Background submissions PATCH queued status, wait for local completion, then persist and PATCH final status. On runtime restart, interrupted jobs remain visible rather than rerun. Inbox completed means Canvas delivery completed, not that the scientific job necessarily succeeded.

## API authentication

CanvasClient binds a configured HTTPS origin and a token-provider callable. It uses GET/PATCH /api/v2/app-canvases/{id}, validates IDs, refuses redirects, bounds responses, and applies request timeouts. Plain HTTP requires explicit allow_loopback=True and a 127.0.0.1 origin, used only by tests. Client credentials and tokens are never included in inbox records.

AppCredentials is a token provider implementing /oauth/token with client_credentials and expiry caching. Supply its secrets from environment or a secrets manager. It acts as the installed app, not the interacting user's delegated identity. User-specific authorization remains a separate product decision. [Benchling authentication](https://docs.benchling.com/docs/authentication)

Canvas GET/update are stable SDK operations, and updates replace the block list. Input values are read at processing time; these are not a historical snapshot of the moment the button was pressed. This limitation needs validation with the live workflow. [Canvas guide](https://docs.benchling.com/docs/introduction-to-app-canvas), [SDK Canvas operations](https://benchling.com/sdk-docs/1.21.1/benchling_sdk.services.v2.stable.app_service.html)

## Operational limits

- The inbox is a local SQLite database; deployment requires hosted durable storage and queue adapters.
- Only one configured installation is handled by a processor; provisioning and installation routing are pending.
- The test receiver listens on loopback and is not a public deployment entrypoint.
- JWKS refresh, signature checks, and inbox commit must fit Benchling's three-second acknowledgement deadline. The warm local HTTP test passes that deadline; cold-start and live latency have not been measured.
- Terminal failure/interruption can be inspected with Inbox.inspect(receipt). No automatic replay command is introduced.
- API payload compatibility is tested against a synthetic HTTP service, not an actual tenant.

## Evidence

Tests cover acknowledgement before processing, input/action/update flow, initial rendering, background completion, duplicate delivery, inbox reopening, expired-lease recovery, saved-result delivery after recovery, queue ordering, bounded retries, credential origin/redirect boundaries, cached token refresh, tampering rejection, and refusing acknowledgement when storage is unavailable.
