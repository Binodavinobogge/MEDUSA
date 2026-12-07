"""Notice new programs and scripts that appear in the folders where files arrive.

This is not an antivirus engine: it does not judge whether a file is malicious.
For every new file of an interesting type it records facts an analyst would
look at first: SHA-256, size, whether it came from the Internet (the Windows
"Zone.Identifier" mark), who signed it, and where it was found. Microsoft
Defender keeps doing the actual detection; MEDUSA links the two by path.

Standard library only: a missing dependency in the virtualenv must never stop
the collector.
"""

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile
from urllib.parse import urlparse

KIND = "new_file"
MAX_HASH_BYTES = 256 * 1024 * 1024
MAX_PER_POLL = 5  # signature checks start a process, so a burst is spread over several polls

TYPE_LABELS = {
    ".exe": "Programma", ".scr": "Programma", ".com": "Programma",
    ".dll": "Libreria", ".sys": "Driver",
    ".msi": "Installer", ".msix": "Installer", ".appx": "Installer",
    ".bat": "Script", ".cmd": "Script", ".ps1": "Script", ".vbs": "Script",
    ".vbe": "Script", ".js": "Script", ".jse": "Script", ".wsf": "Script",
    ".hta": "Script", ".jar": "Programma Java",
    ".lnk": "Collegamento", ".iso": "Immagine disco", ".img": "Immagine disco",
    ".zip": "Archivio", ".rar": "Archivio", ".7z": "Archivio",
}
# Authenticode signatures exist for these; asking about the others is pointless.
SIGNABLE = {".exe", ".dll", ".sys", ".msi", ".scr", ".ps1", ".msix", ".appx"}


def default_folders() -> list[tuple[str, Path]]:
    """The folders where files typically arrive, as (label, path) that exist."""
    home = Path.home()
    candidates = [
        ("Download", home / "Downloads"),
        ("Desktop", home / "Desktop"),
        ("Temp", Path(tempfile.gettempdir())),
    ]
    appdata = os.environ.get("APPDATA")
    if appdata:
        candidates.append(
            ("Avvio automatico", Path(appdata) / "Microsoft/Windows/Start Menu/Programs/Startup")
        )
    return [(label, path) for label, path in candidates if path.is_dir()]


def interesting(path: Path) -> bool:
    return path.suffix.lower() in TYPE_LABELS


def type_label(path: Path) -> str:
    return TYPE_LABELS.get(path.suffix.lower(), "File")


def parse_zone_identifier(text: str) -> dict:
    """Read the Windows 'Zone.Identifier' stream.

    Only the zone and the host names are kept. Full URLs are dropped on
    purpose: they often carry tokens or private query strings.
    """
    values = {}
    for line in text.splitlines():
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip()
    result = {}
    zone = values.get("ZoneId")
    if zone and zone.isdigit():
        result["zone_id"] = int(zone)
    for key, field in (("HostUrl", "origin_host"), ("ReferrerUrl", "referrer_host")):
        host = urlparse(values.get(key, "")).hostname
        if host:
            result[field] = host
    return result


def read_zone(path: Path) -> dict:
    """Zone information of a file ({} when there is none or off Windows)."""
    if sys.platform != "win32":
        return {}
    try:
        with open(f"{path}:Zone.Identifier", encoding="utf-8", errors="replace") as stream:
            return parse_zone_identifier(stream.read())
    except OSError:
        return {}


def signer_name(subject: str | None) -> str | None:
    """'CN=Microsoft Corporation, O=...' -> 'Microsoft Corporation'."""
    if not subject:
        return None
    match = re.search(r'CN=("([^"]+)"|[^,]+)', subject)
    if not match:
        return None
    return (match.group(2) or match.group(1)).strip()


def read_signature(path: Path) -> tuple[str | None, str | None]:
    """(status, signer) from Windows Authenticode; (None, None) if unavailable.

    The path travels in an environment variable, never inside the command text.
    """
    if sys.platform != "win32":
        return None, None
    command = (
        "$s = Get-AuthenticodeSignature -LiteralPath $env:MEDUSA_FILE; "
        "[pscustomobject]@{Status = [string]$s.Status; "
        "Subject = $s.SignerCertificate.Subject} | ConvertTo-Json -Compress"
    )
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
            env={**os.environ, "MEDUSA_FILE": str(path)},
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        data = json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None, None
    return data.get("Status"), signer_name(data.get("Subject"))


def sha256_of(path: Path) -> str | None:
    """SHA-256 of a file, or None if it is too large or cannot be read."""
    try:
        if path.stat().st_size > MAX_HASH_BYTES:
            return None
        digest = hashlib.sha256()
        with open(path, "rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        return digest.hexdigest()
    except OSError:
        return None


class FileWatcher:
    """Spot new files of interesting types in a set of folders (top level only).

    * The first poll only learns what is already there: no events.
    * A file is reported once its size and modification time stay the same
      across two polls, so a download still being written is not hashed.
    * A known file whose content changes is reported again.
    """

    def __init__(self, folders: list[tuple[str, Path]]):
        self.folders = folders
        self.known: dict[Path, tuple[int, int]] = {}
        self.pending: dict[Path, tuple[int, int, str]] = {}
        self.started = False

    def _listing(self) -> dict[Path, tuple[int, int, str]]:
        found = {}
        for label, folder in self.folders:
            try:
                entries = list(os.scandir(folder))
            except OSError:
                continue
            for entry in entries:
                path = Path(entry.path)
                if not interesting(path):
                    continue
                try:
                    if not entry.is_file(follow_symlinks=False):
                        continue
                    info = entry.stat(follow_symlinks=False)
                except OSError:
                    continue
                found[path] = (info.st_size, info.st_mtime_ns, label)
        return found

    def poll(self) -> list[tuple[Path, str]]:
        """Files ready to be analysed, as (path, folder label)."""
        listing = self._listing()
        if not self.started:
            self.started = True
            self.known = {path: (size, mtime) for path, (size, mtime, _) in listing.items()}
            return []

        ready = []
        for path, (size, mtime, label) in listing.items():
            if self.known.get(path) == (size, mtime):
                continue
            if self.pending.get(path, (None, None))[:2] == (size, mtime):
                ready.append((path, label))  # unchanged since the last poll: it is complete
            else:
                self.pending[path] = (size, mtime, label)
        for path in list(self.pending):
            if path not in listing:
                del self.pending[path]  # removed before it was ever analysed

        ready = ready[:MAX_PER_POLL]
        for path, _ in ready:
            size, mtime, _ = self.pending.pop(path)
            self.known[path] = (size, mtime)
        self.known = {path: value for path, value in self.known.items() if path in listing}
        return ready


def describe_file(path: Path, folder_label: str, signature_reader=read_signature,
                  zone_reader=read_zone) -> dict | None:
    """Facts about one file, as the evidence stored in the case."""
    try:
        info = path.stat()
    except OSError:
        return None
    evidence = {
        "source": "medusa-file-monitor",
        "path": str(path),
        "name": path.name,
        "extension": path.suffix.lower(),
        "type": type_label(path),
        "folder": folder_label,
        "size": info.st_size,
        "modified": datetime.fromtimestamp(info.st_mtime, timezone.utc).isoformat(),
        "sha256": sha256_of(path),
        "mtime_ns": info.st_mtime_ns,
    }
    evidence.update(zone_reader(path))
    if path.suffix.lower() in SIGNABLE:
        status, signer = signature_reader(path)
        evidence["signature"] = status
        evidence["signer"] = signer
    return evidence


def store_files(store: sqlite3.Connection, evidences: list[dict]) -> int:
    """Save file events; the same file version is never stored twice."""
    stored = 0
    with store:
        for evidence in evidences:
            key = f"file:{evidence['path'].lower()}:{evidence['mtime_ns']}:{evidence['size']}"
            cursor = store.execute(
                "INSERT OR IGNORE INTO cases (observed_at, kind, evidence, source_key) "
                "VALUES (?, ?, ?, ?)",
                (datetime.now(timezone.utc).isoformat(), KIND,
                 json.dumps(evidence, ensure_ascii=False), key),
            )
            stored += cursor.rowcount
    return stored


def poll(store: sqlite3.Connection, watcher: FileWatcher) -> int:
    """One round: find new files, describe them, store them."""
    evidences = [
        item for item in (describe_file(path, label) for path, label in watcher.poll())
        if item is not None
    ]
    return store_files(store, evidences)
