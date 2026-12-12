# Publish, deploy and run workflows

A workflow project owns `rebeca.yaml`, `actions.py`, `pyproject.toml` and supporting source files. It can live outside this repository. The examples use this same boundary; the platform does not import their actions or hard-code a workflow catalog. `pyproject.toml` must declare `project.dependencies`, including an empty list when no additional packages are needed.

Publication validates YAML and Python AST plus parses TOML without importing actions, running a build backend or installing dependencies. It snapshots non-hidden project files into a SHA-256-addressed artifact and registers that revision. Hidden files/directories, Python caches and `.pyc` files are excluded; symlinks are rejected. Keep the project source-only: non-hidden data files are included. Never put credentials, tenant data or production webhook payloads in a project. Dependency declarations and lockfiles are part of the source revision; this milestone does not build a locked dependency environment.

The registry stores workflow identities, published revisions, current deployments and installation/user access in SQLite behind `RegistryStore`. Immutable source artifacts live beside the database, outside platform source. Publication alone does not grant installation access. Deployment requires an existing published revision, explicit installation scope and an explicit user policy. The CLI is a local administrative tool, authorized through filesystem access to its state directory, not a remotely authenticated management API.

## CLI loop

Use the same state directory for publication, deployment and the receiver. These commands work from an installed open-source REBeCA distribution, without REBeCA Cloud. From a checkout, prefix commands with `uv run` (and `--extra benchling` for the signed receiver).

```sh
rebeca workflow --state-dir .rebeca/workflows publish examples/third-workflow \
  --id third --name 'Third workflow'
```

Copy the `revision` from its JSON output. Deploy it to the trusted installation configured for your receiver:

```sh
rebeca workflow --state-dir .rebeca/workflows deploy third REVISION \
  --tenant-id ten_EXAMPLE --installation-id app_EXAMPLE \
  --app-definition-id appdef_EXAMPLE --all-users
rebeca workflow --state-dir .rebeca/workflows list
rebeca launcher serve --state-dir .rebeca/workflows \
  --installation .rebeca/launcher-installation.yaml --port 8767
```

Replace `--all-users` with repeated `--user USER_ID` flags to restrict access. These are trusted Benchling user IDs, not workflow selector labels. Installation records and runtime credentials follow the [signed launcher setup](shared-launcher.md#live-test-setup). Deploying a record does not install a Benchling app or verify that its identifiers exist; the receiver separately trusts the administrator's installation record and verifies incoming signatures.

The running receiver queries deployments for its trusted tenant, installation and app definition on every routing request. Publish and deploy a third project from another terminal; a new or unbound Canvas sees it without changing the backend, restarting the receiver or updating the shared Benchling feature. A launcher already on screen must be refreshed to display new choices.

For an entirely local browser proof, deploy to `ten_preview`, `app_preview`, `appdef_preview`, then run:

```sh
rebeca launcher demo --state-dir .rebeca/workflows --port 8766
```

Open distinct `?canvas=old` and `?canvas=new` URLs at localhost:8766 for independent Canvases. Use the preview identity `ent_preview` if restricting users.

## Version proof and rollback

1. Publish and deploy the third-workflow example; open it in `old` and click Run. It displays `Third workflow revision one.`
2. Change that action's result to `Third workflow revision two.`, publish again and deploy the new revision while the receiver stays running.
3. Open the workflow in `new`. Run both: `old` retains revision one's behavior and `new` uses revision two.
4. Restart the receiver without a catalog argument. Both bindings and their action state survive; the editable project can be removed without affecting the artifacts.

Canvas bindings pin workflow ID, source revision, runtime version and configuration version. Authorization uses the current installation/user policy even for an old binding. Redeploying an earlier revision changes what new Canvases open; it does not migrate existing Canvases or their state. Missing or modified artifacts fail closed. Keep the registry, artifacts, bindings and runtime state together when backing up this local deployment.

`rebeca launcher demo CATALOG` and `serve CATALOG` remain legacy bootstrap helpers: each startup imports and deploys the catalog's current projects. Omit the catalog for registry-driven operation so restarting cannot overwrite CLI deployments. Existing binding databases and source artifacts remain usable; add a `pyproject.toml` to old projects before republishing them.

## Evidence and limits

Automated tests publish through the CLI into the database used by the same running router, deploy a third independent project, update its Python action and execute both old and new bindings. Additional integration checks send signed synthetic interactions through the inbox/processor and fake Canvas HTTP service, confirming both revisions reach Canvas PATCH. Access restrictions, cross-installation isolation, tampered artifacts, structural validation without Python execution, retries and restart recovery are covered.

These checks establish the local publish/deploy/run boundary. They do not establish a new live Benchling test. The earlier live two-workflow proof remains documented separately. No Benchling component, permission, signature or installation API was added in this milestone.

Execution still uses the trusted local subprocess and the receiver's existing Python environment. Dependency installation, customer-code isolation, durable hosted ingress, distributed workers, secret provisioning and state migration remain later work. The registry and deployment primitives are available to self-hosted open-source users; paid hosting can manage these same primitives, connections, secrets and operations. A dashboard can expose this CLI-established lifecycle later.
