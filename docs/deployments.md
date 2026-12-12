# Deploy tested releases from the panel

The local project's **Deployments** tab activates, disables and rolls back tested environment releases on an existing Benchling installation/feature. Source publication, environment builds and deployment are distinct steps. Deployment allocates no action compute and never installs an app, changes a manifest, changes webhook routing or provisions credentials.

## Configure the runtime once

An operator registers a trusted installation JSON with exactly `tenant_id`, `installation_id`, `app_definition_id`, `base_url` and `feature_ids`. Keep this tenant-specific file and credentials outside source control. Configure the target with an explicit access ceiling and cumulative interaction allowance:

```sh
rebeca deployment --state-dir .rebeca/workspace target dev \
  --name Development --installation /private/path/installation.json \
  --feature rebeca_workflows --modal-app rebeca-development \
  --event-allowance 20 --user <approved-user-id>

rebeca dispatch --state-dir .rebeca/workspace receive --target dev --port 8768
rebeca dispatch --state-dir .rebeca/workspace work --target dev
```

The existing installed launcher must already route signed events to this receiver. Expose only that signed receiver using your deployment infrastructure; keep the local authoring panel on loopback. The receiver uses the existing `BENCHLING_RUNTIME_CLIENT_ID` and `BENCHLING_RUNTIME_CLIENT_SECRET`; action code never receives them. Scientific applications also need an operator-configured `--scientific-policy` with separate grants. The target's installation, feature, Modal app and policy path are immutable; policy contents can be rotated in place. Access ceilings, allowance and enabled status can be updated by repeating target configuration. One installation/feature belongs to one target.

Start the panel with the **same state directory** and your build/test allowances (see [Build & Test](build-test.md)). Runtime processes read deployment changes without restarting. Their observations in the UI are timestamps, not a claim of live connection health.

## Activate and roll back

1. Publish source, build its environment, and pass an ordered fixture test. Only releases belonging to this project, the configured Modal app and the current runtime appear as eligible. Scientific releases need a configured broker policy.
2. Open **Deployments**. Review the target, source, runtime, resource limits, dependency lock and exact successful test receipt.
3. Review users within the operator's access ceiling, add a reason, and activate. The UI confirms the exact release, target and access.
4. A new Benchling Canvas shows the shared authorized project catalog. Selecting a project pins that Canvas to the active release atomically with queue admission. Application pages, flows, subflows and state then belong to that pin.
5. To roll back, choose an earlier activated release in deployment history, review **current** access and confirm. New selections use it. Existing Canvases retain their release and state, including Canvases created on the newer release.

History and Canvas pins persist across process restarts. Changes use optimistic target/deployment versions, unique request IDs and an append-only audit record. A lost browser response offers **Recover submitted change** using the original request instead of silently creating a second change. Local CLI diagnostics are available with `rebeca deployment --state-dir .rebeca/workspace inspect <project> --target dev`.

## Disable and runtime limits

Disable blocks subsequent admission, queued execution and delivery using the current policy. Work already in flight may finish. It does not reverse remote scientific effects or restore older state. Re-enabling or rolling back does not implicitly restore historical permission grants. App-level user access is separate from Benchling object permissions and scientific broker grants.

The invocation allowance counts admitted project action/flow interactions, including navigation-only flows. Catalog rendering and project selection allocate no action sandbox. Reservations commit with the queue and survive replay/restart; concurrent admissions cannot exceed the target ceiling. These are event ceilings, not provider currency caps. Saved failed Canvas delivery can be retried separately using `rebeca dispatch ... retry-delivery <id>`; this does not rerun application code.

The shared `DeploymentService` owns review and policy changes; `DeploymentPipeline` owns dynamic routing with the existing signed ingress, queue, release execution and Canvas adapter. Browser routes use session, exact Host/Origin and CSRF checks. Authoring MCP stays static. A private managed transport can explicitly enable `releaseDeployments`; no Cloud dependency is added to self-hosting.
