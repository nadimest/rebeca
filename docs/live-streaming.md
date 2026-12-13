# Live images and streaming in Canvas

Use an existing REBeCA text/Markdown component to show an MJPEG image served by a separate HTTPS media server. This recipe is for live plots, instrument views, or a sequence of video frames. The [working example](../examples/live-stream/README.md) includes synthetic moving data, a REBeCA application, and self-hosting files. It adds no framework features.

**Compatibility is experimental.** MJPEG playback has been observed in a real development-tenant Benchling Canvas on December 13, 2026. Benchling's [App Canvas block reference](https://docs.benchling.com/docs/app-canvas-block-reference) documents Markdown blocks and button webhooks, but does not specify MJPEG or a native video block. Check your own tenant and browser before relying on this technique. The new synthetic example has separate local verification; it has not been installed in an independent customer's tenant.

## How the connection works

```mermaid
sequenceDiagram
    participant Scientist
    participant Canvas as Benchling Canvas
    participant Rebeca as REBeCA action runtime
    participant Media as Your HTTPS media server
    Scientist->>Canvas: Show preview
    Canvas->>Rebeca: Button interaction webhook
    Rebeca-->>Canvas: Markdown containing the stream URL
    Canvas->>Media: Browser requests the image URL
    loop While the connection remains open
        Media-->>Canvas: Next JPEG frame
    end
    Scientist->>Canvas: Hide preview or leave the screen
    Canvas--xMedia: Browser disconnects
```

REBeCA actions return promptly. The media server owns the long HTTP response and sends `multipart/x-mixed-replace` with one `image/jpeg` part per frame. Subsequent frames need no Canvas API update. The browser viewing Benchling must be able to reach the media origin; making it reachable only from the REBeCA worker is insufficient.

The image is ordinary Markdown:

```markdown
![Live preview](https://media.example.org/stream.mjpeg)

[Open preview](https://media.example.org/) · [Still image](https://media.example.org/poster.jpg)
```

In REBeCA, use `type: text` and either put that Markdown in `text` or bind it to a state key written by an action. The example's [definition](../examples/live-stream/rebeca.yaml) and [action](../examples/live-stream/actions.py) show the complete schema-3 application. Its action only constructs a URL; it opens no sockets and starts no server. Pillow belongs to the standalone media service and is not an application action dependency.

The example's **Reconnect** button changes a non-secret `view` query value, forcing a new image request. **Hide preview** removes the image; disconnect cleanup releases the viewer. Actual instrument start/stop commands require their own approved integration and authorization. Avoid running a media server inside a REBeCA action: isolated actions are network-blocked, bounded invocations rather than persistent HTTP services.

## Run the working example locally

Follow the [example's two-terminal instructions](../examples/live-stream/README.md). No Benchling, Modal, Cloud, or camera account is needed for this local check. The service generates 640 × 240 JPEG frames at 5 fps, allows two concurrent stream viewers, closes each stream after ten minutes, and releases slots on disconnect or error. These are small-demo limits, not a production capacity claim. A third stream receives HTTP 503; opening the standalone preview and a Canvas uses two viewers.

The local `rebeca dev` tool shows Markdown as plain text. Use it to inspect generated URLs and state, and view moving frames on the standalone media page. This recipe does not change local preview rendering.

For fixed animations, an animated image avoids holding a streaming connection. MJPEG provides image frames; it does not add audio, seeking, full video controls, WebRTC, HLS, or arbitrary HTML to Canvas. Offer an external player link when those are needed.

## Self-host behind HTTPS

Run the media service separately from REBeCA's operator panel and webhook service. The included server is a small synthetic demonstration using Python's HTTP server, with no authentication. Publish only its synthetic content as provided. For private feeds, supply an authenticated media gateway and review the access model described below.

One setup is a host you control with Docker, Caddy, a public hostname, and ports 80/443 available for HTTPS. Domain, hosting, TLS renewal, updates, uptime, and bandwidth remain the operator's responsibility. The setup needs no REBeCA Cloud service or subscription.

From the repository root on that host:

```sh
docker build -t rebeca-live-stream examples/live-stream
docker run -d --name rebeca-live-stream --restart unless-stopped \
  -p 127.0.0.1:8790:8790 rebeca-live-stream
```

The container listens on port 8790 internally; only the host's loopback interface exposes it. It runs as a non-root user and has no mounted credentials or lab files. Alternatively, run `uv run --script examples/live-stream/server.py` under your process supervisor, retaining the default loopback binding.

Install [Caddy using its official instructions](https://caddyserver.com/docs/install). Point the DNS for a hostname you own, such as `media.example.org`, to the host. Replace the example hostname in [Caddyfile](../examples/live-stream/Caddyfile), then load that file through your Caddy service. For a foreground test with Caddy installed on the same host:

```sh
caddy run --config examples/live-stream/Caddyfile --adapter caddyfile
```

The configuration is deliberately small:

```caddyfile
media.example.org {
    reverse_proxy 127.0.0.1:8790
}
```

Caddy manages HTTPS for qualifying public hostnames; see its [automatic HTTPS requirements](https://caddyserver.com/docs/automatic-https). Keep the upstream streaming response unbuffered. Caddy flushes responses with unknown content length immediately by default. Its `flush_interval -1` setting also changes early-disconnect cancellation, so it is unnecessary for this example. See [Caddy streaming behavior](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy#streaming). Check any additional proxy/CDN for buffering, caching, response time limits, and compression that delays frames. A container platform must support long-lived HTTP responses and an idle timeout longer than the interval between frames.

Open `https://YOUR_MEDIA_HOST/` from the same browser/network that will view Benchling. Confirm the trace moves, `/poster.jpg` loads, `/healthz` returns `ok`, and the stream reconnects. Temporary tunnel URLs are useful for short local experiments but expire; use a stable hostname in a published application.

## Connect your Benchling application

1. Replace `MEDIA_ORIGIN` in the example's `actions.py` with `https://YOUR_MEDIA_HOST`, without a trailing slash. Keep credentials out of application source.
2. Validate and simulate the application. Then use the existing [build/test](build-test.md), [connection](connections-onboarding.md), and [deployment](deployments.md) procedures for your installation. This recipe changes no Benchling permissions or webhook verification.
3. Insert a fresh Canvas on the tested, activated release. Existing Canvases retain their previous release and URLs; activation does not update them automatically.
4. Check **Show live preview**, moving frames, **Reconnect**, **Hide preview**, and the external/still-image links in Benchling. Test after a page reload and after the service's session limit. Viewing the image in another tab alone does not establish Canvas compatibility.

The reference media server is public synthetic content. The current REBeCA Cloud preview does not run arbitrary user media servers or supply a general streaming service; self-host this example or use a media service you operate.

## Private feeds and operation

A browser image request does not automatically carry the Benchling webhook's identity or your backend's authorization header. A media URL must have its own access policy. For private content, use a short-lived URL scoped to the authorized stream/session and issued by a trusted backend, or another browser-compatible authenticated gateway. Scope and verify access on the media host. Treat signed URLs as bearer credentials: keep them out of source, logs, screenshots, and exported examples. This synthetic server implements none of that authorization and should not receive private lab content.

Use a normal Canvas interaction to renew an expired URL. Reconnection and URL expiry can affect an open stream differently; have the gateway enforce a maximum session duration and revocation policy as well as expiry for new requests. Removing an image closes its browser connection, which is not an instrument-stop command.

Choose frame size/rate, viewer limits, deadlines, and egress limits for the workload. At an average 20 KB per JPEG and 5 fps, one viewer transfers about 360 MB per hour, excluding overhead. Keep an operational timeout, release resources when clients disappear, and provide a still image or external link when playback fails. The example does not automatically retry, collect recordings, retain frames, or provide an uptime guarantee.

## Verification scope

The existing synthetic transfer stream was observed moving inside a real development-tenant Canvas. A live HTTPS check received 77 JPEG frames over 16 seconds, beyond its first animation cycle, and reopened after disconnect. Those observations support the MJPEG approach, not every tenant, browser, proxy, or private authentication configuration.

For the standalone example, maintainer checks cover static application validation, local action/navigation simulation, HTTP frame changes and MIME framing, viewer limits, disconnect cleanup, and finite-session closure. No new isolated Modal build or independent Benchling installation is claimed. See the [verification record](verification/2026-12-13-streaming-recipe.md).
