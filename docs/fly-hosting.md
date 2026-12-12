# Personal Fly workspace

> Historical maintainer deployment record. The public `fly.toml` uses `rebeca-your-name` placeholders. Set your own unique Fly app name, public origin, Modal app, volume, and credentials before adapting these commands. The recorded `rebeca-nadim` installation is not a shared service.

**Paused 2026-10-31:** the user requested local development with ngrok. The personal `rebeca-nadim` machine is stopped, autostart is disabled and restart policy is `no`; its volume and secrets are retained. [Local setup](connections-onboarding.md#local-development-with-ngrok) is the active development path. The deployment instructions below describe how hosting was established, not a request to resume it.

This repository deploys the independent REBeCA workspace to the **personal** Fly organization as `rebeca-nadim`, at `https://rebeca-nadim.fly.dev`. It is a single-operator installation, separate from REBeCA Cloud's multi-organization identity/database adapters.

## Deployment

The root `Dockerfile`, `.dockerignore` and `fly.toml` define the image and persistent single-Machine runtime. Deploy from this folder:

```sh
flyctl config validate --strict
flyctl deploy --app rebeca-nadim --config fly.toml --remote-only --ha=false --yes
flyctl status --app rebeca-nadim
flyctl checks list --app rebeca-nadim
```

The app must belong to `personal`. It uses an encrypted 1 GB `rebeca_data` volume in Stockholm (`arn`), mounted at `/data`, with scheduled snapshots. Never scale this SQLite workspace to two independent Machines/volumes. Autostop is disabled so queue workers remain available. Immediate deployments briefly interrupt service; provider actions retain the existing conservative recovery rules.

## Operator access

The browser challenges for HTTP Basic sign-in before it can obtain any workspace session. Username: `operator`. The generated password is saved locally in the ignored, mode-0600 `.rebeca/fly/operator.env`; open that file privately to copy the password. The deployed value is held in Fly Secrets. No credential value is included in this guide, image or Git.

HTTPS, exact public Host/Origin, CSRF and Secure/HttpOnly/SameSite session cookies protect browser operations. Refresh the home page to renew an expired eight-hour browser session. Password rotation uses a new app-specific secret and the usual `flyctl secrets import --app rebeca-nadim` stdin flow. Do not put passwords in command arguments, URLs, logs or build args.

`/_health` is a process health check, not a Benchling connection check. `/webhook/CONNECTION_ID` and its `/canvas` and `/lifecycle` suffixes use the signed Benchling adapter independently of the browser login. Everything else requires operator authentication. Remote MCP is not configured by exposing this workspace.

## Workspace and providers

The deployed workspace starts fresh on `/data/workspace`; local tenant databases, credentials and production payloads are never uploaded as image context. Use Connections to register an installation and obtain its stable webhook URL. Follow [the onboarding guide](connections-onboarding.md) for Benchling's install/access steps and real Canvas acceptance.

No unrelated app's Modal or Benchling credentials are reused. The intended personal Modal workspace is `nadim-morhell`, environment `main`, with a dedicated `rebeca-nadim` app. The existing personal REBeCA token is installed only as `MODAL_TOKEN_ID` and `MODAL_TOKEN_SECRET` in Fly Secrets; neither is passed to action sandboxes or image builds.

`fly.toml` sets `REBECA_MODAL_APP`, `REBECA_BUILD_ALLOWANCE=10` and `REBECA_TEST_EVENT_ALLOWANCE=100`. The supervisor requires all three settings and both credential variables before enabling compute. It applies policy through the operation service before starting workers. Reservations and policy version persist on the volume; restarting does not replenish allowances. These are cumulative request/event limits, **not a monetary cap**. Adjust the explicit limits and redeploy when more work is authorized. Connections displays the remaining limits and defaults new installations to the configured Modal app.

For a fresh installation, supply the intended Modal token through `flyctl secrets import --app rebeca-nadim --stage` using stdin, then deploy. Never include secret values in shell arguments or `fly.toml`. Service users require a shared workspace and the Team/Enterprise plan; this personal deployment uses the existing user token. See [Modal service users](https://modal.com/docs/guide/service-users) and [environment selection](https://modal.com/docs/guide/environments), checked 2026-10-28. Rotating or revoking that personal token also affects this deployment.

Benchling connection setup and real Canvas acceptance remain separate from successful hosting and Modal compute.

Source, publications, release manifests, operation receipts and private connection keys persist on the volume. Back up the complete workspace consistently; scheduled volume snapshots alone are not a tested restore procedure. Use `flyctl logs --app rebeca-nadim` for process failures and the panel for application receipts. Avoid collecting raw production webhook bodies.

## Live verification — 2026-10-28

Deployed successfully in the verified `personal` organization, with one started `arn` Machine and the encrypted persistent volume. Fly health checks pass. Live HTTPS checks passed the Basic login challenge, authenticated workspace/bootstrap, Secure/HttpOnly/SameSite session cookie, cookie-only denial, missing-CSRF denial and foreign-Origin denial. A synthetic starter was created and statically validated without executing its actions; its source remained identical across a deployment and explicit Machine restart. The synthetic project was then archived. The final hosted JavaScript asset is served correctly.

Subsequent Modal setup passed a real hosted image build and two isolated counter actions in personal workspace `nadim-morhell`, app `rebeca-nadim`. The returned text and state advanced from click 1 to click 2. Repeating the fixture request returned the existing receipt. An explicit Fly Machine restart preserved both operation/execution receipts, policy version 1 and reservations: one build and two fixture events, leaving **9 builds and 98 test events**. The synthetic project was then archived. No Benchling request or scientific record was involved.

The private local receipts are `.rebeca/fly/deployment-receipt.json` and `.rebeca/fly/modal-receipt.json`; neither contains credentials. The latter records the release, pinned image, operation IDs and synthetic results. The public regression suite passes 210 tests. Real Canvas compatibility, TLS certificate renewal and complete backup restoration remain separate operational acceptance checks.
