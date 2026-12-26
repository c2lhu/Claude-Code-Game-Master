#!/usr/bin/env python3
"""
The panel's web server: one page, its state, and a live stream of changes.

Standard library only. It answers GET, from this computer, and writes nothing.
"""

import argparse
import json
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from campaign_manager import CampaignManager
from ui_state import WATCHED, build_state

PAGE = Path(__file__).resolve().parent.parent / "ui" / "panel.html"
MARK = "gm-ui"


def _fingerprint(world_state_dir=None):
    """Changes whenever the active campaign or one of its watched files does."""
    folder = CampaignManager(world_state_dir or "world-state").get_active_campaign_dir()
    if folder is None:
        return None
    stamps = []
    for name in WATCHED:
        try:
            stat = (Path(folder) / name).stat()
            stamps.append((stat.st_mtime_ns, stat.st_size))
        except OSError:
            stamps.append(None)
    return (str(folder), *stamps)


def snapshot(world_state_dir=None) -> dict:
    """The state, or what is wrong. A file caught half-written is simply tried again."""
    for _ in range(3):
        try:
            if _fingerprint(world_state_dir) is None:
                return {"empty": True}
            return build_state(world_state_dir)
        except Exception as e:
            error = e
            time.sleep(.15)
    return {"error": f"{type(error).__name__}: {error}"}


class Handler(BaseHTTPRequestHandler):
    world_state_dir = None
    server_version = MARK

    def _send(self, body: bytes, kind: str, status: int = 200):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                         "connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        # Only a page opened as localhost: another site cannot reach in through a DNS trick.
        if self.headers.get("Host", "").rsplit(":", 1)[0] not in ("localhost", "127.0.0.1"):
            return self._send(b"localhost only", "text/plain", 403)
        path = self.path.split("?")[0]
        if path == "/":
            return self._send(PAGE.read_bytes(), "text/html; charset=utf-8")
        if path == "/state":
            return self._send(json.dumps(snapshot(self.world_state_dir)).encode(), "application/json")
        if path == "/events":
            return self._stream()
        self._send(b"not found", "text/plain", 404)

    def _stream(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        last, quiet = object(), 0.0
        try:
            while True:
                seen = _fingerprint(self.world_state_dir)
                if seen != last:
                    last, quiet = seen, 0.0
                    state = snapshot(self.world_state_dir)
                    if "error" in state:
                        last = object()         # look again, even if the file stays as it is
                    self.wfile.write(f"data: {json.dumps(state)}\n\n".encode())
                    self.wfile.flush()
                elif quiet > 15:                # notices a closed tab
                    quiet = 0.0
                    self.wfile.write(b": still here\n\n")
                    self.wfile.flush()
                time.sleep(.4)
                quiet += .4
        except (BrokenPipeError, ConnectionResetError):
            pass

    def log_message(self, *args):
        pass


class Server(ThreadingHTTPServer):
    daemon_threads = True


def make_server(port: int, world_state_dir=None) -> Server:
    handler = type("Handler", (Handler,), {"world_state_dir": world_state_dir})
    return Server(("127.0.0.1", port), handler)


def main():
    ap = argparse.ArgumentParser(description="Graphical panel")
    ap.add_argument("--port", type=int, default=8377)
    ap.add_argument("--no-open", action="store_true", help="don't open the browser")
    args = ap.parse_args()
    url = f"http://localhost:{args.port}/"
    try:
        server = make_server(args.port)
    except OSError:
        from urllib.request import urlopen
        try:
            ours = MARK in urlopen(url, timeout=2).headers.get("Server", "")
        except Exception:
            ours = False
        if not ours:
            sys.exit(f"[ERROR] Port {args.port} is taken by another program. Try --port {args.port + 1}")
        print(f"Already running: {url}")
        server = None
    if not args.no_open:
        import webbrowser
        webbrowser.open(url)
    if server:
        print(f"Panel: {url}   (Ctrl+C stops it; the game does not need it)", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print()


if __name__ == "__main__":
    main()
