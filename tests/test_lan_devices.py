import ipaddress
import json
import sqlite3
import unittest

from core import case_view, defender_events, lan_devices as ld

ARP_WIN = """
Interfaccia: 192.168.1.10 --- 0x5
  Indirizzo Internet    Indirizzo fisico      Tipo
  192.168.1.1           aa-bb-cc-00-00-01     dinamico
  192.168.1.20          de-ad-be-ef-00-02     dinamico
  192.168.1.255         ff-ff-ff-ff-ff-ff     statico
  224.0.0.22            01-00-5e-00-00-16     statico

Interfaccia: 172.20.0.1 --- 0x9
  172.20.0.2            11-22-33-44-55-66     dinamico
"""

ROUTE_WIN = """
IPv4 Route Table
Active Routes:
Network Destination        Netmask          Gateway       Interface  Metric
          0.0.0.0          0.0.0.0      172.20.0.254     172.20.0.1     35
          0.0.0.0          0.0.0.0      192.168.1.1    192.168.1.10     25
        127.0.0.0        255.0.0.0         On-link         127.0.0.1    331
"""

ARP_LINUX = """IP address       HW type     Flags       HW address            Mask     Device
192.168.1.1      0x1         0x2         aa:bb:cc:00:00:01     *        eth0
192.168.1.30     0x1         0x0         aa:bb:cc:00:00:03     *        eth0
192.168.1.40     0x1         0x2         aa:bb:cc:00:00:04     *        wlan0
"""

ROUTE_LINUX = """Iface\tDestination\tGateway \tFlags\tRefCnt\tUse\tMetric\tMask\tMTU\tWindow\tIRTT
eth0\t00000000\t0101A8C0\t0003\t0\t0\t100\t00000000\t0\t0\t0
eth0\t0001A8C0\t00000000\t0001\t0\t0\t100\t00FFFFFF\t0\t0\t0
"""

NET = ipaddress.IPv4Network("192.168.1.0/24")


def store():
    db = sqlite3.connect(":memory:")
    defender_events.ensure_schema(db)
    return db


def device(mac, ip="192.168.1.20", **extra):
    base = {"mac": mac, "ip": ip, "hostname": None, "vendor": None, "randomized": False,
            "is_gateway": False, "is_self": False, "kind": "Sconosciuto"}
    return {**base, **extra}


class ParsingTests(unittest.TestCase):
    def test_windows_arp_keeps_dynamic_entries_of_the_right_interface(self):
        self.assertEqual(
            ld.parse_arp_windows(ARP_WIN, "192.168.1.10"),
            [("192.168.1.1", "aa:bb:cc:00:00:01"), ("192.168.1.20", "de:ad:be:ef:00:02")],
        )

    def test_windows_arp_english_wording(self):
        text = "Interface: 10.0.0.2 --- 0x3\n  10.0.0.1  aa-bb-cc-00-00-09  dynamic\n"
        self.assertEqual(ld.parse_arp_windows(text, "10.0.0.2"), [("10.0.0.1", "aa:bb:cc:00:00:09")])

    def test_windows_gateway_has_lowest_metric(self):
        self.assertEqual(ld.parse_route_windows(ROUTE_WIN), "192.168.1.1")
        self.assertIsNone(ld.parse_route_windows("nothing here"))

    def test_linux_arp_only_complete_entries_of_the_interface(self):
        self.assertEqual(ld.parse_arp_linux(ARP_LINUX, "eth0"), [("192.168.1.1", "aa:bb:cc:00:00:01")])

    def test_linux_route(self):
        self.assertEqual(ld.parse_route_linux(ROUTE_LINUX), ("192.168.1.1", "eth0"))

    def test_normalize_mac(self):
        self.assertEqual(ld.normalize_mac("AA-BB-CC-DD-EE-FF"), "aa:bb:cc:dd:ee:ff")
        self.assertIsNone(ld.normalize_mac("not a mac"))
        self.assertIsNone(ld.normalize_mac("aa:bb:cc:dd:ee"))

    def test_random_mac_is_detected_by_the_local_bit(self):
        self.assertTrue(ld.is_randomized("da:a1:19:00:00:01"))   # 0xda has bit 1 set
        self.assertFalse(ld.is_randomized("a4:83:e7:00:00:01"))  # 0xa4 does not

    def test_neighbors_outside_the_subnet_or_multicast_are_dropped(self):
        self.assertTrue(ld.usable_neighbor("192.168.1.5", "aa:bb:cc:00:00:01", NET))
        self.assertFalse(ld.usable_neighbor("192.168.1.255", "aa:bb:cc:00:00:01", NET))
        self.assertFalse(ld.usable_neighbor("10.0.0.5", "aa:bb:cc:00:00:01", NET))
        self.assertFalse(ld.usable_neighbor("192.168.1.5", "01:00:5e:00:00:16", NET))
        self.assertFalse(ld.usable_neighbor("192.168.1.5", "ff:ff:ff:ff:ff:ff", NET))
        self.assertFalse(ld.usable_neighbor("garbage", "aa:bb:cc:00:00:01", NET))


class SweepLimitsTests(unittest.TestCase):
    def test_private_small_network_is_probed_without_ourselves(self):
        hosts = ld.probe_hosts(ld.Network("192.168.1.1", "192.168.1.10", 24, "eth0"))
        self.assertEqual(len(hosts), 253)
        self.assertNotIn("192.168.1.10", hosts)

    def test_public_or_huge_networks_are_never_probed(self):
        self.assertEqual(ld.probe_hosts(ld.Network("8.8.8.1", "8.8.8.8", 24, "eth0")), [])
        self.assertEqual(ld.probe_hosts(ld.Network("10.0.0.1", "10.0.0.2", 8, "eth0")), [])
        self.assertEqual(len(ld.probe_hosts(ld.Network("192.168.0.1", "192.168.0.2", 22, "eth0"))), 1021)  # /22: still allowed


class NetworkProblemTests(unittest.TestCase):
    def test_each_reason_is_explained_and_a_normal_network_has_none(self):
        self.assertIn("offline", ld.network_problem(None))
        self.assertIn("non e' privata", ld.network_problem(ld.Network("8.8.8.1", "8.8.8.8", 24, "eth0")))
        self.assertIn("limite", ld.network_problem(ld.Network("10.0.0.1", "10.0.0.2", 8, "eth0")))
        self.assertIsNone(ld.network_problem(ld.Network("192.168.1.1", "192.168.1.10", 24, "eth0")))

    def test_poll_without_a_scannable_network_stores_nothing(self):
        store = sqlite3.connect(":memory:")
        self.assertEqual(ld.poll(store, ld.Network("8.8.8.1", "8.8.8.8", 24, "eth0")), 0)


class NamesAndVendorsTests(unittest.TestCase):
    OUI = "AA-BB-CC   (hex)\t\tAcme Networks\nAABBCC     (base 16)\t\tAcme Networks\n\n11-22-33   (hex)\t\tTV Maker Ltd\n"

    def test_parse_oui_reads_only_hex_lines(self):
        self.assertEqual(ld.parse_oui(self.OUI), {"aa:bb:cc": "Acme Networks", "11:22:33": "TV Maker Ltd"})

    def test_vendor_is_unknown_for_random_macs(self):
        table = {"da:a1:19": "Someone"}
        self.assertIsNone(ld.vendor_for("da:a1:19:00:00:01", table))
        self.assertEqual(ld.vendor_for("a4:bb:cc:00:00:01", {"a4:bb:cc": "Acme"}), "Acme")

    def test_guess_kind_is_a_best_guess(self):
        self.assertEqual(ld.guess_kind("Davides-iPhone", None), "Telefono")
        self.assertEqual(ld.guess_kind("DESKTOP-AB12", None), "PC")  # Windows default name
        self.assertEqual(ld.guess_kind("espresso", None), "Sconosciuto")  # whole words only, no substrings
        self.assertEqual(ld.guess_kind("lg-webos-tv", None), "TV")
        self.assertEqual(ld.guess_kind(None, "Seiko Epson"), "Stampante")
        self.assertEqual(ld.guess_kind(None, None), "Sconosciuto")

    def test_missing_oui_file_means_no_vendors_not_a_crash(self):
        from pathlib import Path
        self.assertEqual(ld.load_oui(Path("/nonexistent/oui.txt")), {})


class OuiImportTests(unittest.TestCase):
    def test_import_accepts_a_real_looking_list_and_rejects_anything_else(self):
        import tempfile
        from pathlib import Path

        lines = "".join(f"{i:06X}".replace("", "-")[1:-1] and
                        f"{(i >> 16) & 255:02X}-{(i >> 8) & 255:02X}-{i & 255:02X}   (hex)\t\tVendor {i}\n"
                        for i in range(1500))
        with tempfile.TemporaryDirectory() as folder:
            source, target = Path(folder, "oui.txt"), Path(folder, "out", "oui.txt")
            source.write_text(lines)
            self.assertEqual(ld.import_oui(source, target), 1500)
            self.assertEqual(len(ld.load_oui(target)), 1500)
            source.write_text("<html>Accesso negato dal proxy</html>")
            with self.assertRaises(ValueError):
                ld.import_oui(source, Path(folder, "other.txt"))
            self.assertFalse(Path(folder, "other.txt").exists())


class StorageTests(unittest.TestCase):
    def test_first_scan_is_a_silent_baseline(self):
        db = store()
        new = ld.record_scan(db, [device("aa:bb:cc:00:00:01"), device("aa:bb:cc:00:00:02", "192.168.1.21")])
        self.assertEqual(new, [])
        self.assertEqual(db.execute("SELECT COUNT(*) FROM devices").fetchone()[0], 2)
        self.assertEqual(db.execute("SELECT COUNT(*) FROM cases").fetchone()[0], 0)

    def test_new_device_after_baseline_opens_one_event_only_once(self):
        db = store()
        ld.record_scan(db, [device("aa:bb:cc:00:00:01")])
        newcomer = device("aa:bb:cc:00:00:09", "192.168.1.50", hostname="stranger")
        self.assertEqual(len(ld.record_scan(db, [device("aa:bb:cc:00:00:01"), newcomer])), 1)
        self.assertEqual(ld.record_scan(db, [device("aa:bb:cc:00:00:01"), newcomer]), [])
        self.assertEqual(db.execute("SELECT COUNT(*) FROM cases WHERE kind='new_device'").fetchone()[0], 1)

    def test_a_device_that_leaves_and_returns_is_not_new(self):
        db = store()
        ld.record_scan(db, [device("aa:bb:cc:00:00:01"), device("aa:bb:cc:00:00:02")])
        ld.record_scan(db, [device("aa:bb:cc:00:00:01")])
        online = dict(db.execute("SELECT mac, online FROM devices"))
        self.assertEqual(online, {"aa:bb:cc:00:00:01": 1, "aa:bb:cc:00:00:02": 0})
        self.assertEqual(ld.record_scan(db, [device("aa:bb:cc:00:00:01"), device("aa:bb:cc:00:00:02")]), [])

    def test_known_name_and_user_labels_survive_a_scan_that_cannot_read_them(self):
        db = store()
        ld.record_scan(db, [device("aa:bb:cc:00:00:01", hostname="tv-salotto", vendor="TV Maker")])
        db.execute("UPDATE devices SET custom_name='TV salotto', custom_kind='TV'")
        ld.record_scan(db, [device("aa:bb:cc:00:00:01", ip="192.168.1.77")])
        row = db.execute("SELECT ip, hostname, vendor, custom_name, custom_kind FROM devices").fetchone()
        self.assertEqual(row, ("192.168.1.77", "tv-salotto", "TV Maker", "TV salotto", "TV"))

    def test_event_is_readable_in_the_events_tab(self):
        db = store()
        ld.record_scan(db, [device("aa:bb:cc:00:00:01")])
        ld.record_scan(db, [device("aa:bb:cc:00:00:01"),
                            device("da:a1:19:00:00:09", "192.168.1.50", randomized=True, kind="Sconosciuto")])
        observed_at, kind, evidence = db.execute("SELECT observed_at, kind, evidence FROM cases").fetchone()
        case = case_view.describe(observed_at, kind, evidence)
        self.assertEqual(case["priority"], 2)
        self.assertIn("Nuovo dispositivo in rete", case["event"])
        self.assertIn("casuale", case["outcome"])
        self.assertIn("da:a1:19:00:00:09", case["proof"])
        self.assertNotIn("sicuro", json.dumps(case, default=str).lower())


if __name__ == "__main__":
    unittest.main()
