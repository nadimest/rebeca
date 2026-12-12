"""Generate reviewable systemd/Caddy configuration without installing or starting it."""

import re
from pathlib import Path
from urllib.parse import urlsplit

from .onboarding import OnboardingService


def generate(args):
    OnboardingService(args.state_dir, public_url=args.public_url)
    hostname = urlsplit(args.public_url).hostname
    if (
        not re.fullmatch(r"[a-zA-Z0-9.-]+", hostname)
        or urlsplit(args.public_url).port not in {None, 443}
        or not re.fullmatch(r"[a-z_][a-z0-9_-]*", args.user)
        or not re.fullmatch(r"/[a-zA-Z0-9_./-]+", args.executable)
        or not re.fullmatch(r"/[a-zA-Z0-9_./-]+", str(args.state_dir.resolve()))
    ):
        raise ValueError("Use a DNS hostname, service user and absolute paths without spaces")
    # A fresh directory prevents overwriting operator-edited service configuration.
    args.output.mkdir(parents=True, exist_ok=False)
    state_dir = args.state_dir.resolve()
    extra = ""
    if args.build_allowance is not None:
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", args.modal_app):
            raise ValueError("Invalid Modal app")
        extra = f" --modal-app {args.modal_app} --build-allowance {args.build_allowance} --test-event-allowance {args.test_event_allowance}"
    unit = f"""[Unit]
Description=REBeCA self-hosted workspace and workers
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User={args.user}
Group={args.user}
WorkingDirectory={state_dir}
EnvironmentFile=/etc/rebeca/runtime.env
ExecStart={args.executable} service run --state-dir {state_dir} --public-url https://{hostname} --port {args.port} --panel-port {args.panel_port}{extra}
Restart=on-failure
RestartSec=5
KillMode=control-group
TimeoutStopSec=45
UMask=0077
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=multi-user.target
"""
    (args.output / "rebeca.service").write_text(unit)
    (args.output / "Caddyfile").write_text(f"""{hostname} {{
    @ingress path /webhook/*
    handle @ingress {{
        request_body {{
            max_size 1MB
        }}
        reverse_proxy 127.0.0.1:{args.port}
    }}
    handle {{
        respond 404
    }}
}}
""")
    (args.output / "runtime.env.example").write_text(
        "# Server-side Modal credentials; keep the real file mode 0600.\nMODAL_TOKEN_ID=\nMODAL_TOKEN_SECRET=\n"
    )
    manifest = Path(__file__).with_name("panel_assets") / "launcher-manifest.yaml"
    (args.output / "benchling-manifest.yaml").write_text(manifest.read_text())
    (args.output / "README.md").write_text(f"""# Self-hosted REBeCA

This package is configuration, not a running deployment. Use a persistent Linux host with Python 3.12+, systemd and Caddy. Install the pinned REBeCA checkout and its `authoring`, `benchling` and `modal` extras at `{args.executable}`. Create the `{args.user}` service user, `{state_dir}` (owner `{args.user}`, mode 0700), and `/etc/rebeca/runtime.env` (readable only by the service account). Set the two Modal token values there. Point the DNS hostname `{hostname}` to this host; allow inbound TCP 80/443. No tunnel is used.

Review/install `rebeca.service` in `/etc/systemd/system/` and merge `Caddyfile` into your Caddy configuration. Validate Caddy configuration with `caddy validate --config /etc/caddy/Caddyfile`, then reload Caddy. Run `systemctl daemon-reload` and `systemctl enable --now rebeca` after review. The service discovers saved connections and supervises ingress, compute and per-connection dispatch workers. Caddy supplies HTTPS and certificate renewal.

The workspace remains loopback only. Forward it with `ssh -L {args.panel_port}:127.0.0.1:{args.panel_port} your-host` and open `http://127.0.0.1:{args.panel_port}`. In Connections, follow the setup guide and use `benchling-manifest.yaml` if creating a new home-tenant app. The permanent base webhook URL is `https://{hostname}/webhook/CONNECTION_ID`; Benchling may append `/canvas`.

Configure cumulative compute allowances when starting the service (or include both allowance flags when generating this package). Use `journalctl -u rebeca` for process failures. Back up the entire workspace including `secrets/connections.key`, encrypted credentials, source/release artifacts and all SQLite databases consistently while stopped. Restoring a database without its key requires replacing credentials in Connections. Existing secrets and live tenant data must never enter Git or CI artifacts.

Stop/restart with `systemctl stop rebeca` / `systemctl restart rebeca`. Queued operations survive restart. Interrupted provider work still requires reconciliation; supervision never promises automatic replay or exactly-once scientific effects. This is a single-host deployment and requires separate host backups and availability monitoring.
""")
