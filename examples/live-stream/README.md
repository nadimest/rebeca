# Synthetic live preview

A complete REBeCA application plus a separate MJPEG media server. The server draws a changing synthetic trace at 5 fps. It reads no lab data and connects to no instruments. The application uses existing text/Markdown and button components; it adds no runtime features or dependencies to REBeCA.

## Run locally

From the repository root, start the media server in one terminal:

```sh
uv run --script examples/live-stream/server.py
```

This installs the example's pinned Pillow dependency in an isolated script environment. Open <http://127.0.0.1:8790> to see moving frames. The server accepts two simultaneous stream viewers, so close the standalone preview before opening several other previews.

In another terminal, run the existing local REBeCA development tool:

```sh
uv run rebeca check examples/live-stream/rebeca.yaml
uv run rebeca simulate examples/live-stream/rebeca.yaml --events examples/live-stream/events.json
uv run rebeca dev examples/live-stream/rebeca.yaml --port 8791 --ephemeral
```

Open <http://127.0.0.1:8791> and choose **Show live preview** to inspect the generated Markdown URL and state. The local `dev` tool deliberately shows text as plain text, so watch the moving frames on <http://127.0.0.1:8790>. **Reconnect** increments the URL’s `view` value; **Hide preview** returns to the introduction. This checks the application logic without adding video rendering to the development tool.

In a deployed Benchling Canvas, **Show live preview** displays the image, **Reconnect** opens another image connection, and **Hide preview** removes it. The media server releases that viewer when it detects disconnect. Hiding an image does not stop a camera, process, or instrument. The media server keeps running until you press Ctrl+C in its terminal.

Each connection ends after ten minutes and leaves its last frame displayed. Reconnect starts a new session. For a short lifecycle check, run the server with `--session-seconds 3`. The server also exposes `/healthz`, `/poster.jpg`, and `/stream.mjpeg`.

`ci-events.json` contains the corresponding page/state expectations for the existing isolated test path. `simulate` executes the example's trusted local action and produces the Markdown URL; it does not fetch or decode streamed frames. The workspace Design preview remains static. Neither check establishes live Benchling compatibility.

## Host it yourself

See the [streaming recipe](../../docs/live-streaming.md) for a complete HTTPS setup, deployment boundaries, private-feed considerations, and Benchling acceptance steps. The included [Dockerfile](Dockerfile) and [Caddyfile](Caddyfile) host the synthetic media without a REBeCA Cloud account.

Before building a Benchling release, replace `MEDIA_ORIGIN` in [actions.py](actions.py) with your own stable HTTPS origin. The default localhost URL is for local browser testing only. Follow the existing [build and test](../../docs/build-test.md) and [deployment](../../docs/deployments.md) procedures. Existing Canvases retain their release pins; insert a fresh Canvas to test a newly activated release.
