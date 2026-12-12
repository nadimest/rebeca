# Detached release execution and Canvas delivery

The opt-in release pipeline connects verified Benchling ingress to the Modal execution service through a durable local job queue and ordered delivery outbox. The original local runtime/launcher path is unchanged. HTTP/MCP remain authoring-only.

## Process boundaries

1. The HTTP receiver verifies signature and trusted installation identity, commits to the existing inbox and acknowledges. It never waits for scientific work.
2. The release inbox processor saves Canvas input values, pins a release per Canvas/feature, and atomically inserts a dispatch job plus its initial disabled-view delivery. It marks the inbox receipt dispatched; this means queued, not scientifically complete.
3. A separate worker delivers the disabled view, then invokes the declared action through ExecutionService. It saves validated results into a final outbox delivery with the updated Canvas projection.
4. Delivery retries PATCH the saved payload without invoking Python. Work on the next event for a Canvas waits for the prior final view to be delivered.

Creation-only events are queued render jobs; they do not start sandboxes. They render from the latest stored projection when their turn arrives, so an event accepted during an action cannot overwrite the completed result with an older snapshot. Initial disabled views also refresh from the latest projection and persist that exact payload before PATCH.

The queue stores only opaque internal payloads. Benchling blocks, lifecycle handling and Canvas API calls live in `benchling_dispatch.py`; Modal calls remain in its adapter. Installation credentials are used only by CanvasClient/AppCredentials, never sent to an action sandbox.

## Development setup

Build a release first using [Modal execution](modal-execution.md). Prepare a trusted installation JSON file under ignored `.rebeca/`, matching the installed app and a verified generic Canvas feature. Do not commit the real record or credentials.

```json
{
  "tenant_id": "ten_YOUR_DEVELOPMENT_TENANT",
  "installation_id": "app_YOUR_INSTALLATION",
  "app_definition_id": "appdef_YOUR_DEFINITION",
  "base_url": "https://YOUR_TENANT.benchling.com",
  "feature_ids": ["rebeca_workflows"]
}
```

Set the installed runtime app's `BENCHLING_RUNTIME_CLIENT_ID` and `BENCHLING_RUNTIME_CLIENT_SECRET` in both process environments through your local credential setup. Existing delegated management credentials are separate and must not be substituted. Select the intended Modal profile and development app as well.

Start the receiver and inbox processor:

```sh
uv run --all-extras rebeca dispatch --state-dir .rebeca/modal-test receive \
  --installation .rebeca/installation.json --release RELEASE_ID \
  --app rebeca-development --all-users --port 8768
```

In another terminal, start the execution/delivery worker with the same directory, installation, release and access policy:

```sh
uv run --all-extras rebeca dispatch --state-dir .rebeca/modal-test work \
  --installation .rebeca/installation.json --release RELEASE_ID \
  --app rebeca-development --all-users
```

Use repeated `--user USER_ID` in place of `--all-users` to restrict access. Access is rechecked at admission, execution and delivery. These are local operator policies; keep both process configurations consistent. They do not establish the interacting user's scientific object permissions. The initial route has one default release per configured installation; it is not a multi-workflow launcher release registry yet. Existing Canvas bindings keep their original release when the default changes.

The receiver binds to loopback; Benchling needs an intentionally configured public development tunnel/hosted endpoint directed to `/webhook` or `/webhook/canvas`. This command does not create a tunnel, modify an app manifest or install/upgrade an app. Reuse the verified development lifecycle instructions and keep testing separate from customer installations.

`receive --once` processes one receipt already in the inbox without opening a server. `work --once` makes one delivery pass and one dispatch pass, so a final result may need a subsequent pass. Neither is a background scheduler service with automatic restart.

Inspect queue/delivery status:

```sh
uv run rebeca dispatch --state-dir .rebeca/modal-test inspect
```

After three unsuccessful deliveries, or a permanent Canvas/auth failure, delivery becomes `failed` and blocks later events on the same Canvas. Fix the underlying issue, then retry the stored delivery only:

```sh
uv run rebeca dispatch --state-dir .rebeca/modal-test retry-delivery DELIVERY_ID
```

For interrupted scientific work, inspection includes `execution_id` once linked. Use execution `cancel`/`reconcile` commands described in the Modal guide. After a worker crash during invocation, a pass after lease expiry links the existing execution receipt; it does not rerun code. The dispatch worker polls unresolved receipts conservatively and produces a final stopped/review view only after explicit execution resolution.

## Crash and ordering contract

Queue admission and initial delivery insertion share a transaction. A crash before the inbox checkpoint can replay admission safely with the original persisted input snapshot. Event identity rejects reuse with different inputs, Canvas context or release.

Dispatch and delivery leases last 120 seconds and use unique claim tokens. Stale claims cannot update local records. Expired dispatch claims are eligible again, but ExecutionService event identity prevents repeated scientific execution. If an action receipt is still running/interrupted/cancel-requested, dispatch defers; recovery must establish what happened. A crash after execution commits and before final outbox insertion is recovered from its stored execution result.

Canvas projection, job completion and final outbox insertion commit together. Deliveries are ordered by Canvas job and phase, not simply insertion time, so a later queued view cannot jump ahead of an earlier result. Frozen payloads retry with bounded backoff; a delivery retry never calls the executor. Completed delivery is not proof that the scientific action succeeded.

Canvas PATCH replaces blocks. This is ordered local delivery with bounded request timeouts, not an exactly-once remote transaction or a guarantee against arbitrary server-side delayed application. No new Benchling conditional-update API is assumed.

## Boundaries still pending

- Only generic created/interaction events are supported; assay initialization remains unverified and rejected.
- Input values are read when the inbox is processed, not a guaranteed snapshot at the moment of clicking.
- State, receipts, jobs and deliveries use local SQLite; this is self-hosted process separation, not horizontally scalable hosted storage.
- Invalid releases, revoked access or ambiguous actions leave work blocked/deferred for inspection. There is no automatic replay of scientific effects.
- Runtime/source pins must remain available for result rendering. Cleanup can still reconcile a hash-verified manifest after source loss, but automatic rendering after such loss is not promised.
- Live development Canvas completion is verified for the synthetic NumPy counter only; scientific record access and other installation/feature types remain unverified.
- Remote MCP execution, managed installation routing, budgets/admission quotas and scientific connection permissions remain separate gates.

## Evidence

Automated checks cover signed ingress, queue admission replay, a crash during action execution, a crash after execution commit, saved-result delivery after restart, bounded PATCH retry/manual retry, lease fencing, access restrictions, per-installation routing and multiple queued clicks/creation events. A live development check used signed synthetic ingress, the real pinned NumPy 2.3.4 Modal release, and a local fake Canvas API. Ingress completed before any invocation existed; the worker ran NumPy, an injected PATCH failure was persisted, and a restarted pipeline delivered Count: 1 from the saved result. Exactly one execution record existed for that event. Sandbox cleanup was confirmed by the execution adapter. No real Benchling Canvas was changed by this check.

Verification on 2026-10-23: all 110 repository tests passed, including nine new detached-dispatch cases. Lint, formatting, documentation links and source/wheel builds passed.

Live Benchling verification on 2026-10-23: a fresh Canvas in the development synthetic test entry rendered Count: 0. Two real browser button clicks passed signed ingress verification, invoked the pinned NumPy 2.3.4 release in two distinct Modal sandboxes, and delivered Count: 1 then Count: 2. The worker was stopped and restarted between clicks; a browser reload retained Count: 2. Three dispatch jobs completed and all five ordered Canvas deliveries succeeded on their first attempt. Action elapsed times were 2.397 s and 3.025 s (not end-to-end click latency). No scientific records were accessed. The previous development webhook URL/routing was restored and verified, and the temporary inspection-disabled ngrok tunnel, receiver and worker were stopped. Private identities, credentials, receipts and raw webhook data remain outside version control. This proves the development counter path, not general scientific permissions or hosted readiness.

## Opt-in scientific release route

Pass `--scientific-policy PATH` to both receive/work commands for a workflow with a scientific declaration. Scientific credentials remain in the local broker; the verified event supplies installation/user identity, and the Canvas binding supplies the pinned release. Read [scientific connections](scientific-connections.md) and [ADR 013](decisions/013-scientific-release-completion.md) before use. Live development verification on 2026-10-24 exercised two signed scientific Canvas clicks through Modal, scientific field writes, ordered completion, worker restart and browser reload. It did not add delegated-user scientific authorization or hosted persistence.
