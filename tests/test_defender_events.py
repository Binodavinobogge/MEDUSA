import json
import sqlite3
import unittest

from core import defender_events as de

NS = 'xmlns="http://schemas.microsoft.com/win/2004/08/events/event"'


def event(event_id, record_id, time, **data):
    items = "".join(f'<Data Name="{k.replace("_", " ")}">{v}</Data>' for k, v in data.items())
    return (
        f"<Event {NS}><System><EventID>{event_id}</EventID>"
        f"<EventRecordID>{record_id}</EventRecordID>"
        f'<TimeCreated SystemTime="{time}"/></System>'
        f"<EventData>{items}</EventData></Event>"
    )


DETECTED = event(
    1116, 10, "2026-12-01T10:00:00.1234567Z",
    Detection_ID="{AAA-1}", Threat_Name="Test.Threat", Severity_Name="Low",
    Category_Name="Trojan", Path="file:_C:\\temp\\x.exe", Process_Name="x.exe",
    Detection_User="PC\\user",
)
ACTION = event(
    1117, 11, "2026-12-01T10:00:05.0000000Z",
    Detection_ID="{AAA-1}", Action_Name="Quarantine",
)
FAILED = event(
    1118, 12, "2026-12-01T10:00:09.0000000Z",
    Detection_ID="{AAA-1}", Error_Code="0x80508023", Error_Description="Failed",
)


def memory_store():
    return sqlite3.connect(":memory:")


def cases(store):
    return store.execute("SELECT kind, evidence, source_key FROM cases").fetchall()


class ParseTests(unittest.TestCase):
    def test_parses_fields_and_normalises_time(self):
        parsed = de.parse_events(DETECTED)
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]["event_id"], 1116)
        self.assertEqual(parsed[0]["record_id"], 10)
        self.assertEqual(parsed[0]["time"], "2026-12-01T10:00:00.123456+00:00")
        self.assertEqual(parsed[0]["data"]["Threat Name"], "Test.Threat")

    def test_skips_unrelated_and_broken_events(self):
        other = event(5007, 1, "2026-12-01T10:00:00Z", Foo="bar")
        self.assertEqual(de.parse_events(other), [])
        self.assertEqual(de.parse_events("<not xml"), [])
        self.assertEqual(de.parse_events(""), [])

    def test_several_events_without_root(self):
        self.assertEqual(len(de.parse_events(DETECTED + ACTION)), 2)


class ImportTests(unittest.TestCase):
    def test_detection_and_action_become_one_case(self):
        store = memory_store()
        de.import_events(store, de.parse_events(DETECTED + ACTION))
        rows = cases(store)
        self.assertEqual(len(rows), 1)
        kind, raw, key = rows[0]
        evidence = json.loads(raw)
        self.assertEqual(kind, "defender_detection")
        self.assertEqual(key, "defender:{AAA-1}")
        self.assertEqual(evidence["threat"], "Test.Threat")
        self.assertEqual(evidence["status"], "action_taken")
        self.assertEqual([e["record_id"] for e in evidence["events"]], [10, 11])
        self.assertEqual(evidence["events"][1]["action"], "Quarantine")

    def test_importing_twice_creates_no_duplicates(self):
        store = memory_store()
        events = de.parse_events(DETECTED + ACTION)
        self.assertEqual(de.import_events(store, events), 1)
        self.assertEqual(de.import_events(store, events), 0)
        rows = cases(store)
        self.assertEqual(len(rows), 1)
        self.assertEqual(len(json.loads(rows[0][1])["events"]), 2)

    def test_action_arriving_later_updates_same_case(self):
        store = memory_store()
        de.import_events(store, de.parse_events(DETECTED))
        self.assertEqual(json.loads(cases(store)[0][1])["status"], "detected")
        de.import_events(store, de.parse_events(ACTION))
        rows = cases(store)
        self.assertEqual(len(rows), 1)
        evidence = json.loads(rows[0][1])
        self.assertEqual(evidence["status"], "action_taken")
        self.assertEqual(evidence["threat"], "Test.Threat")  # kept from the 1116
        self.assertEqual(len(evidence["events"]), 2)

    def test_failed_action_wins(self):
        store = memory_store()
        de.import_events(store, de.parse_events(DETECTED + ACTION + FAILED))
        evidence = json.loads(cases(store)[0][1])
        self.assertEqual(evidence["status"], "action_failed")
        self.assertEqual(evidence["events"][-1]["error_code"], "0x80508023")

    def test_events_without_detection_id_are_ignored(self):
        store = memory_store()
        orphan = event(1116, 99, "2026-12-01T10:00:00Z", Threat_Name="X")
        self.assertEqual(de.import_events(store, de.parse_events(orphan)), 0)
        self.assertEqual(cases(store), [])

    def test_upgrades_existing_table_and_keeps_old_cases(self):
        store = memory_store()
        store.execute(
            "CREATE TABLE cases (id INTEGER PRIMARY KEY, observed_at TEXT NOT NULL,"
            " kind TEXT NOT NULL, evidence TEXT NOT NULL)"
        )
        store.execute(
            "INSERT INTO cases (observed_at, kind, evidence) VALUES ('t', 'new_listener', '{}')"
        )
        de.import_events(store, de.parse_events(DETECTED))
        self.assertEqual(
            sorted(row[0] for row in cases(store)), ["defender_detection", "new_listener"]
        )

    def test_read_events_is_empty_off_windows(self):
        import sys
        if sys.platform != "win32":
            self.assertEqual(de.read_events(), [])


if __name__ == "__main__":
    unittest.main()
