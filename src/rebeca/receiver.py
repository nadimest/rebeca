"""Loopback HTTP integration harness; hosting and installation routing are external."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .webhooks import WebhookError


def create_receiver(ingress, port=0):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def respond(self, status, body):
            data = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            if self.path not in {"/webhook", "/webhook/canvas"}:
                self.respond(404, {"error": "Unknown webhook path"})
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 1024 * 1024:
                    raise WebhookError("Invalid webhook size")
                headers = {}
                for key, value in self.headers.items():
                    if key.lower() in headers:
                        raise WebhookError("Duplicate HTTP header")
                    headers[key.lower()] = value
                self.connection.settimeout(2)
                result = ingress.accept(self.rfile.read(size), headers)
            except (WebhookError, ValueError):
                self.respond(403, {"error": "Webhook rejected"})
                return
            except Exception:
                self.respond(503, {"error": "Webhook acceptance unavailable; retry later"})
                return
            self.respond(200, result)

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
