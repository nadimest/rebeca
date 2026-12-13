# /// script
# requires-python = ">=3.12"
# dependencies = ["Pillow==12.3.0"]
# ///
"""Standalone synthetic MJPEG example; separate from REBeCA's action runner."""

import argparse
import io
import math
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from PIL import Image, ImageDraw

BOUNDARY = b"rebeca-example-frame"
FPS = 5
PAGE = b"""<!doctype html><html lang="en"><meta charset="utf-8">
<title>REBeCA streaming example</title>
<h1>Synthetic live preview</h1>
<p>This is generated demonstration data. No camera or instrument is connected.</p>
<img src="/stream.mjpeg" alt="Synthetic live trace" width="640" height="240">
<p><a href="/">Reconnect</a> | <a href="/poster.jpg">Still image</a></p>
<p>Two simultaneous viewers; each connection closes after ten minutes by default.</p>
</html>"""


def jpeg_frame(elapsed):
    """Replace this function with an approved frame source for your own service."""
    image = Image.new("RGB", (640, 240), "#f2f5fd")
    draw = ImageDraw.Draw(image)
    draw.text((20, 15), "REBeCA | synthetic live trace", fill="#183db1")
    draw.text(
        (20, 35), f"Elapsed {elapsed:.1f} s | 5 frames/s | demonstration only", fill="#525c64"
    )
    draw.rounded_rectangle((20, 65, 620, 215), radius=8, fill="white", outline="#c8d3e9")
    points = [(x, 140 + 48 * math.sin((x - 30) / 45 - elapsed * 2)) for x in range(30, 611)]
    draw.line(points, fill="#183db1", width=3)
    x, y = points[-1]
    draw.ellipse((x - 6, y - 6, x + 6, y + 6), fill="#00746e")
    output = io.BytesIO()
    image.save(output, format="JPEG", quality=75)
    return output.getvalue()


class MediaServer(ThreadingHTTPServer):
    def __init__(self, address, session_seconds=600):
        super().__init__(address, MediaHandler)
        self.started = time.monotonic()
        self.session_seconds = session_seconds
        self.viewers = threading.BoundedSemaphore(2)


class MediaHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        # Do not log request URLs: real deployments may use signed media URLs.
        pass

    def do_GET(self):
        self.respond(send_body=True)

    def do_HEAD(self):
        self.respond(send_body=False)

    def send_headers(self, status, content_type, length=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store, no-transform")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "cross-origin")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Connection", "close")
        if length is not None:
            self.send_header("Content-Length", str(length))
        self.end_headers()
        self.close_connection = True

    def respond(self, *, send_body):
        self.connection.settimeout(3)
        path = urlsplit(self.path).path
        if path == "/stream.mjpeg":
            return self.stream(send_body)
        if path == "/":
            content, kind = PAGE, "text/html; charset=utf-8"
        elif path == "/poster.jpg":
            content, kind = jpeg_frame(time.monotonic() - self.server.started), "image/jpeg"
        elif path == "/healthz":
            content, kind = b"ok\n", "text/plain"
        else:
            self.send_error(404)
            return
        self.send_headers(200, kind, len(content))
        if send_body:
            try:
                self.wfile.write(content)
            except (BrokenPipeError, ConnectionResetError, TimeoutError):
                pass

    def stream(self, send_body):
        if not send_body:
            self.send_headers(200, "multipart/x-mixed-replace; boundary=" + BOUNDARY.decode())
            return
        if not self.server.viewers.acquire(blocking=False):
            self.send_headers(503, "text/plain", 0)
            return
        try:
            self.send_headers(200, "multipart/x-mixed-replace; boundary=" + BOUNDARY.decode())
            deadline = time.monotonic() + self.server.session_seconds
            next_frame = time.monotonic()
            while time.monotonic() < deadline:
                frame = jpeg_frame(time.monotonic() - self.server.started)
                self.wfile.write(
                    b"--"
                    + BOUNDARY
                    + b"\r\nContent-Type: image/jpeg\r\nContent-Length: "
                    + str(len(frame)).encode()
                    + b"\r\n\r\n"
                    + frame
                    + b"\r\n"
                )
                self.wfile.flush()
                next_frame += 1 / FPS
                time.sleep(max(0, min(next_frame, deadline) - time.monotonic()))
            self.wfile.write(b"--" + BOUNDARY + b"--\r\n")
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            pass
        finally:
            self.server.viewers.release()


def session_length(value):
    seconds = int(value)
    if not 1 <= seconds <= 600:
        raise argparse.ArgumentTypeError("Choose 1 to 600 seconds")
    return seconds


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8790)
    parser.add_argument("--session-seconds", type=session_length, default=600)
    args = parser.parse_args()
    with MediaServer((args.host, args.port), args.session_seconds) as server:
        print(f"Synthetic media server: http://{args.host}:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
