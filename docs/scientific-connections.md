# Local scientific connection probe

This operator-only service is the first scientific integration boundary. It reads approved custom-entity schema fields and writes scalar values through a narrow Benchling adapter. An opt-in release coordinator now connects it to Modal actions and detached Canvas dispatch through declared snapshots and state-to-field assignments. It is not exposed as arbitrary action HTTP access or through HTTP/MCP authoring tools. See [ADR 012](decisions/012-scientific-connection-broker.md).

## Configure an explicit app-level grant

Use a development app with access to a disposable test entity. Set `BENCHLING_SCIENTIFIC_CLIENT_ID` and `BENCHLING_SCIENTIFIC_CLIENT_SECRET` in the operator environment. There is no fallback to runtime or delegated management credentials. App credentials act with the app's own privileges; the listed invoking users do not establish those users' Benchling object permissions. Delegated scientific access is not implemented.

Save a private policy as `.rebeca/scientific-policy.json`, replacing every placeholder with trusted operator values:

```json
{
  "id": "development",
  "origin": "https://YOUR_TENANT.benchling.com",
  "installation": "YOUR_INSTALLATION_ID",
  "release": "YOUR_RELEASE_ID",
  "users": ["YOUR_TEST_USER_ID"],
  "enabled": true,
  "access_mode": "app",
  "entities": ["YOUR_DISPOSABLE_ENTITY_ID"],
  "read_fields": ["Measurement", "Result"],
  "write_fields": ["Result"]
}
```

Policies are operator-owned, separate from application source. Reloading policy supports disabling a connection and removing grants on subsequent calls. Do not allow an untrusted caller to supply the policy or principal. For multiple installations use separate local state directories/connection IDs; this probe is not a hosted multi-tenant service.

Read an approved field:

```sh
uv run rebeca connection --state-dir .rebeca/scientific read \
  --policy .rebeca/scientific-policy.json \
  --installation YOUR_INSTALLATION_ID --release YOUR_RELEASE_ID \
  --user YOUR_TEST_USER_ID --operation read-test-1 \
  --entity YOUR_DISPOSABLE_ENTITY_ID --field Measurement
```

The receipt includes selected values and `modified_at`. For an explicit write, save the computed scalar mapping (for example `{"Result": 8.0}`) in `.rebeca/result-values.json` and pass the observed timestamp:

```sh
uv run rebeca connection --state-dir .rebeca/scientific write \
  --policy .rebeca/scientific-policy.json \
  --installation YOUR_INSTALLATION_ID --release YOUR_RELEASE_ID \
  --user YOUR_TEST_USER_ID --operation write-test-1 \
  --entity YOUR_DISPOSABLE_ENTITY_ID --values .rebeca/result-values.json \
  --expected-modified-at OBSERVED_TIMESTAMP
```

Reusing an operation ID with the same request/policy returns its stored receipt. It does not refresh a read or retry a write. Use a new operation ID for a new read. Changed inputs or policy reject reuse. The timestamp check is a preflight, not atomic concurrency protection against other Benchling clients. Use disposable data for this probe.

## Recovery

```sh
uv run rebeca connection --state-dir .rebeca/scientific inspect development write-test-1
```

A write whose response is lost or invalid is `uncertain`; a crashed process can leave `pending`. Both block new writes to the entity through that connection. First stop the owning process and verify it cannot resume, then inspect the remote entity using approved access. Record the outcome:

```sh
uv run rebeca connection --state-dir .rebeca/scientific resolve development write-test-1 \
  --confirm-worker-stopped --acknowledge-effects \
  --note 'Stopped the owner; inspected the remote test entity and recorded the outcome.'
```

Resolution marks the receipt reviewed. It does not declare the write succeeded, repeat it or change scientific values. Reads remain available under current policy for investigation. Do not resolve an operation while its owner may still be running.

## Evidence and remaining gates

Synthetic HTTP integration checks exercise read/compute/write, field minimization, fixed endpoint/payload/authentication, replay after restart, permission and origin rejection, revocation between preflight and write, modification conflict, redirects/HTTP error redaction, and an applied write followed by HTTP 503. The latter remains uncertain and cannot be resubmitted under a new operation ID until reviewed. Fake HTTP checks do not establish live Benchling compatibility.

Live development verification passed on 2026-10-23 with the existing Optical Density measurement schema. The user approved Write access for the installed development app to a newly created synthetic-only project. Setup used the existing delegated operator login to create synthetic records; the broker used app client credentials for scientific reads/writes. It read a measurement timestamp, computed 4.0 cultivation hours relative to a fixed synthetic start time in trusted local Python, and assigned that scalar to the existing cultivation-hours field. An independent app-authenticated GET confirmed 4.0. Reopening the broker and replaying the operation returned the saved receipt without any API call; exactly one PATCH was issued for the initial broker write. The UI check caught and corrected a setup link to the wrong sample schema; the final link uses the exact schema required by the Sample field, with the result retained.

This establishes the narrow live broker path, not a Canvas/Modal scientific workflow. Computation ran in the local operator process. The approved project/app grant and synthetic fixtures remain for follow-up tests; existing schemas and pre-existing records were not modified. Tenant IDs, policy, credentials, receipts and screenshots stay in ignored private state. Next: declarative connection/effect contracts and integration with execution receipts and Modal. Keep credential-free sandbox isolation, operation deduplication and conservative recovery intact.

Verification on 2026-10-23: all 119 tests passed, including nine connection checks and the CLI read/compute/write path. Ruff lint/format checks, diff whitespace checks and source/wheel builds passed. The separate live sandbox check above verified app-authenticated read/write, remote result persistence and effect-free receipt replay.

## Release execution and Modal

The [scientific-hours example](../examples/scientific-hours/rebeca.yaml) declares its scientific read and result assignment as canonical source:

```yaml
scientific:
  action: calculate
  entity_input: measurement
  read_fields:
    - Time of measurement
  write_fields:
    Cultivation time [h]: cultivation_hours
```

The action reads `ctx.records["record"]["fields"]["Time of measurement"]`, computes elapsed hours, sets `ctx.state["cultivation_hours"]` and returns its normal text updates. The trusted coordinator, after validating/saving the output, assigns that state value to the declared field on the original entity. The action cannot redirect this write by changing its context snapshot. Access remains explicitly app-level; declarations do not grant permission.

Publish/build the example using the existing release commands. The SDK records field changes the runtime fingerprint, so rebuild older releases rather than reusing their prior images. Set the scientific credential environment variables above and create an operator policy for the resulting exact release, installation, invoking user, synthetic entity and fields. The policy needs read permission on both the source and writable result fields.

```sh
uv run --all-extras rebeca execution --state-dir .rebeca/scientific-modal run RELEASE_ID \
  --action calculate --binding scientific-test --event-id calculation-1 \
  --scientific-policy .rebeca/scientific-policy.json \
  --installation YOUR_INSTALLATION_ID --user YOUR_USER_ID \
  --inputs '{"measurement":"YOUR_ENTITY_ID","start":"2026-10-23T08:00:00Z"}'
```

For detached Canvas execution, pass `--scientific-policy .rebeca/scientific-policy.json` to `dispatch receive` and `dispatch work` with the same state directory/release/installation. The worker derives the scientific principal from the trusted signed event. See [detached dispatch](detached-dispatch.md) and [ADR 013](decisions/013-scientific-release-completion.md). These commands do not modify app configuration or create a public tunnel.

Selected snapshots and validated completion data are persisted before scientific delivery. Replaying the same event can finish a saved result without rerunning Python. Inspect connection operations using IDs derived as `identity([execution_id, "read"])` and `identity([execution_id, "write"])` from `rebeca.releases`; use the connection policy's `id`. For an uncertain write, stop its owner and review both the connection and execution receipts before explicit operator recovery. A resolved write is not silently treated as success.

Direct live evidence on 2026-10-24: the scientific-hours source was published and built into a new pinned Modal release. A fresh network-blocked sandbox computed 5 cultivation hours from the approved synthetic record snapshot. The local app-authenticated broker wrote and independently read back 5. Reopening the execution coordinator and replaying the original event returned the same saved execution receipt. Credentials remained outside Modal, and sandbox cleanup was confirmed by the existing adapter. The separate live Canvas check below also passed.

Live Canvas evidence on 2026-10-24: a fresh generic development Canvas rendered the scientific-hours form. Two real browser clicks passed signed ingress, queued execution, read the approved entity snapshot, ran the pinned Python action in separate network-blocked Modal sandboxes, assigned the scientific result, and updated the Canvas to 6 h then 7 h. The worker was stopped/restarted between clicks. Browser reload retained 7 h, and an independent app-authenticated scientific GET confirmed 7.0. All three dispatch jobs completed and all five Canvas deliveries succeeded on their first attempt. The two scientific Canvas action times were 2.044 s and 3.058 s (not full click latency). Previous webhook URL/routing were restored and verified; the inspection-disabled approved ngrok tunnel, receiver and worker were stopped. Synthetic fixtures and their approved project-only app grant remain available for follow-up tests. Private IDs, credentials, raw events and screenshots remain ignored.

Final verification for this slice: all 130 tests passed, including 11 scientific execution/completion checks. Lint, formatting, local Markdown links, whitespace checks and source/wheel builds passed. This is one explicit app-level development workflow, not general schema compatibility, user-delegated scientific authorization or hosted production readiness.
