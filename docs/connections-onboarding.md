# Connect Benchling and keep it running

The self-hosted workspace now has a **Connections** setup form. It saves installation details and private runtime credentials, then verifies access. You do not need an installation JSON file, private script or database edit. A host operator still supplies the infrastructure and Modal compute policy once.

## Local development with ngrok

Run the tunnel to the webhook receiver, with inspection disabled:

```sh
ngrok http http://127.0.0.1:8768 --inspect=false
```

Copy its HTTPS origin, then start the supervised local workspace in another terminal:

```sh
rebeca service run --state-dir .rebeca/local-test \
  --public-url https://YOUR_NGROK_HOST \
  --modal-app rebeca-development --build-allowance 10 --test-event-allowance 100
```

Open `http://127.0.0.1:8769` and select **Connections**. The ngrok origin is used automatically in each generated webhook URL. Only the receiver is tunneled; the panel stays private. Keep both processes running. If the tunnel URL changes, restart the service with the new origin and copy the new connection webhook URL into Benchling. The personal Fly deployment is paused while this local journey is developed.

## Persistent host setup (later)

Use a permanent Linux host and DNS hostname. Generate reviewable systemd and Caddy files:

```sh
rebeca service package --state-dir /var/lib/rebeca \
  --public-url https://YOUR_WEBHOOK_HOSTNAME --output ./rebeca-host \
  --executable /opt/rebeca/.venv/bin/rebeca --user rebeca \
  --modal-app rebeca-development --build-allowance 10 --test-event-allowance 100
```

The package includes a launcher manifest and installation instructions. It creates configuration files only. Install a pinned REBeCA distribution with `authoring`, `benchling` and `modal` extras. Follow the generated README for the service user, private Modal environment, DNS, Caddy and systemd. Caddy exposes webhook paths; it never exposes the operator panel. Persistent disk and consistent backups are required. Installation and reboot/certificate renewal acceptance must be performed on the destination host.

For an already configured HTTPS reverse proxy, run the supervisor directly:

```sh
rebeca service run --state-dir /var/lib/rebeca \
  --public-url https://YOUR_WEBHOOK_HOSTNAME \
  --modal-app rebeca-development --build-allowance 10 --test-event-allowance 100
```

The receiver listens on loopback port 8768 and panel on 8769; use `--port` / `--panel-port` to change them. The allowance flags configure cumulative limits; lowering them below existing reservations fails. Omit both flags to retain existing policy. Keep Modal credentials in the service environment. The supervisor discovers new Connections entries and restarts failed workers with backoff. An interrupted provider allocation still requires review through the existing recovery services.

Forward the loopback panel with `ssh -L 8769:127.0.0.1:8769 YOUR_HOST`, then open `http://127.0.0.1:8769`. A standalone local panel can show a configured webhook origin with `rebeca panel --public-url https://YOUR_WEBHOOK_HOSTNAME`; that flag alone starts no receiver or dispatch worker.

## User journey

1. Install the shared app through Benchling's supplied install URL, or download the launcher manifest in Connections, create the app in Developer Console → Apps, and install its version from Version History. Install/share URLs come from Benchling.
2. Grant the app the project/data access it needs in Benchling's App Workspace → Access.
3. In REBeCA, open **Connections → Add a new connection**. In the dialog, enter a **name**, **Benchling URL**, **app client ID** and **app client secret**. Click **Connect Benchling**. If several installed shareable apps are visible, choose the REBeCA launcher by name. REBeCA generates its connection ID and discovers the installation/definition identifiers.
4. Copy the displayed webhook URL into the Benchling Developer Console. It includes a generated path such as `/webhook/connection-…`. Benchling may append `/canvas` or `/lifecycle`. Insert a new **REBeCA workflows** Canvas in a notebook. The first valid signed delivery finishes setup and pins the tenant identity automatically. Pending setup cannot dispatch actions.
5. Expand **Connection diagnostics** to verify access/webhook reachability, inspect process observations, or optionally check read access to a disposable Canvas. Authentication and metadata checks do not prove Canvas write access or scientific-object permissions.
6. Create a project, publish, build and test its environment, then activate the tested release from **Deployments**. Return to the Benchling Canvas, open the project and use an action. Confirm a signed Canvas delivery and completed Canvas update. Existing Canvases retain their release pins.

Copy the **entire** generated URL. It does not need to end in `/webhook`: the connection ID is part of the receiver address. Both **Stable** (all messages to the exact URL) and **Suffixed** (Benchling appends `/canvas` or `/lifecycle`) are supported. Do not append another `/webhook` or add suffixes yourself. The receiver classifies supported Stable messages only after verifying their signature, then checks the full selected installation scope.

A `403` means the request reached the receiver but failed its signature, payload, scope or route checks. The response includes a fixed diagnostic `code`, and Connections shows the last delivery attempt and a safe explanation. Verification-key lookup failures return `503` so they can be retried. No request bodies, signature headers or exception details are recorded. A test that lacks a valid supported app-signal envelope cannot complete setup; use a fresh real Canvas for the full acceptance check.

The real Canvas action/update is the live acceptance gate. Fixtures and endpoint reachability do not substitute for it. Unverified lifecycle notices never provision anything: only the already selected app definition's keys can authenticate the exact selected installation and URL, then learn its tenant ID.

**Access and usage limits** is an optional section on a saved connection. All installation users are allowed initially, with project access reviewed separately at deployment. The operator's Modal app is selected automatically. **Total action limit** defaults to 20 as a development safeguard: each admitted action consumes one slot, including failed actions. Opening a Canvas, selecting a project and checking an exhausted limit consume none. Navigation buttons within a project consume one slot, like other admitted project interactions. The count persists across restart; it is not a price or monetary cap. Change the limit or restrict users later in settings. Previously configured restrictions/limits remain in force.

The project picker shows the connection's shared remaining interaction allowance. Exhausted interactions return a friendly **Limit reached** screen through the normal durable delivery path, without invoking application code or reserving another slot. The screen preserves the current page, validated inputs and state. After an administrator raises the cumulative limit in Connections, **Check limit again** restores the saved page without running the interrupted action; the user submits it explicitly. Replayed webhook events reuse the same notice. Limits are shared across all deployed projects on that connection, so the picker is a point-in-time reading.

## Diagnose a connection

| Observation | Next action |
| --- | --- |
| Missing credentials | Save the installed app's client ID and secret. |
| Credentials rejected | Check tenant URL, app activation/archive status and secret rotation. |
| Insufficient permissions | Have an app admin review Access; retry with the intended disposable Canvas. |
| Installation/resource unavailable | Check the selected app, visibility and tenant capability. A 404 alone cannot identify which failed. |
| HTTPS unreachable / different endpoint | Check DNS, certificate, reverse proxy and the shown webhook URL. |
| Receiver or worker stopped | Check the systemd service and `journalctl -u rebeca`. Observations expire after 15 seconds. |
| Waiting for signed webhook | Check the installed manifest/subscriptions and webhook route, then insert a new Canvas. |
| No completed Canvas update | Check delivery receipts, app permissions and the deployment's user/access policy. |

Use **Edit name / credentials** to rename a connection or rotate credentials. Leave both credential fields blank to retain the current values. The runtime reloads replacements without restarting. Credentials and their local encryption key must stay out of Git and CI artifacts; back up the complete workspace consistently while stopped. A missing key requires restoring it or replacing credentials.

Hosted multi-organization provisioning and key management remain separate from this single-host operator model. See [ADR 023](decisions/023-local-development-and-simple-connections.md) and [ADR 021](decisions/021-connections-and-self-hosted-operation.md) for evidence and limits.
