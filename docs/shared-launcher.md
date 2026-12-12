# Shared workflow launcher proof

The development router lets two independent REBeCA projects share one Benchling Canvas feature. The first render offers a selector. Open binds that Canvas to a workflow and source snapshot; later interactions resolve that binding directly. No feature declaration is added when a scientist chooses a workflow.

For independent publication and deployment without restarting the receiver, use the [workflow CLI](workflow-publication.md). The catalog commands below remain explicit startup bootstrap helpers.

## Try the local browser proof

```sh
uv run rebeca launcher demo examples/shared-launcher/catalog.yaml --state-dir .rebeca/launcher-preview --port 8766
```

Open two independent Canvas instances:

- [First Canvas](http://127.0.0.1:8766/?canvas=first)
- [Second Canvas](http://127.0.0.1:8766/?canvas=second)

Choose Hello counter in one and Plate analysis in the other. The plate example accepts a synthetic ID such as `plt_synthetic`; it does not call a scientific service. Reloading or restarting the server preserves choices and local action/job state. An existing binding is immutable in this proof: use a new `canvas` query value to choose again.

The preview is local simulation, not Benchling. It uses the same renderer and workflow routing, while production-shaped integration tests additionally use signed synthetic webhook ingress, the durable inbox and real HTTP GET/PATCH against a fake service. These tests do not establish live Canvas compatibility.

## Catalog, publication and authorization

[Example catalog](../examples/shared-launcher/catalog.yaml) references existing canonical `rebeca.yaml` and `actions.py` projects. It supplies installation-local workflow IDs, display names, configuration versions, and either `users: '*'` or explicit trusted Benchling user IDs. Labels are unique within the catalog because Benchling's selector options are strings.

Registration validates declarations using AST inspection and copies non-hidden project source into a content-hashed local snapshot. Dotfiles/directories and Python caches are omitted; actions are not imported or executed. This proof runs explicitly trusted local projects and does not build dependencies or sandbox arbitrary uploaded code.

Each binding is keyed by authenticated tenant, installation, trusted app definition, feature and Canvas identity. It pins workflow ID, source hash, runtime version and configuration version. Current installation/user authorization is rechecked on later events. Missing user identity does not grant access to restricted catalog entries. Removed workflows fail closed. These local user lists are not a hosted RBAC or project-permissions implementation.

Action execution retains the existing subprocess/minimal-environment boundary. Runtime state databases are separated by Canvas and pinned deployment; control-plane OAuth credentials are not passed into actions. Editing source creates a new snapshot for new Canvases. Bound Canvases keep their original snapshot, and modified snapshots are rejected. The router is single-owner and uses local SQLite; hosted distributed storage/execution remain future adapters.

## Benchling feature preparation

The canonical outer app manifest is [benchling-manifest.yaml](../examples/shared-launcher/benchling-manifest.yaml). It declares one `CANVAS` feature, `rebeca_workflows`, at `ENTRY`, plus `v2.canvas.created` and `v2.canvas.userInteracted` subscriptions. It is separate from the source of each workflow rendered inside the container.

```sh
set -a
source .env
set +a
uv run --extra benchling rebeca launcher publish examples/shared-launcher/benchling-manifest.yaml --definition-id "$BENCHLING_LAUNCHER_DEFINITION_ID"
```

Only run publication intentionally against an unshared development version. The publisher does not merge with existing features. It validates the narrow manifest shape and uses Benchling's documented V2 beta manifest endpoint. Request encoding was verified in Benchling's published `benchling-api-client` 2.0.445: JSON request, YAML response. No guessed nested V3 feature variants are used.

Live result on 2026-10-18: version 0.1.0 of the disposable development definition accepted this manifest. Read-back confirmed the feature, location and subscriptions; V3 versions also reported 0.1.0. It is labelled `REBeCA workflow launcher (development)`. Installation was verified on 2026-10-19: V2 apps resolves exactly one installation at version 0.1.0, and its separate runtime credentials successfully obtain an app token. The two-Canvas live proof passed on 2026-10-19 (details below).

## Live test setup

The test definition has its own runtime app identity. The existing OAuth/control-plane app credentials remain unchanged. The ignored `.env` supplies `BENCHLING_RUNTIME_CLIENT_ID` and `BENCHLING_RUNTIME_CLIENT_SECRET`. This is one development app setup; hosted customers would install the provider's shared app and would not supply their own app secrets.

In Benchling's home tenant, open Feature Settings > Developer Console > Apps, select the development launcher, install version 0.1.0, and generate its client secret in settings. Save that secret only to the runtime-secret variable in the ignored `.env`.

After installation, resolve the actual installation ID from V2 apps and the app-definition ID from its reference. Configure a trusted record locally under `.rebeca`, for example:

```yaml
tenant_id: ten_EXAMPLE
installation_id: app_EXAMPLE
app_definition_id: appdef_EXAMPLE
base_url: https://YOUR-TENANT.benchling.com
feature_ids: [rebeca_workflows]
```

The installation record, actual identifiers, credentials and webhook receipts must remain outside Git. Before receiving webhooks, verify that the configured installation belongs to the known tenant and definition; do not derive trust from an incoming unsigned payload.

```sh
uv run --extra benchling rebeca launcher serve examples/shared-launcher/catalog.yaml --installation .rebeca/launcher-installation.yaml --state-dir .rebeca/launcher-live --port 8767
```

`serve` uses the runtime app credentials, signature verification and durable ingress pipeline. It binds loopback only; live Benchling needs a public HTTPS receiver, supplied by hosting or a development tunnel. Set the development definition's webhook URL to that receiver after installation and trusted configuration are ready. Suffix routing delivers Canvas events to `/webhook/canvas`, which the receiver supports. Cold-start/signature-key retrieval latency must still be measured against the acknowledgement deadline.

The live check inserted the feature twice in a disposable notebook entry, chose different workflows, invoked both actions, reloaded, restarted the receiver and checked saved bindings and inbox outcomes. It passed on 2026-10-19. Do not infer installation, tenant-sharing, permissions or live payload compatibility solely from local previews or a successful manifest write.

Sources: [Canvas](https://docs.benchling.com/docs/introduction-to-app-canvas), [block reference](https://docs.benchling.com/docs/app-canvas-block-reference), [manifest reference](https://docs.benchling.com/docs/app-manifest-reference), [manifest upload API](https://docs.benchling.com/docs/api/v2-beta/benchling-api-beta/app-definitions/put-benchling-app-definition-version-manifest).

## Live receiver checkpoint (2026-10-19)

The installed development app was matched to the known definition and runtime client ID before a trusted installation record was saved privately. Its public signing-key endpoint returned a key in approximately 0.5 seconds. The documented V3 definition PATCH accepted the temporary receiver URL with `SUFFIXED` routing; a separate GET confirmed the setting. Previous webhook settings are retained in an ignored recovery receipt. Both local and public endpoints rejected unsigned POST requests with HTTP 403. No signed Benchling delivery or Canvas write is established by these checks.

Cloudflare Quick Tunnel provisioning timed out twice. The installed ngrok client supplied a temporary HTTPS tunnel instead, with request inspection disabled. The tunnel and receiver must keep running for this URL to work; it is not a hosted deployment. Restore the previous definition webhook settings before retiring the tunnel, or update the definition to a replacement receiver.

For the live proof, a private copy of the simulated plate-analysis project uses a plain text synthetic sample ID in place of the plate search component. This avoids accessing tenant scientific records. The live catalog and source snapshot stay under ignored `.rebeca`; this variant does not establish real Benchling plate-search compatibility. The live browser test then completed both workflows successfully.

References: [V3 definition update](https://docs.benchling.com/docs/api/benchling-api/appdefinition/update), [webhook routing](https://docs.benchling.com/docs/changelog/2026/6/16), [Quick Tunnels](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/).

## Two-Canvas live result (2026-10-19)

One installation of version 0.1.0 supplied the same `REBeCA workflows` feature twice in a new synthetic notebook entry. Each inserted container required Benchling's Create button before the created signal and initial launcher appeared. Selecting Hello counter in the first replaced its launcher with the hello project. Selecting Plate analysis in the second independently rendered the synthetic-input analysis variant. No second feature or app installation was needed.

The real path passed signature verification, trusted installation matching, durable ingress, Canvas GET for interaction inputs, workflow binding, Python action execution and Canvas PATCH. The hello action displayed Click 1; the simulated asynchronous Summary job completed for a synthetic sample. Both results persisted through a page reload. After a receiver restart, the first Canvas continued to Click 2 and the second retained its completed analysis. The binding database contained exactly two bindings, one per workflow. All seven real signed deliveries (two created, five interactions) completed with no recorded error. No application code changes or verification bypasses were needed for this live run.

This establishes a narrow single-tenant generic notebook Canvas path with these components and synthetic actions. It does not establish cross-tenant installation/sharing, plate search, scientific service integration, distributed execution, or production availability. Raw webhook bodies were not saved; private identifiers, state and the proof screenshot remain under ignored `.rebeca`. The temporary receiver/tunnel remain development processes.
