"""Serve the packaged UI on loopback without exposing a filesystem."""

from __future__ import annotations

import json
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .model import MAX_BYTES
from .presentation import respond

ROOT = Path(__file__).resolve().parent / "web"
MIME = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".woff2": "font/woff2",
    ".svg": "image/svg+xml",
    ".json": "application/json; charset=utf-8",
    ".txt": "text/plain; charset=utf-8",
}


def examples() -> list[object]:
    value: object = json.loads((ROOT / "examples.json").read_bytes())
    if not isinstance(value, list) or not value:
        raise RuntimeError("Missing bundled examples")
    return value


def preview() -> bytes:
    return respond(json.dumps(examples()[0])).encode("utf-8")


class LocalServer(ThreadingHTTPServer):
    # Several tabs can fetch multiple modules and font files concurrently.
    request_queue_size = 64


def make_server(port: int = 0) -> ThreadingHTTPServer:
    assets = {
        "/" + p.relative_to(ROOT).as_posix(): (p.read_bytes(), MIME[p.suffix])
        for p in ROOT.rglob("*")
        if p.is_file() and p.suffix in MIME
    }
    assets["/"] = assets["/index.html"]
    assets["/preview.json"] = (preview(), MIME[".json"])
    # Only one CPU-bound calculation at a time per local instance.
    slot = threading.BoundedSemaphore(1)

    class Handler(BaseHTTPRequestHandler):
        server: ThreadingHTTPServer
        timeout = 10

        def log_message(self, format: str, *args: object) -> None:
            pass

        def valid_host(self) -> bool:
            return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

        def reply(self, data: bytes, kind: str, status: int = 200) -> None:
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'",
            )
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)

        def do_GET(self) -> None:
            if not self.valid_host():
                self.send_error(403)
                return
            asset = assets.get(urlsplit(self.path).path)
            if asset is None:
                self.send_error(404)
            else:
                self.reply(*asset)

        do_HEAD = do_GET

        def do_POST(self) -> None:
            if (
                not self.valid_host()
                or self.headers.get("Origin") != f"http://{self.headers.get('Host')}"
            ):
                self.send_error(403)
                return
            if self.path != "/plan":
                self.send_error(404)
                return
            if self.headers.get_content_type() != "application/json":
                self.send_error(415)
                return
            try:
                length = int(self.headers.get("Content-Length", "-1"))
            except ValueError:
                self.send_error(400)
                return
            if not 0 <= length <= MAX_BYTES:
                self.send_error(413)
                return
            body = self.rfile.read(length)
            if not slot.acquire(timeout=6):
                self.send_error(503)
                return
            try:
                response = respond(body).encode("utf-8")
            finally:
                slot.release()
            self.reply(response, MIME[".json"])

    return LocalServer(("127.0.0.1", port), Handler)


def serve(port: int, launch: bool) -> None:
    with make_server(port) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(
            f"Раскрой · {url}\nДля остановки нажмите Ctrl+C в этом окне.",
            file=sys.stderr,
            flush=True,
        )
        if launch:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
