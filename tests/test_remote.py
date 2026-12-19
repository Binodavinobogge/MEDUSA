"""MEDUSA Remote: token, read-only routes and payloads, all on made-up data (no network is opened to the outside)."""
import json
import sqlite3
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from contextlib import closing
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import lan_devices, remote


def make_database(path: Path) -> None:
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE devices (mac TEXT, ip TEXT, hostname TEXT, vendor TEXT, randomized INT, kind TEXT, "
                   "custom_name TEXT, custom_kind TEXT, is_gateway INT, is_self INT, online INT, last_seen TEXT)")
        db.execute("INSERT INTO devices VALUES ('aa:bb:cc:00:00:01','192.168.1.1','router',NULL,0,'Router',NULL,NULL,1,0,1,'2026-12-14')")
        db.execute("INSERT INTO devices VALUES ('aa:bb:cc:00:00:02','192.168.1.20','telefono',NULL,0,'Telefono',NULL,NULL,0,0,1,'2026-12-14')")
        db.execute("CREATE TABLE cases (id INTEGER PRIMARY KEY, observed_at TEXT, kind TEXT, evidence TEXT)")
        db.commit()


class RemoteTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.db = Path(self.dir.name) / "detect.sqlite3"
        make_database(self.db)
        self.token = "t" * 32
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), remote.make_handler(self.token, self.db))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); self.dir.cleanup()

    def request(self, path, token=None, method="GET"):
        req = urllib.request.Request(self.base + path, method=method,
                                     headers={"Authorization": f"Bearer {token}"} if token else {})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as error:
            return error.code, error.read()

    def test_api_needs_the_token(self):
        for path in ("/api/status", "/api/devices", "/api/events"):
            self.assertEqual(self.request(path)[0], 401)
            self.assertEqual(self.request(path, "wrong")[0], 401)
            self.assertEqual(self.request(path, self.token)[0], 200)

    def test_page_is_served_without_data(self):
        status, body = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn(b"MEDUSA", body)

    def test_it_is_read_only(self):
        for method in ("POST", "PUT", "DELETE", "PATCH"):
            self.assertEqual(self.request("/api/status", self.token, method)[0], 405)

    def test_unknown_path(self):
        self.assertEqual(self.request("/etc/passwd", self.token)[0], 404)

    def test_devices_and_status_content(self):
        data = json.loads(self.request("/api/devices", self.token)[1])
        self.assertTrue(data["available"])
        self.assertEqual(data["info"]["total"], 2)
        status = json.loads(self.request("/api/status", self.token)[1])
        for key in ("cpu", "memory", "disk", "uptime", "speed"):
            self.assertIn(key, status)

    def test_missing_archive_is_reported_not_crashing(self):
        self.assertEqual(remote.devices_payload(Path(self.dir.name) / "none.sqlite3"), {"available": False})
        self.assertEqual(remote.events_payload(Path(self.dir.name) / "none.sqlite3")["events"], [])

    def test_token_file_is_created_once(self):
        path = Path(self.dir.name) / "sub" / "token"
        first = remote.load_token(path)
        self.assertGreaterEqual(len(first), 24)
        self.assertEqual(remote.load_token(path), first)

    def test_token_compare(self):
        self.assertTrue(remote.token_ok("abc", "abc"))
        self.assertFalse(remote.token_ok("abd", "abc"))
        self.assertFalse(remote.token_ok(None, "abc"))
        self.assertFalse(remote.token_ok("", ""))



class FakeAddress:
    def __init__(self, address, family=2):
        self.address, self.family = address, family


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.db = Path(self.dir.name) / "detect.sqlite3"
        make_database(self.db)
        self.service = remote.RemoteService(self.db, Path(self.dir.name) / "token")

    def tearDown(self):
        self.service.stop(); self.dir.cleanup()

    def get(self, path, token):
        req = urllib.request.Request(self.service.url().rstrip("/") + path, headers={"Authorization": f"Bearer {token}"})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status
        except urllib.error.HTTPError as error:
            return error.code

    def test_tailscale_address_detection(self):
        from unittest import mock
        interfaces = {"Wi-Fi": [FakeAddress("192.0.2.10")], "Tailscale": [FakeAddress("100.64.0.7")]}
        with mock.patch("psutil.net_if_addrs", return_value=interfaces):
            self.assertEqual(remote.tailscale_address(), "100.64.0.7")
            self.assertEqual(remote.resolve_host("tailscale"), "100.64.0.7")
            self.assertEqual(remote.resolve_host("0.0.0.0"), "0.0.0.0")
        with mock.patch("psutil.net_if_addrs", return_value={"Wi-Fi": [FakeAddress("192.0.2.10")]}):
            self.assertIsNone(remote.tailscale_address())
            with self.assertRaises(RuntimeError):
                remote.resolve_host("tailscale")

    def test_start_stop_and_token_renewal(self):
        self.service.start("127.0.0.1", 0)
        self.assertTrue(self.service.running)
        self.service.port = self.service.server.server_address[1]
        old = self.service.token()
        self.assertEqual(self.get("/api/status", old), 200)
        self.service.renew_token()
        self.assertNotEqual(self.service.token(), old)
        self.assertEqual(self.get("/api/status", old), 401)
        self.assertEqual(self.get("/api/status", self.service.token()), 200)
        self.service.stop()
        self.assertFalse(self.service.running)
        self.assertIsNone(self.service.url())

    def test_token_file_is_private(self):
        import os, stat
        self.service.token()
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE((Path(self.dir.name) / "token").stat().st_mode), 0o600)


if __name__ == "__main__":
    unittest.main()
