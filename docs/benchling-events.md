# Benchling event adapter

Install the optional integration dependency with `uv sync --locked --extra benchling`. The base SDK remains independent of it. CI installs all extras for the cryptography tests.

webhooks.receive accepts raw bytes, headers, a trusted Installation, and a JwksCache configured for that installation's app definition. The configured installation selects the key endpoint; webhook contents cannot select a host or another app's keys.

Verification uses cryptography's ECDSA/SHA-256 support for P-256 keys. It checks the exact signed body, message ID, five-minute timestamp window, and supported raw/DER signature encodings. Any matching signature/key pair succeeds, supporting overlapping keys during rotation. Headers are case-insensitive but ambiguous duplicates are rejected. [Benchling verification guide](https://docs.benchling.com/docs/webhook-verification)

JwksCache reads only the fixed HTTPS Benchling app-definition endpoint, disallows redirects, bounds the response, and applies a two-second request timeout. Keys expire after six hours. Signature mismatch may trigger refresh, rate-limited to one attempt per minute. Expired keys are not used after a failed refresh; the caller receives an error and should arrange retry. Calls are serialized for a shared cache instance. Cache behavior has been tested with an injected local loader, not a live Benchling endpoint.

Only after verification does receive parse JSON and compare tenant, installation, app definition, base URL, and feature against configured values. Duplicate JSON fields and non-JSON constants are rejected. Legacy installation-key discovery is not implemented.

## Normalized lifecycle

- created requires a Canvas ID and represents initial rendering/PATCH for the selected Canvas workflow.
- initialized requires a resource ID and may have no Canvas ID; the future processor must create/resolve that Canvas before rendering.
- interaction requires Canvas and button IDs. Input values must be retrieved separately from the Canvas API by a trusted processor; they are not inferred from the webhook payload.

These shapes follow the [Canvas guide](https://docs.benchling.com/docs/introduction-to-app-canvas). tests/fixtures/benchling contains synthetic examples, not recordings of customer events. Generic creation and homepage behavior still require live verification.

CanvasEvent.interaction(inputs) converts a verified interaction to the local runtime's event format. Its state key includes tenant, installation, and Canvas, preventing cross-installation state collisions. The webhook ID becomes the deduplication identifier. A lifecycle event cannot be converted into a button action.

## Remaining integration work

A [local receiver, durable inbox, processor, and Canvas client](ingress-pipeline.md) now connect this adapter to the runtime. Installation provisioning and hosted deployment remain pending. A deployed receiver must acknowledge within Benchling's deadline after durable acceptance; signature verification alone does not satisfy that requirement. Configure stable/suffixed routing explicitly. [Webhook setup](https://docs.benchling.com/docs/getting-started-with-webhooks)

Tests generate ephemeral signing keys and verify tampering rejection, timestamp rejection, lifecycle handling, key rotation/expiry, refresh throttling/outages, installation mismatches, malformed bodies/keys, and deduplicated interaction dispatch. Passing them establishes the local contract, not live Benchling compatibility.
