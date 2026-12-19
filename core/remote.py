"""MEDUSA Remote: a small read-only web page to check the PC and the network from a phone.

No Qt here, so it runs on its own, like the collector (``core.detect``).  It only *reads*:
the status of this PC (psutil) and the archive written by the collector (SQLite, read-only).
It cannot close connections, stop processes or change anything.

Safety choices:
* every request needs a secret token (random, kept in ``~/.medusa/remote_token``);
* by default it listens only on this PC (127.0.0.1); reaching it from outside is an explicit choice
  (``--host``), and the README explains how to do it through a private tunnel instead of opening a port;
* the token travels in a header, never in a URL that the server would log.
"""
import argparse
import hmac
import ipaddress
import json
import os
import secrets
import socket
import sqlite3
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import psutil

from core import case_view, network_map

HOME = Path.home() / ".medusa"
DATABASE = HOME / "detect.sqlite3"
TOKEN_FILE = HOME / "remote_token"
PAGE = Path(__file__).resolve().parents[1] / "remote_web" / "index.html"
DEFAULT_PORT = 8765


def load_token(path: Path = TOKEN_FILE) -> str:
    """The access token: read it, or create it the first time (readable only by this user)."""
    if path.is_file():
        token = path.read_text(encoding="utf-8").strip()
        if len(token) >= 24:
            return token
    path.parent.mkdir(parents=True, exist_ok=True)
    token = secrets.token_urlsafe(24)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(token + "\n")
    return token


def new_token(path: Path = TOKEN_FILE) -> str:
    """Replace the token: every phone paired before stops working."""
    path.unlink(missing_ok=True)
    return load_token(path)


def tailscale_address() -> str | None:
    """This PC's Tailscale address (IPv4 in 100.64.0.0/10), or None when Tailscale is not active."""
    shared = ipaddress.ip_network("100.64.0.0/10")
    for addresses in psutil.net_if_addrs().values():
        for item in addresses:
            if item.family == socket.AF_INET:
                try:
                    if ipaddress.ip_address(item.address) in shared:
                        return item.address
                except ValueError:
                    continue
    return None


def resolve_host(name: str) -> str:
    """``tailscale`` means "the Tailscale address of this PC"; anything else is used as written."""
    if name == "tailscale":
        address = tailscale_address()
        if address is None:
            raise RuntimeError("Tailscale non risulta attivo su questo PC.")
        return address
    return name


def token_ok(given: str | None, expected: str) -> bool:
    """Constant-time comparison, so the token cannot be guessed by timing the answers."""
    return bool(given) and hmac.compare_digest(given.encode(), expected.encode())


class SpeedMeter:
    """Download/upload rate between two calls (bytes per second)."""

    def __init__(self):
        self.last = (psutil.net_io_counters(), time.monotonic())

    def read(self) -> dict:
        now, moment = psutil.net_io_counters(), time.monotonic()
        before, then = self.last
        self.last = (now, moment)
        span = max(moment - then, 1e-6)
        return {"down": max(now.bytes_recv - before.bytes_recv, 0) / span,
                "up": max(now.bytes_sent - before.bytes_sent, 0) / span}


def pc_status(meter: SpeedMeter) -> dict:
    """Facts about this PC: load, memory, disk, uptime, traffic and connection counts."""
    memory = psutil.virtual_memory()
    disk = psutil.disk_usage(Path.home().anchor or "/")
    try:
        established = sum(1 for c in psutil.net_connections(kind="inet")
                          if c.status == psutil.CONN_ESTABLISHED)
        listening = sum(1 for c in psutil.net_connections(kind="inet")
                        if c.status == psutil.CONN_LISTEN)
    except (psutil.AccessDenied, OSError):
        established = listening = None  # without administrator rights the list can be hidden
    return {
        "host": socket.gethostname(),
        "cpu": psutil.cpu_percent(interval=None),
        "memory": memory.percent,
        "disk": disk.percent,
        "uptime": int(time.time() - psutil.boot_time()),
        "speed": meter.read(),
        "established": established,
        "listening": listening,
        "at": int(time.time()),
    }


def devices_payload(database: Path) -> dict:
    """Devices of the local network, in the same shape the 3D map uses."""
    try:
        data = network_map.load(database)
    except sqlite3.Error:
        data = None
    if data is None:
        return {"available": False}
    return {"available": True, **network_map.scene_payload(data)}


def events_payload(database: Path, limit: int = 20) -> dict:
    """The newest events (cases), already written in plain words by ``case_view``."""
    try:
        cases = case_view.load_recent(database, limit)
    except sqlite3.Error:
        cases = None
    if cases is None:
        return {"available": False, "events": []}
    keys = ("time", "source", "event", "detail", "outcome")
    return {"available": True, "events": [{k: c.get(k) for k in keys} for c in cases]}


def make_handler(token, database: Path):
    """``token`` is the secret, or a function that returns the current one (so it can be renewed)."""
    meter = SpeedMeter()
    current = token if callable(token) else (lambda: token)

    class Handler(BaseHTTPRequestHandler):
        server_version = "MedusaRemote"

        def log_message(self, *args):  # keep the console quiet: nothing sensitive is printed
            pass

        def send(self, code: int, body: bytes, kind: str):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                             "connect-src 'self'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = self.path.split("?", 1)[0]
            if path == "/":  # the page itself holds no data, so it needs no token
                self.send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
                return
            routes = {"/api/status": lambda: pc_status(meter),
                      "/api/devices": lambda: devices_payload(database),
                      "/api/events": lambda: events_payload(database)}
            if path not in routes:
                self.send(404, b"{}", "application/json")
                return
            header = self.headers.get("Authorization", "")
            given = header[7:] if header.startswith("Bearer ") else None
            if not token_ok(given, current()):
                self.send(401, b'{"error":"token"}', "application/json")
                return
            self.send(200, json.dumps(routes[path]()).encode(), "application/json")

        do_POST = do_PUT = do_DELETE = do_PATCH = lambda self: self.send(405, b"{}", "application/json")

    return Handler


class RemoteService:
    """Runs the server in a background thread, so the MEDUSA window can start and stop it.

    The token is never handed out for display: the window only copies it to the clipboard.
    """

    def __init__(self, database: Path = DATABASE, token_file: Path = TOKEN_FILE):
        self.database, self.token_file = database, token_file
        self.server: ThreadingHTTPServer | None = None
        self.host = self.port = None
        self._token = None

    @property
    def running(self) -> bool:
        return self.server is not None

    def token(self) -> str:
        if self._token is None:
            self._token = load_token(self.token_file)
        return self._token

    def renew_token(self) -> None:
        self._token = new_token(self.token_file)

    def start(self, host: str, port: int = DEFAULT_PORT) -> None:
        if self.server is not None:
            return
        address = resolve_host(host)
        self.server = ThreadingHTTPServer((address, port), make_handler(self.token, self.database))
        self.host, self.port = address, port
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def stop(self) -> None:
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
            self.server = self.host = self.port = None

    def url(self) -> str | None:
        return f"http://{self.host}:{self.port}/" if self.server else None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1",
                        help="Address to listen on. Default: only this PC. Use 'tailscale' for the private tunnel "
                             "address of this PC, or 0.0.0.0 for the home Wi-Fi.")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--db", type=Path, default=DATABASE)
    parser.add_argument("--show-token", action="store_true",
                        help="Print the access token (by default it is not written on the screen).")
    args = parser.parse_args()
    token = load_token()
    try:
        host = resolve_host(args.host)
    except RuntimeError as error:
        parser.error(str(error))
    server = ThreadingHTTPServer((host, args.port), make_handler(token, args.db.resolve()))
    print(f"MEDUSA Remote in ascolto su http://{host}:{args.port}/  (sola lettura)")
    if args.show_token:
        print(f"Token di accesso: {token}")
    else:
        print("Il token di accesso e' nel file", TOKEN_FILE, "(non mostrato; usa --show-token per stamparlo).")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nMEDUSA Remote terminato.")


if __name__ == "__main__":
    main()
