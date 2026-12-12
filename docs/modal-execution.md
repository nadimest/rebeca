# Self-hosted Modal release and execution proof

This slice builds published source into a pinned Modal image, resolves public Python wheel dependencies remotely into a hash-bearing lock, and executes declared actions in fresh network-blocked sandboxes. Invocation records and per-binding state live in local SQLite outside the sandbox. It does not yet connect Modal execution to the Benchling receiver, HTTP API or MCP tools.

## Local setup

```sh
uv sync --locked --all-extras
uv run modal token new
```

Authenticate only if Modal is not already configured. Select your intended Modal profile/workspace before building. The default app name is `rebeca-development`; pass `--app` before the subcommand to use a different development app. Builds and sandbox runs incur your Modal charges. No provider token is copied into a workflow, image or release record.

Use the included scientific dependency example:

```sh
uv run rebeca workflow --state-dir .rebeca/modal-test publish \
  examples/modal-counter --id numpy-counter --name 'NumPy counter'
```

Copy the returned source `revision`, then build it:

```sh
uv run rebeca execution --state-dir .rebeca/modal-test build SOURCE_REVISION
```

Copy the returned `release_id`, then invoke twice with distinct event IDs:

```sh
uv run rebeca execution --state-dir .rebeca/modal-test run RELEASE_ID \
  --action increment --binding counter-test --event-id first

uv run rebeca execution --state-dir .rebeca/modal-test run RELEASE_ID \
  --action increment --binding counter-test --event-id second
```

Expect `Count: 1`, then `Count: 2`, with `NumPy 2.3.4` in logs. Repeating the first command returns the original first execution/result without incrementing again. CLI exit status is nonzero if an invocation did not succeed.

To run your own published counter, select its existing state directory (for example `.rebeca/local-test`), build its published source revision, then use its declared action name. Action names are keys in YAML `actions`, not arbitrary Python function names. Do not point this at an unrelated existing deployment directory by accident.

```sh
uv run rebeca execution --state-dir .rebeca/local-test build SOURCE_REVISION
uv run rebeca execution --state-dir .rebeca/local-test run RELEASE_ID \
  --action DECLARED_ACTION --binding my-counter --event-id first
```

Use `--inputs '{"input-component-id":"value"}'` when required. Only declared input components are accepted; selectors must use declared options. A binding pins one release. A new release needs a new binding; no implicit migration of code or scientific state occurs.

Inspect a durable invocation receipt by its returned `id`:

```sh
uv run rebeca execution --state-dir .rebeca/modal-test inspect EXECUTION_ID
```

This does not run the workflow again. The CLI currently imports the optional Modal adapter even for inspection.

## Release identity

A content-addressed release manifest stores protocol version, source revision, runtime source fingerprint, Python version, Modal image ID, dependency lock, app name, resource profile and configuration version. The immutable provider image is reused between invocations; packages are not installed per click. The source snapshot and runtime files are baked into the image with `copy=True`, not mounted from the current checkout at startup.

Dependency resolution uses pinned uv 0.6.16 in a separate sandbox with public network access. Only a generated requirements input is provided; it never receives project Python or private credentials. Dependencies are restricted initially to public package/version constraints with binary wheels. The final remote image build installs with `--require-hashes --only-binary=:all:`. URLs, local paths, index flags, markers, source distributions, editable installs, private repositories and custom Docker images are deferred. Python is fixed at 3.12; projects requiring another Python version are not supported by this profile.

The image ID pins the actual built environment, including the selected base. The dependency lock records hashes, but this is not a promise of bit-for-bit rebuilds of the entire base OS from a registry digest. Keep the built image and manifest available. Runtime source changes fail closed when invoking an old release from a different checkout; use the original pinned runtime rather than silently upgrading it. There is no automatic image garbage collection.

## Execution boundary and limits

- One sandbox per action; no warm sandbox per Canvas.
- CPU request 0.125 physical cores, hard limit 0.5; memory request 512 MiB, hard limit 1024 MiB.
- Action deadline 60 seconds; sandbox lifetime backstop 75 seconds and idle timeout 15 seconds.
- Action networking blocked; no secrets, workspace credentials, persistent mounts or OIDC identity token requested.
- JSON inputs/state are bounded to 256 KiB; result is validated against declared text component IDs and JSON state. Worker log capture retains the last 8,000 characters; transport output is bounded.
- Termination is requested and confirmed before a success returns. Cleanup failure prevents committing successful state.
- Measured elapsed time covers allocation through confirmed termination; it is not reconciled provider billing.

Build resolution has a 120-second command deadline and 180-second sandbox lifetime. Image builds use provider build behavior and do not yet have a REBeCA end-to-end spend/time admission policy. Do not expose this local CLI as unrestricted hosted build capacity.

The initial worker supports direct sync/async actions returning text updates. `ctx.submit` background submissions fail explicitly; detached scheduling, cancellation APIs, artifacts, secrets and external scientific API access remain later work. Existing trusted-local dev/background behavior is unchanged. Execution results are untrusted and validated before state commits.

## State, duplicates and recovery

SQLite reserves an invocation before contacting Modal and serializes state-changing events per binding. The execution ID doubles as the named Modal sandbox identifier. The provider ID is recorded as soon as creation returns. The event/request hash includes the release, action and inputs; reusing an event ID for a different request fails. Successful results and state are committed together. Replay returns the stored record, including the original state/result, rather than rerunning code.

An unresolved running execution blocks new events on that binding. Provider, action, malformed-output and cleanup failures conservatively become `interrupted` without changing committed state; interrupted executions also block new events. Process crashes can leave `running` records. No automatic replay is attempted because external effects may be ambiguous.

Recovery now has explicit CLI operations:

```sh
uv run rebeca execution --state-dir .rebeca/modal-test cancel EXECUTION_ID \
  --note 'Stopping this invocation; review any scientific effects before submitting new work'

uv run rebeca execution --state-dir .rebeca/modal-test reconcile EXECUTION_ID \
  --acknowledge-effects --note 'Confirmed termination and reviewed effects; retain prior state'
```

Cancellation commits `cancel_requested` before contacting Modal, which fences any late worker result from committing state. The adapter looks up the saved provider ID, or the unique sandbox name when allocation returned no handle. Only confirmed terminal status advances to `cancelled`. An absent lookup is not proof that allocation never happened: the binding remains blocked and cancellation/reconciliation can be repeated later. If the original worker receives its allocation after a cancellation request, it records the handle, skips action execution and cleans up its sandbox.

Reconciliation without cancellation requires `--acknowledge-effects` and a note. It does not kill a running sandbox; only an already-terminal sandbox can become `resolved` (or `cancelled` if cancellation was pending). Recovery leaves committed state unchanged and never adopts potentially lost output. A completed successful run is unchanged by a late cancel. Old cancelled/resolved event IDs still return their receipts; only distinct new events can run after resolution.

Inspection includes an audit history of requests, unresolved provider lookups and terminal resolution. Provider errors leave the binding blocked. Cleanup can use a hash-verified release manifest even if the original local runtime/source is no longer available. Tampered manifests still fail closed.

Do not delete a receipt or bypass it with a new binding to blindly retry an ambiguous effect. Terminating compute cannot undo scientific effects. A hosted scheduler still needs leases, durable dispatch and completion delivery before customer onboarding. This local coordinator is not a distributed queue or an exactly-once external execution guarantee.

Back up `releases/`, `revisions/` and `executions.sqlite3` together in the selected state directory. They may contain scientific source, state, inputs or outputs; they remain ignored by Git.

## Verification record, 2026-10-23

- Real Modal build and action execution succeeded for the existing hello counter.
- Two invocations used distinct sandboxes and preserved state from click 1 to click 2. Replaying the first event retained its original execution ID/result.
- NumPy 2.3.4 resolved into a hash-bearing lock and built into a reusable image. Two separate sandboxes returned Count: 1 and Count: 2, logged the expected NumPy version, and replay retained the first result. Measured allocation-through-cleanup times were approximately 2.20 and 1.58 seconds; these are development measurements, not an SLA or an invoice reconciliation.
- Live recovery proof located a sandbox by its unique name with no provider ID saved, confirmed termination and recorded cancellation. No scientific action ran in this recovery probe.
- Adapter cleanup uses `terminate(wait=True)` and checks terminal status. No Benchling production traffic or tenant payloads were used.
- Fake-provider tests cover state reopening, concurrent binding admission, event identity, tampered source/releases, result validation and unresolved failure handling. SDK-boundary tests verify network/secrets settings and cleanup behavior. Fakes do not establish live compatibility.

This milestone establishes CLI-level isolated execution. Hosted state/queues, a real scientific read/write integration and live Benchling button-to-Modal-to-Canvas completion remain open gates.

Official references checked against installed Modal SDK 1.6.2: [Image builds and copied files](https://modal.com/docs/sdk/py/latest/Image), [Sandbox creation/limits/termination](https://modal.com/docs/sdk/py/latest/Sandbox), [command streams](https://modal.com/docs/guide/sandbox-spawn), [network boundary](https://modal.com/docs/guide/sandbox-networking). Provider API calls remain inside `modal_adapter.py`.
