# Streaming recipe verification — December 13, 2026

Scope: documentation and an optional standalone synthetic media example. No framework implementation, root dependency, runtime fingerprint, Benchling permission, or Cloud service was changed.

## Checks completed

- The schema-3 application passed `rebeca check`. The four-event local simulation completed Show → Reconnect → Hide → Show. Independent snapshot checks verified each expected page, view counters 1/2/3, and matching reconnect query values.
- The documented `uv run --script` command started the media server using its isolated Pillow dependency. Real loopback HTTP checks received 18 changing JPEG frames, validated multipart boundaries, part MIME types, byte lengths and JPEG markers, and checked the standalone page, still image and health endpoint.
- Two simultaneous stream viewers were admitted; a third received HTTP 503. HEAD did not reserve a viewer. Disconnecting viewers freed slots and allowed another connection. An unknown path returned HTTP 404.
- The Dockerfile built successfully and ran as its non-root user with the port exposed only on the host’s loopback interface. With `--session-seconds 3`, the HTTP response ended with the closing multipart boundary after three seconds and accepted a new stream afterward.
- Browser checks exercised Show/Reconnect/Hide in the existing local REBeCA development tool. That tool displayed the generated Markdown as plain text, as designed. The standalone media page rendered a 640 × 240 image; consecutive screenshots showed changing trace position and elapsed time. The instructions distinguish these two views.
- Repository Ruff lint and formatting checks passed. CI also checks the example’s application structure.

## Evidence boundaries

Earlier the same day, the separate synthetic transfer preview moved inside a real development-tenant Benchling Canvas. Its HTTPS MJPEG response delivered 77 frames over 16 seconds and reopened after disconnect. This establishes an observed use of the existing Markdown renderer, not a documented native Benchling video contract.

The new trace example was verified locally and in its container, without another Modal build or Benchling installation. Caddy hosting instructions were checked against its official automatic HTTPS and reverse-proxy streaming documentation. A public DNS/TLS deployment of this new example, independent customer installation, private-feed authorization, proxy/CDN compatibility, production capacity, and long-duration reliability were not tested.

All generated content is synthetic. Test pages, servers, and containers were stopped after verification. No paid resources were provisioned for this documentation change.
