import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from core import case_view, defender_events, file_monitor as fm

ZONE = """[ZoneTransfer]
ZoneId=3
ReferrerUrl=https://example.org/page?token=SECRET
HostUrl=https://cdn.example.com/files/setup.exe?sig=ALSOSECRET
"""


def store():
    db = sqlite3.connect(":memory:")
    defender_events.ensure_schema(db)
    return db


class ParsingTests(unittest.TestCase):
    def test_zone_identifier_keeps_hosts_and_drops_urls(self):
        zone = fm.parse_zone_identifier(ZONE)
        self.assertEqual(zone, {"zone_id": 3, "origin_host": "cdn.example.com",
                                "referrer_host": "example.org"})
        self.assertNotIn("SECRET", json.dumps(zone))

    def test_zone_identifier_garbage(self):
        self.assertEqual(fm.parse_zone_identifier(""), {})
        self.assertEqual(fm.parse_zone_identifier("ZoneId=abc\nHostUrl=nonsense"), {})

    def test_signer_name(self):
        self.assertEqual(fm.signer_name("CN=Microsoft Corporation, O=Microsoft, C=US"),
                         "Microsoft Corporation")
        self.assertEqual(fm.signer_name('CN="Acme, Inc.", O=Acme'), "Acme, Inc.")
        self.assertIsNone(fm.signer_name(None))
        self.assertIsNone(fm.signer_name("O=NoCommonName"))

    def test_interesting_types(self):
        for name in ("a.exe", "b.PS1", "c.lnk", "d.iso", "e.zip"):
            self.assertTrue(fm.interesting(Path(name)), name)
        for name in ("a.txt", "b.png", "c.pdf", "noext"):
            self.assertFalse(fm.interesting(Path(name)), name)


class WatcherTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self._tmp.name)
        self.watcher = fm.FileWatcher([("Download", self.folder)])

    def tearDown(self):
        self._tmp.cleanup()

    def test_existing_files_are_only_learned(self):
        (self.folder / "old.exe").write_bytes(b"x")
        self.assertEqual(self.watcher.poll(), [])
        self.assertEqual(self.watcher.poll(), [])
        self.assertEqual(self.watcher.poll(), [])

    def test_new_file_is_reported_once_it_is_stable(self):
        self.watcher.poll()
        (self.folder / "new.exe").write_bytes(b"MZ")
        self.assertEqual(self.watcher.poll(), [])  # first sight: maybe still being written
        self.assertEqual(self.watcher.poll(), [(self.folder / "new.exe", "Download")])
        self.assertEqual(self.watcher.poll(), [])  # not reported again

    def test_file_still_growing_waits(self):
        self.watcher.poll()
        target = self.folder / "big.zip"
        target.write_bytes(b"1")
        self.watcher.poll()
        target.write_bytes(b"12")  # grew between polls
        self.assertEqual(self.watcher.poll(), [])
        self.assertEqual(len(self.watcher.poll()), 1)

    def test_uninteresting_files_are_ignored(self):
        self.watcher.poll()
        (self.folder / "notes.txt").write_text("hi")
        self.watcher.poll()
        self.assertEqual(self.watcher.poll(), [])

    def test_changed_content_is_reported_again(self):
        target = self.folder / "tool.exe"
        target.write_bytes(b"v1")
        self.watcher.poll()
        target.write_bytes(b"version two")
        self.watcher.poll()
        self.assertEqual(len(self.watcher.poll()), 1)

    def test_file_removed_before_stable_is_dropped(self):
        self.watcher.poll()
        target = self.folder / "tmp.exe"
        target.write_bytes(b"x")
        self.watcher.poll()
        target.unlink()
        self.assertEqual(self.watcher.poll(), [])
        self.assertEqual(self.watcher.pending, {})

    def test_a_burst_is_spread_over_several_polls(self):
        self.watcher.poll()
        for i in range(fm.MAX_PER_POLL + 3):
            (self.folder / f"f{i}.exe").write_bytes(b"x")
        self.watcher.poll()
        self.assertEqual(len(self.watcher.poll()), fm.MAX_PER_POLL)
        self.assertEqual(len(self.watcher.poll()), 3)

    def test_missing_folder_does_not_break(self):
        watcher = fm.FileWatcher([("Gone", self.folder / "nope")])
        self.assertEqual(watcher.poll(), [])
        self.assertEqual(watcher.poll(), [])


class DescribeAndStoreTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "setup.exe"
        self.path.write_bytes(b"MZ-test")

    def tearDown(self):
        self._tmp.cleanup()

    def describe(self, status="NotSigned", signer=None, zone=None):
        return fm.describe_file(
            self.path, "Download",
            signature_reader=lambda _: (status, signer),
            zone_reader=lambda _: zone or {},
        )

    def test_evidence_has_the_facts(self):
        evidence = self.describe(zone={"zone_id": 3, "origin_host": "cdn.example.com"})
        self.assertEqual(evidence["name"], "setup.exe")
        self.assertEqual(evidence["type"], "Programma")
        self.assertEqual(evidence["size"], 7)
        self.assertEqual(len(evidence["sha256"]), 64)
        self.assertEqual(evidence["signature"], "NotSigned")
        self.assertEqual(evidence["origin_host"], "cdn.example.com")

    def test_signature_only_asked_for_signable_types(self):
        asked = []
        reader = lambda p: asked.append(p) or ("Valid", "X")
        for name, expected in (("a.exe", True), ("b.lnk", False), ("c.zip", False)):
            path = Path(self._tmp.name) / name
            path.write_bytes(b"x")
            fm.describe_file(path, "Download", signature_reader=reader, zone_reader=lambda _: {})
            self.assertEqual(path in asked, expected, name)

    def test_vanished_file_gives_nothing(self):
        self.path.unlink()
        self.assertIsNone(self.describe())

    def test_same_file_version_is_stored_once(self):
        db = store()
        evidence = self.describe()
        self.assertEqual(fm.store_files(db, [evidence]), 1)
        self.assertEqual(fm.store_files(db, [evidence]), 0)
        self.assertEqual(db.execute("SELECT count(*) FROM cases WHERE kind='new_file'").fetchone()[0], 1)

    def test_a_new_version_of_the_same_path_is_a_new_event(self):
        db = store()
        fm.store_files(db, [self.describe()])
        self.path.write_bytes(b"MZ-different-and-longer")
        self.assertEqual(fm.store_files(db, [self.describe()]), 1)

    def test_poll_end_to_end(self):
        db = store()
        folder = Path(self._tmp.name) / "dl"
        folder.mkdir()
        watcher = fm.FileWatcher([("Download", folder)])
        self.assertEqual(fm.poll(db, watcher), 0)
        (folder / "app.exe").write_bytes(b"MZ")
        fm.poll(db, watcher)
        self.assertEqual(fm.poll(db, watcher), 1)
        kind, raw = db.execute("SELECT kind, evidence FROM cases").fetchone()
        self.assertEqual(kind, "new_file")
        self.assertEqual(json.loads(raw)["name"], "app.exe")


class ReadableTests(unittest.TestCase):
    def view(self, **fields):
        base = {"name": "setup.exe", "type": "Programma", "folder": "Download", "size": 2048,
                "sha256": "ab" * 32}
        base.update(fields)
        return case_view.describe("2026-12-07T10:00:00+00:00", "new_file", json.dumps(base))

    def test_unsigned_from_the_internet_is_flagged(self):
        case = self.view(signature="NotSigned", zone_id=3, origin_host="cdn.example.com")
        self.assertEqual(case["priority"], 2)
        self.assertEqual(case["event"], "Nuovo file: setup.exe")
        self.assertEqual(case["detail"], "Programma · Download · 2.0 KB")
        self.assertEqual(case["outcome"], "Da verificare · Non firmato · scaricato da cdn.example.com")
        self.assertEqual(case["proof"], "SHA-256 " + "ab" * 32)

    def test_invalid_signature_comes_first(self):
        self.assertEqual(self.view(signature="HashMismatch")["priority"], 1)
        self.assertIn("Firma digitale non valida (HashMismatch)",
                      self.view(signature="HashMismatch")["outcome"])

    def test_valid_signature_is_low_priority_and_not_called_safe(self):
        case = self.view(signature="Valid", signer="Microsoft Corporation")
        self.assertEqual(case["priority"], 4)
        self.assertEqual(case["outcome"], "Firmato da Microsoft Corporation")
        self.assertNotIn("sicur", case["outcome"].lower())

    def test_unsigned_local_file(self):
        case = self.view(signature="NotSigned")
        self.assertEqual(case["priority"], 3)
        self.assertEqual(case["outcome"], "Da verificare · Non firmato")

    def test_script_without_signature_check(self):
        self.assertEqual(self.view(type="Script")["priority"], 4)
        self.assertEqual(self.view(type="Script", zone_id=3)["priority"], 3)
        self.assertEqual(self.view(type="Script", zone_id=3)["outcome"],
                         "Da verificare · proveniente da Internet")

    def test_missing_hash_is_explained(self):
        case = self.view(sha256=None)
        self.assertIn("non calcolato", case["proof"])


if __name__ == "__main__":
    unittest.main()
