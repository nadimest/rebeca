# ADR 019: Durable browser builds and isolated fixture tests

Status: implemented for the local workspace, authorized 2026-10-26. Extends ADR 009/010/014. Authoring HTTP/MCP remain static and do not acquire execution permissions.

Add a separate local compute service and browser surface. Build requests select a published revision belonging to the project and the reviewed runtime/policy version. Tests select a built release of such a revision and an ordered synthetic interaction fixture. They do not use a live scientific broker; fixture records supply scientific inputs and assignments remain local test state. Python executes only through the existing network-blocked isolated provider. No trusted-local execution fallback exists.

Operator-configured cumulative allowances for build requests and fixture events are reserved atomically before queue admission. They persist across server restarts and do not reset or refund on failure/cancellation. These are request/resource allowances, not a monetary cap on provider image builds. Configuration is operator-only; browser requests cannot select credentials, app names, local paths or resource profiles. Review shows dependencies, runtime, fixed action limits and remaining allowances. Each paid request needs explicit compute acknowledgement.

Durable operation IDs and client request IDs deduplicate network retries. Changing the payload under the same request ID fails. One active/unresolved operation per project prevents accidental overlapping work. A single workspace worker holds an OS process lock; queued operations survive restart. Running work abandoned by a dead worker becomes interrupted and is never automatically executed again. History and incremental event results survive restart. Operator review can resolve abandoned work without rerunning code or refunding reservations.

Cancellation is persisted before cleanup. Queued work cancels without allocation; active resolver/action sandboxes are terminated through the provider adapter. An image build has no verified immediate cancellation API: the current SDK image-build step may finish before cancellation is acknowledged, and its cached image is not deleted. An ambiguous provider state remains interrupted until explicitly reviewed. Completion cannot overwrite cancellation. Build phase updates and fixture event receipts are persisted, bounded and rendered as text.

Local worker ownership and SQLite are not hosted distributed scheduling. Cloud must supply durable hosted adapters and scoped compute authorization separately. Real Modal acceptance is recorded separately from provider fixtures; neither proves live Benchling compatibility.

Provider inputs checked 2026-10-26: [Image.build](https://modal.com/docs/reference/changelog) blocks until image construction completes; [Sandbox terminate/poll](https://modal.com/docs/sdk/py/latest/Sandbox) support termination confirmation and stable named sandbox lookup. No undocumented image cancellation interface is used.

Evidence: 174 public tests plus real local-browser/Modal acceptance passed. A pinned build, five-event multi-page/subflow run, intentionally failed page assertion and server restart were verified without additional operation/execution admission on restart. Provider-fixture tests cover cancellation and ambiguous worker loss. No new Benchling or hosted compatibility claim follows.
