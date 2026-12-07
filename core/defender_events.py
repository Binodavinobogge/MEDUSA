"""Import Microsoft Defender Antivirus detections into the MEDUSA case store.

Defender writes to the Windows event log
``Microsoft-Windows-Windows Defender/Operational``:

* 1116 - a threat was detected
* 1117 - Defender took an action
* 1118 - Defender tried an action and it failed

Events that share a *Detection ID* describe the same incident, so they are
folded into one case. Every step is idempotent: importing the same events
twice leaves exactly one case with exactly one copy of each event.

Field names (``Detection ID``, ``Threat Name``...) come from Defender's event
manifest. They must be confirmed against a real event on the target PC; see
``sample_command``.
"""

from datetime import datetime, timezone
import json
import re
import sqlite3
import subprocess
import sys
import xml.etree.ElementTree as ET

CHANNEL = "Microsoft-Windows-Windows Defender/Operational"
KIND = "defender_detection"
EVENT_MEANING = {
    1116: "detected",
    1117: "action_taken",
    1118: "action_failed",
}
_NS = {"e": "http://schemas.microsoft.com/win/2004/08/events/event"}
_FRACTION = re.compile(r"\.(\d{6})\d*")


def sample_command() -> str:
    """PowerShell/cmd line that prints one real 1116 event, to check field names."""
    return (
        f'wevtutil qe "{CHANNEL}" '
        '/q:"*[System[(EventID=1116)]]" /c:1 /rd:true /f:xml'
    )


def _utc_iso(system_time: str) -> str:
    """Turn '2026-12-01T10:00:00.1234567Z' into a timezone-aware ISO string."""
    text = _FRACTION.sub(r".\1", system_time.strip())
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat()


def parse_events(xml_text: str) -> list[dict]:
    """Parse the XML printed by ``wevtutil ... /f:xml`` into plain dictionaries.

    Events that are malformed or are not 1116/1117/1118 are skipped.
    """
    if not xml_text.strip():
        return []
    try:
        root = ET.fromstring(f"<Events>{xml_text}</Events>")
    except ET.ParseError:
        return []

    events = []
    for node in root.findall("e:Event", _NS):
        try:
            event_id = int(node.findtext("e:System/e:EventID", namespaces=_NS))
            record_id = int(node.findtext("e:System/e:EventRecordID", namespaces=_NS))
            created = node.find("e:System/e:TimeCreated", _NS).get("SystemTime")
            time_created = _utc_iso(created)
        except (TypeError, ValueError, AttributeError):
            continue
        if event_id not in EVENT_MEANING:
            continue
        data = {
            item.get("Name"): (item.text or "").strip()
            for item in node.findall("e:EventData/e:Data", _NS)
            if item.get("Name")
        }
        events.append(
            {
                "record_id": record_id,
                "event_id": event_id,
                "time": time_created,
                "data": data,
            }
        )
    return events


def read_events(limit: int = 200) -> list[dict]:
    """Read the newest Defender events. Windows only; returns [] elsewhere."""
    if sys.platform != "win32":
        return []
    query = "*[System[(EventID=1116 or EventID=1117 or EventID=1118)]]"
    try:
        result = subprocess.run(
            ["wevtutil", "qe", CHANNEL, f"/q:{query}", f"/c:{limit}", "/rd:true", "/f:xml"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        return []
    if result.returncode != 0:
        return []
    return parse_events(result.stdout)


def _is_error(code: str) -> bool:
    try:
        return int(code, 16) != 0
    except ValueError:
        return bool(code)


def _event_summary(event: dict) -> dict:
    """Short, language-independent description of one event.

    The action is read only from 1117 (1116 carries a placeholder such as
    "Non applicabile") and an error only when the code is not zero.
    """
    data = event["data"]
    summary = {
        "record_id": event["record_id"],
        "event_id": event["event_id"],
        "meaning": EVENT_MEANING[event["event_id"]],
        "time": event["time"],
    }
    if event["event_id"] == 1117 and data.get("Action Name"):
        summary["action"] = data["Action Name"]
        if data.get("Action ID"):
            summary["action_id"] = data["Action ID"]
    error_code = data.get("Error Code", "")
    if event["event_id"] != 1116 and _is_error(error_code):
        summary["error_code"] = error_code
        if data.get("Error Description"):
            summary["error"] = data["Error Description"]
    return summary


def _status(events: list[dict]) -> str:
    meanings = {item["meaning"] for item in events}
    if "action_failed" in meanings:
        return "action_failed"
    if "action_taken" in meanings:
        return "action_taken"
    return "detected"


def _build_evidence(events: list[dict]) -> dict:
    """Combine all events of one detection into the evidence stored in the case."""
    ordered = sorted(events, key=lambda item: (item["time"], item["record_id"]))
    detection = next((item for item in ordered if item["event_id"] == 1116), None)
    base = (detection or ordered[0])["data"]
    summaries = [_event_summary(item) for item in ordered]
    return {
        "source": "microsoft-defender",
        "detection_id": base.get("Detection ID"),
        "threat": base.get("Threat Name"),
        "severity": base.get("Severity Name"),
        "severity_id": base.get("Severity ID"),
        "category": base.get("Category Name"),
        "path": base.get("Path"),
        "process": base.get("Process Name"),
        "user": base.get("Detection User"),
        "status": _status(summaries),
        "events": summaries,
    }


def ensure_schema(store: sqlite3.Connection) -> None:
    """Create the cases table if missing and add the ``source_key`` column."""
    store.execute(
        """
        CREATE TABLE IF NOT EXISTS cases (
            id INTEGER PRIMARY KEY,
            observed_at TEXT NOT NULL,
            kind TEXT NOT NULL,
            evidence TEXT NOT NULL
        )
        """
    )
    columns = {row[1] for row in store.execute("PRAGMA table_info(cases)")}
    if "source_key" not in columns:
        store.execute("ALTER TABLE cases ADD COLUMN source_key TEXT")
    store.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS cases_source_key ON cases(source_key)"
    )


def import_events(store: sqlite3.Connection, events: list[dict]) -> int:
    """Store events as cases, one per Detection ID. Returns cases created or changed."""
    ensure_schema(store)
    groups: dict[str, list[dict]] = {}
    for event in events:
        detection_id = event["data"].get("Detection ID")
        if detection_id:
            groups.setdefault(detection_id, []).append(event)

    changed = 0
    with store:
        for detection_id, group in groups.items():
            key = f"defender:{detection_id}"
            row = store.execute(
                "SELECT id, evidence FROM cases WHERE source_key = ?", (key,)
            ).fetchone()

            known = {}
            if row:
                previous = json.loads(row[1])
                known = {item["record_id"]: item for item in previous.get("events", [])}
            fresh = {event["record_id"]: event for event in group}
            if row and set(fresh) <= set(known):
                continue  # nothing new for this detection

            # Rebuild from the new events plus the summaries already stored.
            evidence = _build_evidence(group)
            merged = {**known, **{item["record_id"]: item for item in evidence["events"]}}
            evidence["events"] = sorted(
                merged.values(), key=lambda item: (item["time"], item["record_id"])
            )
            evidence["status"] = _status(evidence["events"])
            if row:
                stored = json.loads(row[1])
                for field in ("threat", "severity", "severity_id", "category", "path", "process", "user"):
                    evidence[field] = evidence[field] or stored.get(field)

            payload = json.dumps(evidence, ensure_ascii=False)
            if row:
                store.execute("UPDATE cases SET evidence = ? WHERE id = ?", (payload, row[0]))
            else:
                observed_at = evidence["events"][0]["time"]
                store.execute(
                    "INSERT INTO cases (observed_at, kind, evidence, source_key) VALUES (?, ?, ?, ?)",
                    (observed_at, KIND, payload, key),
                )
            changed += 1
    return changed


def poll(store: sqlite3.Connection, limit: int = 200) -> int:
    """Read the Defender log once and import what it contains."""
    return import_events(store, read_events(limit))
