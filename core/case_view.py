"""Turn a stored MEDUSA case into plain, readable fields for the interface.

No Qt here, so the wording can be tested anywhere. Every case becomes six
columns: when it happened, who observed it, what happened, the details, what
state it is in, and which recorded event proves it.
"""

from datetime import datetime
import json

COLUMNS = ("ORA LOCALE", "FONTE", "EVENTO", "DETTAGLIO", "ESITO", "PROVA")

_SCOPE_NOTE = {
    "Solo PC": "raggiungibile solo da questo PC",
    "Tutte le interfacce": "in ascolto su tutte le interfacce di rete",
    "Interfaccia locale": "in ascolto su una interfaccia di rete locale",
}


def _clean_path(path: str | None) -> str | None:
    """Defender writes paths as 'file:_C:\\...'; show 'C:\\...'."""
    if not path:
        return None
    for prefix in ("file:_", "file:"):
        if path.startswith(prefix):
            return path[len(prefix):]
    return path


def _local_time(observed_at: str) -> str:
    return datetime.fromisoformat(observed_at).astimezone().strftime("%d/%m/%Y %H:%M:%S")


def _join(*parts) -> str:
    return " · ".join(str(part) for part in parts if part)


def _listener(evidence: dict) -> dict:
    process = evidence.get("process") or "processo non identificato"
    pid = evidence.get("pid")
    scope = evidence.get("scope")
    note = _SCOPE_NOTE.get(scope, scope)
    return {
        "source": "MEDUSA Detect (rete)",
        "event": "Nuova porta in ascolto",
        "detail": _join(evidence.get("local"), f"{process} (PID {pid})" if pid else process),
        "outcome": _join("Da verificare", note),
        "proof": "Socket in stato LISTEN comparsa tra due controlli successivi",
    }


def _defender(evidence: dict) -> dict:
    events = evidence.get("events") or []
    status = evidence.get("status")
    action = next((e.get("action") for e in events if e.get("action")), None)
    failure = next((e for e in events if e.get("event_id") == 1118), None)

    if status == "action_failed":
        reason = failure.get("error") if failure else None
        outcome = _join("Azione di Defender non riuscita", reason)
    elif status == "action_taken":
        outcome = f"Azione di Defender: {action}" if action else "Azione di Defender eseguita"
    else:
        outcome = "Rilevata, nessuna azione ancora registrata"

    proof = " → ".join(f"Defender {e.get('event_id')} (#{e.get('record_id')})" for e in events)
    return {
        "source": "Microsoft Defender",
        "event": f"Minaccia rilevata: {evidence['threat']}" if evidence.get("threat") else "Minaccia rilevata",
        "detail": _join(
            evidence.get("severity") and f"Gravità {evidence['severity']}",
            evidence.get("category"),
            _clean_path(evidence.get("path")),
        ),
        "outcome": outcome,
        "proof": proof or "Nessun evento collegato",
    }


def _unknown(kind: str, evidence: dict) -> dict:
    return {
        "source": "Sconosciuta",
        "event": kind,
        "detail": _join(*(f"{key}: {value}" for key, value in list(evidence.items())[:3])),
        "outcome": "Da verificare",
        "proof": "—",
    }


def describe(observed_at: str, kind: str, raw_evidence: str) -> dict | None:
    """Return the readable fields of one case, or None if it cannot be read."""
    try:
        evidence = json.loads(raw_evidence)
        if not isinstance(evidence, dict):
            return None
        when = _local_time(observed_at)
    except (TypeError, ValueError, OverflowError, OSError):
        return None

    if kind == "new_listener":
        fields = _listener(evidence)
    elif kind == "defender_detection":
        fields = _defender(evidence)
    else:
        fields = _unknown(kind, evidence)
    return {"time": when, **fields}


def row(case: dict) -> tuple[str, ...]:
    """The six values of a case, in the order of COLUMNS."""
    return tuple(
        case[key] or "—" for key in ("time", "source", "event", "detail", "outcome", "proof")
    )
