# Build and test a project

The local panel provides **Build & Test** for published source revisions. Validation, preview, publication and authoring MCP remain static. Activation and rollback are a separate review in the project’s **Deployments** tab; see [deployment controls](deployments.md).

## Enable an operator allowance

Configure the Modal development app and cumulative request ceilings when starting the panel:

```sh
rebeca panel --state-dir .rebeca/workspace --port 8769 \
  --modal-app rebeca-development --build-allowance 3 --test-event-allowance 20
```

Use your existing Modal profile (`uv sync --extra authoring --extra modal`). The browser never chooses a provider app, credentials, local path or resource profile. Without configured allowances, the tab explains setup and cannot admit compute. Opening a project does not allocate provider resources.

Allowances persist across restarts. The numbers above are absolute ceilings, not additions on every launch. Reservations count failed and cancelled requests too and are not refunded automatically. They bound admitted build requests and fixture events, **not provider currency charges**. Image builds use the provider build system; action sandboxes use the fixed small profile (0.5 CPU limit, 1 GiB limit, 60 seconds per action event, network blocked, no platform secrets). Dependency resolution reads public wheels; arbitrary dependency URLs and project build hooks remain unsupported.

## Browser journey

Start with **Check project structure** in this view. It reports static source diagnostics and suggested behavioural cases without running Python. See [project checks](project-checks.md) for the full contract and how to choose expected results.

1. Save your source and open **Build & test**. If the saved source has no published snapshot, choose **Publish saved source…** in this view. Publication validates structure without importing actions, asks for confirmation, and returns to the build review. Source publication does not build or deploy. Previously published revisions remain selectable when the saved draft changes.
2. Open **Build & Test**, select a published revision, and review dependencies, runtime, action limits, configured app and remaining allowances.
3. Click **Build environment** and confirm that exact revision. The durable queue records progress through resolver image construction, dependency locking and application image construction. A successful build records a release with its exact resolved lock, source/runtime identity and image ID.
4. Select that release and review the sample scenario’s inputs, expected screens and assertions. **Edit events and assertions (advanced JSON)** opens the underlying fixture editor; **Restore revision’s sample scenario** resets edits explicitly. Click **Run sample scenario** and confirm the number of events. Events execute in order against private state for that test run. New test runs start with fresh state at the initial page. Controls explain missing configuration, exhausted allowances, missing releases and unresolved operations.
5. Inspect event results, pages, state, updates, flow trace, logs and assertion failures in the same tab. History includes the submitted inputs and assertions. Deliberately change an `expect_page` to another declared page to exercise a failure without changing application source.

Run details distinguish execution failures from behavioural assertion failures and show how many assertions were actually checked. With no expected values/screens, the button becomes **Run execution checks** and the confirmation explains its limited scope. For new detailed receipts, deployment requires all selected assertions to pass and an actual successful action event when the project declares Python actions. A navigation-only scenario does not check Python imports. Runtime handlers are checked after import inside the existing worker boundary; static validation never imports them.

A project may have one queued, running or unresolved operation at a time. Repeating the same request ID returns its original receipt, even after it finished; changing its payload under that ID is rejected. The browser keeps an uncertain submitted request in session storage and offers **Recover submitted request** instead of silently creating new paid work. Explicit new test runs receive new IDs and consume new event allowances.

## Fixtures

A source `ci-events.json` seeds the scenario when valid. A malformed file now produces preparation diagnostics and is not replaced with a generated event. When the file is absent, the review identifies a generated starting event with a declared button; add suitable inputs and assertions before relying on that test. Scenario edits survive refresh for the same selected revision. Selecting a different revision loads its own scenario. Supply 1–20 events with unique IDs:

```json
[
  {"event_id":"open","button_id":"fill-open","expect_page":"fill"},
  {"event_id":"review","button_id":"fill-run",
   "inputs":{"fill-plate":"synthetic-plate","fill-mode":"Full plate"},
   "expect_page":"results","expect_state":{"reviews":1}}
]
```

An event has `event_id`, `button_id`, optional `inputs`, `records`, `expect_page`, `expect_updates` and `expect_state`. Updates/state assertions compare the named keys using JSON types, without evaluating expressions. Inputs must belong to the page where the event is processed. Navigation-only flows allocate no action sandbox; each admitted event still reserves one allowance.

Scientific applications receive explicitly supplied synthetic records, for example `"records":{"record":{"fields":{"Time of measurement":"2026-10-25T12:00:00Z"}}}`. There is no live scientific broker, production connection, scientific credential or external assignment in this path. Computed assignments remain private fixture state for assertions.

## Cancellation and recovery

**Cancel operation** persists cancellation first. Queued work cancels without allocation. Active resolver/action sandboxes are terminated and late execution results cannot commit state. Modal's blocking image-build step has no verified immediate cancellation interface here: its current layer may finish before the worker acknowledges cancellation, and cached images are retained.

An exclusive OS process lock gives one local worker ownership of the queue. Queued work survives restarts. Work that was running when the owning process died becomes **interrupted**, with phase/history intact; it does not automatically rerun or spend a second allowance. Check the operation/sandbox in Modal, then enter a provider review note and explicitly resolve it. Resolving acknowledges the review; it does not rerun code, adopt a lost result or refund reservations. This conservative local recovery is not hosted distributed scheduling.

## Service boundary

The shared `ComputeService` owns source ownership checks, reviewed runtime/policy admission, durable operation identity and allowances. `ComputeWorker` owns execution orchestration; Modal SDK calls remain in the provider adapter. The browser routes are separate from static authoring:

- `GET /compute/projects/{id}?revision=HASH` — review, matching releases and operation history.
- `POST /compute/projects/{id}/builds` — pinned build request.
- `POST /compute/projects/{id}/tests` — release and synthetic events.
- `GET /compute/projects/{id}/operations/{operation}` — durable progress/result.
- `POST .../{operation}/cancel` — cancellation request.
- `POST .../{operation}/resolve` — interrupted-operation review acknowledgement.

All browser mutations use the existing session, exact Origin/Host and CSRF boundary. The optional local worker uses SQLite and an OS lock. Managed hosting requires private durable storage/worker/compute authorization adapters; external panel transports must explicitly enable `buildTests`. No Cloud dependency or execution permission is added to local authoring HTTP/MCP.
