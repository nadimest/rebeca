# Git commit to tested deployment

`rebeca project ci` reads an exact commit, validates it statically, optionally publishes, builds/tests through the normal durable compute queue, and activates a tested release. `--build` explicitly authorizes provider compute within preconfigured cumulative allowances. Source validation/publication alone execute no Python and allocate no provider resources.

Run on the host owning the workspace or a runner with that same local workspace available. For a separate remote CI host, use the loopback operator API over SSH forwarding. SQLite is single-host storage; do not share the state directory over a network filesystem.

First inspect the target and current deployment, then pass the versions and access policy you reviewed:

```sh
rebeca deployment --state-dir /var/lib/rebeca inspect lab-tools --target lab

rebeca project --state-dir /var/lib/rebeca ci lab-tools \
  --repository /srv/ci/lab-app --ref EXACT_COMMIT_SHA \
  --subdirectory apps/lab-tools --name 'Lab tools' \
  --publish --build --app rebeca-development \
  --events /srv/ci/lab-app/apps/lab-tools/ci-events.json \
  --deploy lab --target-version 1 --deployment-version 0 \
  --users usr_REVIEWED_USER --note 'Reviewed CI activation' \
  --request-id CI_RUN_ID --output ./release-receipt.json
```

Fixtures are an explicit synthetic JSON input, validated before mutation/compute. Use the fixture file from the checked-out exact commit if fixtures should be pinned to source; the pipeline also hashes its supplied fixture input into the retry identity. Fixtures support expected page, state and text updates and synthetic scientific snapshots. They never use a live scientific broker.

Each source/project, dependency image, runtime, build operation, test operation and activation is recorded in the receipt. Keep `--request-id` and every input unchanged when retrying the same run. Its saved operation IDs and deployment request ID avoid duplicate provider allocation/activation. Changing a ref to another commit under that request ID fails. A new request ID expresses new work and consumes new allowances. Failed/interrupted work does not automatically rerun on retry; review it before submitting new work.

The command waits up to `--timeout` seconds (default 1800). A timeout leaves its queued/running operations durable; inspect the receipt before retrying. A supervised worker can finish them. The CLI also starts a worker that acquires the normal single-owner lock when available. A process exit while it owns active provider work retains the existing conservative interruption/recovery rules.

CI refuses to overwrite draft source edited independently in the browser/MCP. Commit/reconcile those edits first. Publication is pinned to its draft version; later browser edits do not alter that immutable release. A Git source mapping remains pinned to the exact commit after CI; explicitly relink it to a moving branch for interactive sync if desired.

## Rollback and disable

All deployment mutations use the same JSON request schemas in CLI, panel and API. Save the concrete reviewed request to a file:

```json
{
  "request_id": "rollback-reviewed-run",
  "expected_target_version": 1,
  "expected_deployment_version": 2,
  "note": "Restore the reviewed previous release",
  "release_id": "PREVIOUS_64_CHARACTER_RELEASE_HASH",
  "test_id": "rebeca-op-PREVIOUS_TEST_ID",
  "users": ["usr_REVIEWED_USER"],
  "rollback_to": "deployment-PREVIOUS_CHANGE_ID"
}
```

```sh
rebeca deployment --state-dir /var/lib/rebeca rollback lab-tools \
  --target lab --request rollback.json --output rollback-receipt.json
```

`activate` accepts the same fields except `rollback_to`. `disable` accepts request ID, expected versions and note. Rollback changes future Canvas selections; existing pins and scientific side effects remain. Current access grants must be reviewed again, and an older permission grant is never restored implicitly.

## Operator API

Configure a separate random `REBECA_OPERATIONS_TOKEN`, then run:

```sh
rebeca service api --state-dir /var/lib/rebeca --port 8770
```

The API listens only on `127.0.0.1`. It requires its bearer token and rejects browser Origin requests. Keep it private; use SSH forwarding from CI. This is distinct execution authority from the static authoring HTTP/MCP API.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/v1/projects/ID/compute?revision=HASH` | Review runtime, policy and allowances. |
| POST | `/v1/projects/ID/builds` | Queue reviewed revision and compute acknowledgement. |
| POST | `/v1/projects/ID/tests` | Queue a release and ordered synthetic fixtures. |
| GET | `/v1/projects/ID/operations/OPERATION_ID` | Poll durable stage status and receipt. |
| GET | `/v1/projects/ID/deployments?target=TARGET` | Review tested releases, versions and history. |
| POST | `/v1/projects/ID/targets/TARGET/activate` | Activate an exact successful test/release pair. |
| POST | `/v1/projects/ID/targets/TARGET/rollback` | Restore a previously activated release with reviewed current access. |
| POST | `/v1/projects/ID/targets/TARGET/disable` | Disable subsequent work and delivery. |

Build/test requests include `request_id`, `expected_runtime`, `expected_policy_version`, `acknowledge_compute: true`, and either `revision` or `release_id` plus `events`. Deployment requests use the reviewed JSON fields above. Fetch/import source and publish through the existing authoring CLI/API before submitting a build.

The repository's ordinary CI remains validation/publication-only and uploads only synthetic source plus its receipt. Enabling paid deployment requires your runner's explicit target, compute policy, credentials and reviewed activation arguments. Archive release receipts separately from workspace backups; never upload the full workspace, encryption keys, credentials or production records.

A [copyable GitHub Actions workflow](../examples/ci/release.yml) runs the full command on a configured `rebeca` runner with a pinned installed runtime, reviewed versions and an environment gate. It is a manual release example until your host, runner and repository environment are configured. It never installs application code into the control-plane runtime.
