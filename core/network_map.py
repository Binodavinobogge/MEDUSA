"""Data and geometry for the network map (no Qt here, so it is easy to test).

The map shows what ``core.lan_devices`` has stored: the router in the middle and
the other devices on rings around it, grouped by kind.  Everything here is
read-only: the collector (``core.detect``) is the only writer of the archive.
"""
import json
import math
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Optional

from core import lan_devices

DATABASE = Path.home() / ".medusa" / "detect.sqlite3"
MAX_NODES = 96  # beyond this the map would be unreadable; the rest is counted, not drawn
RING_CAPACITY = (5, 9, 14, 20, 26, 32)

# Order of the groups around the router: devices of one kind sit next to each other.
KIND_ORDER = ("PC", "Telefono", "Tablet", "TV", "Assistente vocale",
              "Dispositivo smart", "Stampante", "Sconosciuto")


# Rooms of the house view.  MEDUSA cannot know where a device really is: the room is a
# guess from the kind, written on the map as a guess.  Devices of the same kind are spread
# over their rooms in turn (first TV in the living room, second in the bedroom...).
ROOMS = ("Soggiorno", "Cucina", "Ingresso", "Camera", "Studio", "Bagno")
ROOM_CHOICES = {
    "Router": ("Soggiorno",),
    "PC": ("Studio", "Camera"),
    "TV": ("Soggiorno", "Camera"),
    "Telefono": ("Soggiorno", "Camera"),
    "Tablet": ("Soggiorno", "Camera"),
    "Stampante": ("Studio",),
    "Assistente vocale": ("Cucina", "Soggiorno"),
    "Dispositivo smart": ("Cucina", "Ingresso", "Bagno"),
    "Sconosciuto": ("Ingresso",),  # not recognised yet: it waits at the door
}


def assign_rooms(kinds: list[str]) -> list[str]:
    """One room per device, in the same order as ``kinds``."""
    seen: dict[str, int] = {}
    rooms = []
    for kind in kinds:
        choices = ROOM_CHOICES.get(kind, ROOM_CHOICES["Sconosciuto"])
        index = seen.get(kind, 0)
        seen[kind] = index + 1
        rooms.append(choices[index % len(choices)])
    return rooms


def effective_kind(device: dict) -> str:
    """The kind the user chose, otherwise the automatic guess."""
    if device.get("is_gateway"):
        return "Router"
    return device.get("custom_kind") or device.get("kind") or "Sconosciuto"


def display_name(device: dict) -> str:
    """Name for the label: the user's own name, then hostname, vendor, address."""
    if device.get("is_self"):
        return device.get("custom_name") or "Questo PC"
    return (device.get("custom_name") or device.get("hostname")
            or device.get("vendor") or device.get("ip") or "Dispositivo")


def is_estimated(device: dict) -> bool:
    """True when the kind is a guess that the user has not confirmed."""
    return not (device.get("is_gateway") or device.get("is_self") or device.get("custom_kind"))


def load(database: Path = DATABASE) -> Optional[dict]:
    """Read devices and flagged MACs from the archive, or None if it is not there yet.

    Returns ``{"devices": [...], "flagged": {mac, ...}}``.  A device is flagged
    while the collector holds a ``new_device`` event for it.
    """
    if not database.is_file():
        return None
    uri = database.as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=0.1)) as store:
        store.row_factory = sqlite3.Row
        try:
            rows = store.execute("SELECT * FROM devices").fetchall()
        except sqlite3.OperationalError:  # table not created yet: no scan has run
            return {"devices": [], "flagged": set()}
        devices = [dict(row) for row in rows]
        flagged = set()
        try:
            for (evidence,) in store.execute(
                "SELECT evidence FROM cases WHERE kind = ?", (lan_devices.KIND,)
            ):
                try:
                    flagged.add(json.loads(evidence).get("mac"))
                except (ValueError, AttributeError):
                    continue
        except sqlite3.OperationalError:
            pass
    return {"devices": devices, "flagged": flagged - {None}}


def summarize(devices: list[dict], flagged: Optional[set] = None) -> dict:
    """The facts written on the map: router address, network, how many devices and how many are online."""
    router = next((d for d in devices if d.get("is_gateway")), None)
    router_ip = router.get("ip") if router else None
    # The archive does not keep the prefix: home networks are almost always a /24, so the
    # label is shown as "192.168.1.x" instead of claiming a mask we do not know.
    subnet = ".".join(router_ip.split(".")[:3]) + ".x" if router_ip else None
    return {"router_ip": router_ip, "subnet": subnet, "total": len(devices),
            "online": sum(1 for d in devices if d.get("online")),
            "flagged": len({d.get("mac") for d in devices} & (flagged or set()))}


def arrange(devices: list[dict], flagged: Optional[set] = None) -> dict:
    """Place devices around the router.

    Returns ``{"router": device|None, "nodes": [...], "hidden": int}``.  Each node
    has ``device``, ``angle`` (radians), ``radius`` (0..1 of the map) and ``flagged``.
    """
    flagged = flagged or set()
    router = next((d for d in devices if d.get("is_gateway")), None)
    others = [d for d in devices if d is not router]
    # Devices that are online come first, so that a long history never hides them.
    others.sort(key=lambda d: (not d.get("online"), d.get("last_seen") or ""), reverse=False)
    shown = others[:MAX_NODES]
    hidden = len(others) - len(shown)

    def group(d):
        kind = effective_kind(d)
        return KIND_ORDER.index(kind) if kind in KIND_ORDER else len(KIND_ORDER)

    shown.sort(key=lambda d: (group(d), display_name(d).lower(), d.get("mac") or ""))

    rings, start = [], 0
    for capacity in RING_CAPACITY + (RING_CAPACITY[-1],) * 40:
        if start >= len(shown):
            break
        rings.append(shown[start:start + capacity])
        start += capacity
    nodes = []
    for index, members in enumerate(rings):
        radius = 0.8 if len(rings) == 1 else 0.68 + 0.32 * index / (len(rings) - 1)
        offset = -math.pi / 2 + (math.pi / max(len(members), 1)) * (index % 2)
        for position, device in enumerate(members):
            nodes.append({
                "device": device,
                "angle": offset + 2 * math.pi * position / len(members),
                "radius": radius,
                "flagged": device.get("mac") in flagged,
            })
    return {"router": router, "nodes": nodes, "hidden": max(hidden, 0)}


def scene_payload(data: dict) -> dict:
    """Everything the 3D page needs, as plain JSON-friendly data (no sets, no database rows)."""
    devices, flagged = data["devices"], data["flagged"]
    arranged = arrange(devices, flagged)

    def entry(device: dict) -> dict:
        return {
            "mac": device.get("mac"), "name": display_name(device), "kind": effective_kind(device),
            "ip": device.get("ip"), "online": bool(device.get("online")), "estimated": is_estimated(device),
            "vendor": device.get("vendor"), "randomized": bool(device.get("randomized")),
            "first_seen": device.get("first_seen"), "last_seen": device.get("last_seen"),
        }

    # "Questo PC" picks its room first, so it lands at the desk in the study.
    order = sorted(range(len(arranged["nodes"])), key=lambda i: not arranged["nodes"][i]["device"].get("is_self"))
    guessed = assign_rooms([effective_kind(arranged["nodes"][i]["device"]) for i in order])
    rooms = [""] * len(order)
    for i, room in zip(order, guessed):
        rooms[i] = room
    nodes = [{**entry(n["device"]), "flagged": n["flagged"], "angle": n["angle"], "radius": n["radius"], "room": room}
             for n, room in zip(arranged["nodes"], rooms)]
    router = {**entry(arranged["router"]), "room": ROOM_CHOICES["Router"][0]} if arranged["router"] else None
    return {"info": summarize(devices, flagged), "router": router, "nodes": nodes, "hidden": arranged["hidden"]}


def project(angle: float, radius: float, yaw: float, tilt: float) -> tuple[float, float, float]:
    """Turn a position on the ring plane into screen coordinates.

    ``yaw`` rotates the plane, ``tilt`` (0..1) squashes it to look at it from an
    angle.  Returns ``(x, y, depth)`` with x, y in -1..1 and depth in -1 (far) .. 1 (near).
    """
    a = angle + yaw
    return radius * math.cos(a), radius * math.sin(a) * tilt, math.sin(a) * radius
