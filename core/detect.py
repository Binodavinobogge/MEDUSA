"""Record newly observed local TCP listeners without a graphical session."""

import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import time

import psutil

from core import defender_events, file_monitor, lan_devices
from core.network_monitor import get_network_snapshot

DEFENDER_INTERVAL = 30.0
FILE_INTERVAL = 5.0
LAN_INTERVAL = 60.0


def acquire_single_instance(database: Path):
    """Take an exclusive lock next to the database, or return None if one is held.

    Two collectors on the same database would record every new port twice.
    The operating system releases the lock when the process ends, even after
    a crash, so a stale lock cannot keep the collector from starting.
    The returned file must stay open for as long as the collector runs.
    """
    database.parent.mkdir(parents=True, exist_ok=True)
    handle = open(database.with_name(database.name + ".lock"), "a+")
    try:
        if sys.platform == "win32":
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return None
    return handle


def is_running(database: Path) -> bool:
    """True if a collector holds the lock of this database (it is running right now).

    The lock is taken and released at once, so asking never disturbs a running collector.
    """
    if not database.with_name(database.name + ".lock").exists():
        return False  # no collector ever ran here; do not create files just to ask
    lock = acquire_single_instance(database)
    if lock is None:
        return True
    lock.close()
    return False


def start_background(database: Path) -> subprocess.Popen:
    """Start the collector as its own process, so it keeps running when the window is closed.

    It is a normal user process (no administrator rights, no hidden persistence);
    it stops when the user logs out, or with Task Manager. For starting at every
    logon use the scheduled task in windows/README.md.
    """
    root = Path(__file__).resolve().parents[1]
    python = Path(sys.executable)
    options: dict = {}
    if sys.platform == "win32":
        quiet = python.with_name("pythonw.exe")
        if quiet.is_file():
            python = quiet
        options["creationflags"] = 0x00000008 | 0x00000200 | 0x08000000  # detached, own group, no console
    else:
        options["start_new_session"] = True
    database.parent.mkdir(parents=True, exist_ok=True)
    # What the collector says (e.g. why the network cannot be scanned) goes to a log next to the archive.
    with open(database.with_name("detect.log"), "a", encoding="utf-8") as log:
        return subprocess.Popen(
            [str(python), "-m", "core.detect", "--db", str(database)],
            cwd=root, stdin=subprocess.DEVNULL, stdout=log, stderr=log, **options,
        )


_UNSEEN = object()


def find_new_listeners(previous: dict, inventory: list[dict]) -> tuple[list[dict], dict]:
    """Compare the listening sockets with the previous sample.

    A listener is identified by its address and PID. The process start time is
    only used to tell apart a different process that reused the same PID, and
    only when it is known on both sides: while a program is closing, the system
    can no longer read its details, and that must not look like a new listener.

    Returns the new listeners and the state to pass to the next call.
    """
    new, current = [], {}
    for row in inventory:
        if not row["listening"]:
            continue
        key = (row["local"], row["pid"])
        if key in current:
            continue
        started = row["process_created"]
        known = previous.get(key, _UNSEEN)
        if known is _UNSEEN or (
            known is not None and started is not None and known != started
        ):
            new.append(row)
        # Keep the start time we already knew if this sample could not read it.
        current[key] = started if started is not None or known is _UNSEEN else known
    return new, current


def monitor(database: Path, interval: float) -> None:
    database.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(database)) as store:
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
        defender_events.ensure_schema(store)
        previous = None
        next_defender = 0.0
        next_files = 0.0
        next_lan = 0.0
        last_lan_problem = object()
        watcher = file_monitor.FileWatcher(file_monitor.default_folders())
        print(f"MEDUSA Detect · {database}", flush=True)

        while True:
            if time.monotonic() >= next_defender:
                next_defender = time.monotonic() + DEFENDER_INTERVAL
                try:
                    changed = defender_events.poll(store)
                    if changed:
                        print(f"Defender: {changed} eventi aggiornati.", flush=True)
                except (sqlite3.Error, ValueError, KeyError) as error:
                    print(f"Defender temporaneamente non importabile: {error}", flush=True)

            if time.monotonic() >= next_files:
                next_files = time.monotonic() + FILE_INTERVAL
                try:
                    stored = file_monitor.poll(store, watcher)
                    if stored:
                        print(f"File: {stored} nuovi eventi.", flush=True)
                except (sqlite3.Error, OSError, ValueError) as error:
                    print(f"Controllo file temporaneamente non riuscito: {error}", flush=True)

            if time.monotonic() >= next_lan:
                next_lan = time.monotonic() + LAN_INTERVAL
                try:
                    network = lan_devices.find_network()
                    problem = lan_devices.network_problem(network)
                    if problem != last_lan_problem:  # say it once, not every minute
                        last_lan_problem = problem
                        print("Rete: " + (problem or "scansione possibile."), flush=True)
                    found = lan_devices.poll(store, network)
                    if found:
                        print(f"Rete: {found} nuovi dispositivi.", flush=True)
                except (sqlite3.Error, OSError, ValueError, subprocess.SubprocessError) as error:
                    print(f"Scansione della rete temporaneamente non riuscita: {error}", flush=True)

            try:
                inventory = get_network_snapshot()["socket_inventory"]
            except (psutil.Error, OSError) as error:
                print(f"Raccolta temporaneamente indisponibile: {error}", flush=True)
                time.sleep(interval)
                continue

            new_listeners, current = find_new_listeners(previous or {}, inventory)
            if previous is None:
                print("Inventario iniziale acquisito.", flush=True)
            elif new_listeners:
                observed_at = datetime.now(timezone.utc).isoformat()
                with store:
                    store.executemany(
                        "INSERT INTO cases (observed_at, kind, evidence) VALUES (?, ?, ?)",
                        [
                            (observed_at, "new_listener", json.dumps(row, ensure_ascii=False))
                            for row in new_listeners
                        ],
                    )
                for row in new_listeners:
                    print(f"{observed_at} · {row['local']} · {row['process']}", flush=True)

            previous = current
            time.sleep(interval)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path.home() / ".medusa" / "detect.sqlite3")
    parser.add_argument("--interval", type=float, default=2.0, help="Seconds between samples")
    args = parser.parse_args()
    if not 0 < args.interval < float("inf"):
        parser.error("--interval must be a positive, finite number")

    database = args.db.resolve()
    lock = acquire_single_instance(database)
    if lock is None:
        # Exit code 0: a second start is not a failure, so the scheduled task must not retry.
        print("MEDUSA Detect e' gia' in esecuzione su questo archivio.", flush=True)
        return

    try:
        monitor(database, args.interval)
    except KeyboardInterrupt:
        print("\nMonitoraggio terminato.")


if __name__ == "__main__":
    main()
