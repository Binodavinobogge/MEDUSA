import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from core import dns_sinkhole as dns
from core.dns_sinkhole import IntegrationError


class FakeServer:
    """Stands in for the network: returns canned JSON by path and records requests."""
    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def __call__(self, method, url, headers, body):
        self.calls.append((method, url, headers, body))
        path = url.split("//", 1)[1].split("/", 1)[1].split("?")[0]
        reply = self.routes["/" + path]
        if isinstance(reply, Exception):
            raise reply
        return reply


ADGUARD = {
    "/control/status": {"version": "v0.107.50"},
    "/control/clients": {
        "clients": [{"name": "TV salotto", "ids": ["192.168.1.30", "aa:bb:cc:dd:ee:ff"]}],
        "auto_clients": [{"ip": "192.168.1.20", "name": "iphone-di-anna", "source": "ARP"},
                         {"ip": "192.168.1.30", "name": "samsung", "source": "ARP"}]},
    "/control/stats": {"num_dns_queries": 200, "num_blocked_filtering": 50,
                       "top_queried_domains": [{"example.com": 20}],
                       "top_blocked_domains": [{"ads.tracker.net": 9}]},
    "/control/querylog": {"data": [
        {"time": "2026-12-19T10:00:00+01:00", "client": "192.168.1.20", "client_info": {"name": "iphone"},
         "question": {"name": "ads.tracker.net"}, "reason": "FilteredBlackList"},
        {"time": "2026-12-19T10:00:01+01:00", "client": "192.168.1.20",
         "question": {"name": "example.com"}, "reason": "NotFilteredNotFound"}]},
}

PIHOLE = {
    "/api/auth": {"session": {"valid": True, "sid": "SID123"}},
    "/api/stats/summary": {"queries": {"total": 100, "blocked": 25}},
    "/api/stats/top_domains": {"domains": [{"domain": "example.com", "count": 7}]},
    "/api/network/devices": {"devices": [{"hwaddr": "aa:bb", "ips": [{"ip": "192.168.1.40", "name": "pc-marco"},
                                                                       {"ip": "192.168.1.41", "name": None}]}]},
    "/api/queries": {"queries": [
        {"time": 1766138400, "domain": "ads.net", "status": "GRAVITY", "client": {"ip": "192.168.1.40", "name": "pc"}},
        {"time": 1766138401, "domain": "ok.org", "status": "FORWARDED", "client": {"ip": "192.168.1.40", "name": None}}]},
}


class UrlTests(unittest.TestCase):
    def test_accepts_local_http_and_any_https(self):
        for url in ("http://192.168.1.2:3000/", "http://localhost:3000", "http://pi.hole", "http://adguard.lan",
                    "https://dns.example.com"):
            dns.validate_url(url)
        self.assertEqual(dns.validate_url("http://192.168.1.2:3000/"), "http://192.168.1.2:3000")

    def test_rejects_plain_http_outside_lan_and_odd_urls(self):
        for url in ("http://dns.example.com", "http://8.8.8.8", "ftp://192.168.1.2", "192.168.1.2",
                    "http://user:pw@192.168.1.2"):
            with self.assertRaises(IntegrationError, msg=url):
                dns.validate_url(url)


class AdGuardTests(unittest.TestCase):
    def setUp(self):
        self.server = FakeServer(ADGUARD)
        self.adguard = dns.connect("adguard", "http://192.168.1.2:3000", "admin", "segreta", self.server)

    def test_check_and_basic_auth(self):
        self.assertEqual(self.adguard.check(), "AdGuard Home v0.107.50")
        self.assertTrue(self.server.calls[0][2]["Authorization"].startswith("Basic "))

    def test_clients_manual_name_wins(self):
        names = self.adguard.clients()
        self.assertEqual(names["192.168.1.20"], "iphone-di-anna")
        self.assertEqual(names["192.168.1.30"], "TV salotto")

    def test_stats(self):
        stats = self.adguard.stats()
        self.assertEqual((stats.total, stats.blocked, stats.percent_blocked), (200, 50, 25.0))
        self.assertEqual(stats.top_blocked, [("ads.tracker.net", 9)])

    def test_queries_blocked_flag_and_limit(self):
        queries = self.adguard.queries(10_000, client="192.168.1.20")
        self.assertEqual([q.blocked for q in queries], [True, False])
        self.assertIn("limit=500", self.server.calls[0][1])

    def test_only_get_requests(self):
        self.adguard.check(); self.adguard.clients(); self.adguard.stats(); self.adguard.queries()
        self.assertEqual({c[0] for c in self.server.calls}, {"GET"})


class PiHoleTests(unittest.TestCase):
    def setUp(self):
        self.server = FakeServer(PIHOLE)
        self.pihole = dns.connect("pihole", "http://192.168.1.3", "", "segreta", self.server)

    def test_login_once_and_sid_header(self):
        self.pihole.stats(); self.pihole.clients()
        self.assertEqual([c[0] for c in self.server.calls].count("POST"), 1)
        self.assertEqual(self.server.calls[1][2], {"sid": "SID123"})

    def test_stats_clients_queries(self):
        stats = self.pihole.stats()
        self.assertEqual((stats.total, stats.blocked, stats.percent_blocked), (100, 25, 25.0))
        self.assertEqual(self.pihole.clients(), {"192.168.1.40": "pc-marco"})
        self.assertEqual([q.blocked for q in self.pihole.queries()], [True, False])
        self.assertTrue(self.pihole.queries()[0].time.startswith("2025-12-"))

    def test_wrong_password(self):
        server = FakeServer({"/api/auth": {"session": {"valid": False, "sid": None}}})
        with self.assertRaises(IntegrationError):
            dns.connect("pihole", "http://192.168.1.3", "", "x", server).check()

    def test_close_logs_out(self):
        self.server.routes["/api/auth"] = PIHOLE["/api/auth"]
        self.pihole.check(); self.pihole.close()
        self.assertEqual(self.server.calls[-1][0], "DELETE")


class ConfigAndNamesTests(unittest.TestCase):
    def test_config_never_contains_password(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "i.json"
            dns.save_config("adguard", "http://192.168.1.2:3000/", "admin", path)
            self.assertNotIn("pass", path.read_text().lower())
            self.assertEqual(dns.load_config(path), {"kind": "adguard", "url": "http://192.168.1.2:3000", "user": "admin"})

    def test_bad_config_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "i.json"
            path.write_text(json.dumps({"kind": "x", "url": "y"}))
            self.assertIsNone(dns.load_config(path))
            self.assertIsNone(dns.load_config(Path(tmp) / "missing.json"))

    def test_apply_names_fills_only_empty(self):
        store = sqlite3.connect(":memory:")
        from core import lan_devices
        lan_devices.ensure_schema(store)
        for mac, ip, host in (("m1", "192.168.1.20", None), ("m2", "192.168.1.21", "gia-noto")):
            store.execute("INSERT INTO devices (mac, ip, hostname, first_seen, last_seen) VALUES (?,?,?,?,?)",
                          (mac, ip, host, "t", "t"))
        filled = dns.apply_names(store, {"192.168.1.20": "iphone", "192.168.1.21": "altro", "192.168.1.99": "x"})
        self.assertEqual(filled, 1)
        self.assertEqual(store.execute("SELECT hostname FROM devices ORDER BY mac").fetchall(),
                         [("iphone",), ("gia-noto",)])


if __name__ == "__main__":
    unittest.main()
