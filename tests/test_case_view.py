import json
import unittest

from core import case_view

LISTENER = json.dumps(
    {"local": "127.0.0.1:18081", "process": "python.exe", "pid": 10708, "scope": "Solo PC"}
)


def defender(status, events, **extra):
    base = {
        "source": "microsoft-defender",
        "threat": "Virus:DOS/EICAR_Test_File",
        "severity": "Grave",
        "category": "Virus",
        "path": "file:_C:\\Users\\USER\\Temp\\eicar-test.txt",
        "status": status,
        "events": events,
    }
    base.update(extra)
    return json.dumps(base)


DETECTED = {"record_id": 4390, "event_id": 1116, "meaning": "detected", "time": "t"}
QUARANTINED = {
    "record_id": 4392, "event_id": 1117, "meaning": "action_taken", "time": "t",
    "action": "Metti in quarantena",
}
FAILED = {
    "record_id": 4393, "event_id": 1118, "meaning": "action_failed", "time": "t",
    "error_code": "0x80508023", "error": "Operazione non riuscita",
}


class ListenerTests(unittest.TestCase):
    def test_new_listener_is_readable(self):
        case = case_view.describe("2026-12-01T10:00:00+00:00", "new_listener", LISTENER)
        self.assertEqual(case["event"], "Nuova porta in ascolto")
        self.assertEqual(case["detail"], "127.0.0.1:18081 · python.exe (PID 10708)")
        self.assertEqual(case["outcome"], "Da verificare · raggiungibile solo da questo PC")
        self.assertEqual(case["source"], "MEDUSA Detect (rete)")

    def test_all_interfaces_is_called_out_without_claiming_internet(self):
        evidence = json.dumps({"local": "0.0.0.0:8080", "process": "x", "pid": 1,
                               "scope": "Tutte le interfacce"})
        case = case_view.describe("2026-12-01T10:00:00+00:00", "new_listener", evidence)
        self.assertIn("tutte le interfacce di rete", case["outcome"])
        self.assertNotIn("Internet", case["outcome"])

    def test_missing_process_and_pid(self):
        case = case_view.describe("2026-12-01T10:00:00+00:00", "new_listener",
                                  json.dumps({"local": "127.0.0.1:9"}))
        self.assertIn("processo non identificato", case["detail"])


class DefenderTests(unittest.TestCase):
    def describe(self, status, events):
        return case_view.describe("2026-12-07T13:20:02+00:00", "defender_detection",
                                  defender(status, events))

    def test_quarantined_detection_shows_who_what_and_proof(self):
        case = self.describe("action_taken", [DETECTED, QUARANTINED])
        self.assertEqual(case["source"], "Microsoft Defender")
        self.assertEqual(case["event"], "Minaccia rilevata: Virus:DOS/EICAR_Test_File")
        self.assertEqual(case["outcome"], "Azione di Defender: Metti in quarantena")
        self.assertEqual(case["proof"], "Defender 1116 (#4390) → Defender 1117 (#4392)")
        self.assertEqual(case["detail"], "Gravità Grave · Virus · C:\\Users\\USER\\Temp\\eicar-test.txt")

    def test_detection_without_action_yet(self):
        case = self.describe("detected", [DETECTED])
        self.assertEqual(case["outcome"], "Rilevata, nessuna azione ancora registrata")

    def test_failed_action_reports_the_reason(self):
        case = self.describe("action_failed", [DETECTED, FAILED])
        self.assertEqual(case["outcome"],
                         "Azione di Defender non riuscita · Operazione non riuscita")

    def test_path_without_prefix_is_kept(self):
        self.assertEqual(case_view._clean_path("C:\\x.exe"), "C:\\x.exe")
        self.assertIsNone(case_view._clean_path(None))


class RobustnessTests(unittest.TestCase):
    def test_unreadable_cases_are_skipped(self):
        for observed, evidence in [("not a date", LISTENER), ("2026-12-01T10:00:00+00:00", "{"),
                                   ("2026-12-01T10:00:00+00:00", "[1]"), (None, LISTENER)]:
            self.assertIsNone(case_view.describe(observed, "new_listener", evidence))

    def test_unknown_kind_still_shows_something(self):
        case = case_view.describe("2026-12-01T10:00:00+00:00", "future_kind", '{"a": 1}')
        self.assertEqual(case["event"], "future_kind")
        self.assertEqual(case["detail"], "a: 1")

    def test_row_matches_columns_and_fills_blanks(self):
        case = case_view.describe("2026-12-01T10:00:00+00:00", "new_listener", LISTENER)
        self.assertEqual(len(case_view.row(case)), len(case_view.COLUMNS))
        self.assertNotIn("", case_view.row({**case, "detail": ""}))


if __name__ == "__main__":
    unittest.main()
