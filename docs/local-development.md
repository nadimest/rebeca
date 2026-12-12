# Local authoring loop

No Benchling or Modal account is needed. From this checkout, use Python 3.12+ and uv:

```sh
uv sync --locked --all-extras
uv run rebeca init my-app
uv run rebeca check my-app/rebeca.yaml
uv run rebeca dev my-app/rebeca.yaml
```

Open the printed 127.0.0.1 URL. Press Say hello, then replay the last event. The click counter should not increase on replay. Stop with Ctrl+C. dev now stores state, event history, and jobs in the app's ignored .rebeca/state.sqlite3 file. Restart to recover them. Use --ephemeral for the previous in-memory behavior, or --state-db PATH for an explicit database.

For the scientific example:

```sh
uv run rebeca dev examples/plate-analysis/rebeca.yaml
```

Enter a fake plate ID, select an analysis, and run it. This uses synthetic inputs and produces a simulated result; no Benchling search or scientific analysis occurs.

The action submits a background handler with ctx.submit("run_analysis"). The inspector polls queued/running/completed/failed status. Select Simulate failure to exercise an error. Submission replay retains the original job ID. Only one active job is permitted per Canvas; other Canvases remain independent. The local dispatcher serializes action submissions for predictable state updates.

Background handlers read a snapshot of inputs/state and return text updates. They cannot mutate Canvas state or schedule nested jobs. This avoids overwriting newer state with a stale job snapshot. Jobs have the same five-second execution timeout as actions. Clean shutdown waits for them; after a crash, unfinished jobs are marked interrupted. They are not automatically retried. Inspect external effects before deliberately submitting a new event.

## App contract

rebeca.yaml owns the UI and action bindings. actions.py defines top-level functions accepting one Context argument. Handlers may be synchronous or asynchronous. Context exposes input(component_id), mutable JSON state, canvas_id, event_id, and update(**text_updates). Returned updates can only target declared text components.

State and input changes commit after a valid action result. Failed actions leave local session data unchanged; external side effects would require their own idempotency strategy. Each invocation reloads actions.py in a fresh process. Restart dev after editing the YAML definition.

Supported components: text, button, text_input, select, and entity_search. Entity searches accept a manually entered ID in the preview. Text displays literally; this preview does not emulate Benchling Markdown rendering. The shared renderer emits documented Benchling block types. [Block reference](https://docs.benchling.com/docs/app-canvas-block-reference)

## Event simulation

```sh
uv run rebeca simulate examples/hello-canvas/rebeca.yaml --events examples/hello-canvas/events.json
uv run rebeca simulate examples/plate-analysis/rebeca.yaml --events examples/plate-analysis/events.json --wait-jobs
```

Events have event_id, canvas_id, button_id, and inputs. These are normalized simulator events, not raw Benchling webhook payloads. An event list executes in order in one simulator instance. Completed events are deduplicated per Canvas; reusing an ID with different content is rejected. Every invocation starts with empty state.

The browser inspector shows state, captured logs, event data, and generated Canvas blocks. Replay returns the cached result of that event; it does not re-run the handler. Replaying an older event through the CLI reports its historical result rather than changing current state.

Use --wait-jobs for CLI job fixtures: it waits after each event and includes final snapshots. Without it, CLI simulation reports submission results but waits for workers during shutdown. simulate is in-memory by default; add --state-db PATH to preserve state across CLI runs.

One runtime can own a state database at a time. Changing the YAML definition or moving the app to another path requires a new database; migrations are not implemented. Source handler edits remain supported. Local databases contain state/input values and logs without application-level encryption and should not be committed.

## Execution boundary and limitations

dev and simulate explicitly execute the selected local project. Use trusted development code. The worker subprocess has a five-second timeout and receives only a minimal environment, but it retains the user's filesystem and network access; it is not a sandbox. Hosted customer execution must use a different execution adapter.

The preview listens only on 127.0.0.1, checks Host and Origin, and requires a per-server token for API requests. There is no public webhook endpoint. Local persistence uses a single-owner SQLite adapter; hosted storage, authenticated event ingestion, job reconciliation/retries, app dependency packaging, deployment, secrets, and live compatibility remain future work. A successful state checkpoint does not prove an external effect executed exactly once.

## Validation evidence

Forty-three automated tests cover the durable HTTP ingress/Canvas pipeline, token caching, and webhook signature/identity/rotation behavior and the authoring/runtime contract, including the authoring/runtime contract plus persisted state/event/job recovery, exclusive ownership, app/schema mismatch rejection, failed-checkpoint rollback, a real killed-process recovery, and preventing execution when its running checkpoint cannot be committed.

```sh
uv run ruff check .
uv run ruff format --check .
uv run --extra benchling python -m unittest discover -s tests -v
uv build
```

GitHub CI is configured to run lint, format, tests, example validation, and packaging on Python 3.12 and 3.13. It has not been run on GitHub yet.

Browser verification also exercised missing-input errors, successful simulated analysis, and replay without incrementing the run counter.
