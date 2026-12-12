# Integration spike findings

Date: 2026-10-03. Status: local authoring contract verified; live integration pending.

## Legacy audit

Located /Users/nadim/Repos/nadim/canvas-builder. The saved Rebeca project path /Users/nadim/Repos/nadim/rebeca is empty. Existing source remains unchanged; no legacy implementation was copied into this repository.

Reviewed README.md, modal/canvasling_python.py, supabase/functions/canvas-webhook/index.ts, and src/lib/canvasTypes.ts.

Useful behavior to preserve: quickly acknowledging events, separate processing, fetching Canvas input values before interaction actions, and persistent session state. These are design references, not proof of correctness in the new runtime.

Patterns to replace:

- Modal Python runner executes submitted code in a subprocess with the parent's environment. A subprocess is not the managed product's isolation boundary.
- Reviewed webhook handler parses JSON before dispatch and does not verify Benchling signatures on the inspected ingress path.
- Feature lookup starts from featureId alone; the new runtime must bind authenticated tenant/installation identity before selecting state and credentials.
- Handler requires canvasId before distinguishing event types; assay initialization may instead carry resourceId and need Canvas creation.
- Legacy APP_HOMEPAGE feature naming should not enter new manifests.

Legacy licensing and historical live fixtures still need inspection before migrating code.

## Verified platform requirements

Benchling requires a manifest and public HTTPS webhook receiver. Generic CANVAS features subscribe to created/userInteracted; ASSAY_RUN uses initialized/userInteracted. APP_HOME is a location on a CANVAS feature. Homepage creation now supplies a Canvas identifier for PATCH. The guide also contains older general creation wording; test homepage and assay creation separately before supporting both. Canvas acknowledgement must arrive within three seconds, and updates replace blocks rather than append automatically. [Canvas guide](https://docs.benchling.com/docs/introduction-to-app-canvas)

Signature verification uses the original request body, timestamp, webhook ID, and rotating public keys. The webhook ID stays the same on resend. Use a trusted configured app definition to choose verification keys, then validate installation identity. [Webhook security](https://docs.benchling.com/docs/webhook-verification)

Webhook routing may use suffixed paths or stable routing. Configure and test the actual installation setting; do not infer it from the base URL. [Webhook setup](https://docs.benchling.com/docs/getting-started-with-webhooks)

Modal supports an ASGI receiver. Its HTTP timeout does not relax Benchling's acknowledgement deadline. Cold starts, verification key retrieval, and durable handoff must fit that deadline; measure them before choosing whether ingress itself belongs on Modal. [Modal web functions](https://modal.com/docs/guide/webhooks), [request timeouts](https://modal.com/docs/guide/webhook-timeouts)

## Implemented here

- YAML version 1 with text/button components and explicit action bindings.
- Duplicate-key rejection, ID/reference validation, unknown-field rejection, and AST inspection of handler existence without importing customer code.
- Pure renderer for documented MARKDOWN and BUTTON blocks.
- Hello Canvas example and four passing test methods, including multiple malformed definitions.

This slice deliberately does not open an unauthenticated public receiver or call customer services. Rendered blocks have not yet been accepted by a live tenant.

## Next live experiment

1. Select development tenant, app definition/installation, and Modal workspace; configure secrets locally without committing values.
2. Implement a trusted-installation record and raw-body signature verification using the Benchling SDK helper after inspecting its current implementation.
3. Provision durable event acceptance and a separate processor; measure acknowledgement under cold and warm conditions. Define behavior when handoff fails.
4. Use an APP_HOME Canvas with this example. PATCH initial blocks and change status after a verified button interaction.
5. Capture sanitized fixtures, replay a webhook, force processing failure, and record recovery and timings.

No live deployment, Benchling installation, credential access, or tenant mutation occurred during this slice.
