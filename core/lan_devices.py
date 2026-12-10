"""Find the devices on the local network and remember them.

What it does, and what it does not:

* It lists who is on *your* network (router, PCs, phones, TVs...) with the
  facts the network itself gives: IP address, MAC address, name if the router
  knows it, manufacturer if the MAC prefix is known.
* It sees *who is there*, not what each device does on the Internet.
* The device type is a guess from the name and manufacturer. Many phones use a
  random MAC address ("indirizzo Wi-Fi privato"): they show up with no
  manufacturer, and the user can name them by hand.

How it finds them without special privileges: it sends one tiny UDP packet to
each address of the local subnet, which makes the operating system ask "who has
this address?" (ARP), and then reads the ARP table the system already keeps.
Only private IPv4 networks up to 1024 addresses are ever probed.

Standard library only (plus psutil, which MEDUSA already needs).
"""

import argparse
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime, timezone
import ipaddress
import json
from pathlib import Path
import re
import socket
import sqlite3
import ssl
import subprocess
import sys
import time
from typing import NamedTuple, Optional

KIND = "new_device"
MAX_HOSTS = 1024
SWEEP_WAIT = 1.5  # seconds the system gets to resolve addresses after the probe
NAME_TIMEOUT = 1.5
OUI_FILE = Path.home() / ".medusa" / "oui.txt"
OUI_URL = "https://standards-oui.ieee.org/oui/oui.txt"

DEVICE_KINDS = (
    "Router", "PC", "Telefono", "Tablet", "TV", "Stampante",
    "Assistente vocale", "Dispositivo smart", "Sconosciuto",
)


class Network(NamedTuple):
    gateway: str
    local_ip: str
    prefix: int
    interface: str


# ---------------------------------------------------------------- MAC helpers

def normalize_mac(text: str) -> Optional[str]:
    """'AA-BB-CC-DD-EE-FF' or 'aa:bb:...' -> 'aa:bb:cc:dd:ee:ff', else None."""
    parts = re.split(r"[-:]", text.strip().lower())
    if len(parts) != 6 or not all(re.fullmatch(r"[0-9a-f]{2}", p) for p in parts):
        return None
    return ":".join(parts)


def is_randomized(mac: str) -> bool:
    """True if the 'locally administered' bit is set: the MAC was not assigned
    by a manufacturer (typical of the private Wi-Fi address of modern phones)."""
    return bool(int(mac[:2], 16) & 0b10)


def usable_neighbor(ip: str, mac: str, network: ipaddress.IPv4Network) -> bool:
    """Drop broadcast, multicast and addresses outside the local subnet."""
    try:
        address = ipaddress.IPv4Address(ip)
    except ValueError:
        return False
    if address not in network or address in (network.network_address, network.broadcast_address):
        return False
    if address.is_multicast or address.is_loopback:
        return False
    first = int(mac[:2], 16)
    return mac != "ff:ff:ff:ff:ff:ff" and not first & 1  # bit 0 set = multicast


# ------------------------------------------------------- reading the system

def parse_arp_windows(text: str, interface_ip: str) -> list[tuple[str, str]]:
    """Dynamic entries of ``arp -a`` for the section of one interface."""
    found, inside = [], False
    for line in text.splitlines():
        header = re.match(r"^\S+:\s+(\d+\.\d+\.\d+\.\d+)\s+---", line.strip())
        if header:
            inside = header.group(1) == interface_ip
            continue
        if not inside:
            continue
        match = re.match(
            r"^\s*(\d+\.\d+\.\d+\.\d+)\s+([0-9a-fA-F-]{17})\s+(\S+)", line
        )
        # "dinamico" (it) / "dynamic" (en): static entries are multicast and the like.
        if match and match.group(3).lower() in ("dinamico", "dynamic"):
            mac = normalize_mac(match.group(2))
            if mac:
                found.append((match.group(1), mac))
    return found


def parse_arp_linux(text: str, interface: str) -> list[tuple[str, str]]:
    found = []
    for line in text.splitlines()[1:]:
        parts = line.split()
        if len(parts) < 6 or parts[5] != interface:
            continue
        mac = normalize_mac(parts[3])
        if mac and int(parts[2], 16) & 0x2:  # flag 0x2: entry complete
            found.append((parts[0], mac))
    return found


def parse_route_windows(text: str) -> Optional[str]:
    """Default gateway with the lowest metric from ``route print -4``."""
    best = None
    for line in text.splitlines():
        match = re.match(
            r"^\s*0\.0\.0\.0\s+0\.0\.0\.0\s+(\d+\.\d+\.\d+\.\d+)\s+\S+\s+(\d+)", line
        )
        if match and (best is None or int(match.group(2)) < best[0]):
            best = (int(match.group(2)), match.group(1))
    return best[1] if best else None


def parse_route_linux(text: str) -> Optional[tuple[str, str]]:
    """(gateway, interface) of the default route from /proc/net/route."""
    best = None
    for line in text.splitlines()[1:]:
        parts = line.split()
        if len(parts) < 8 or parts[1] != "00000000" or not int(parts[3], 16) & 0x2:
            continue
        gateway = socket.inet_ntoa(bytes.fromhex(parts[2])[::-1])
        metric = int(parts[6])
        if best is None or metric < best[0]:
            best = (metric, gateway, parts[0])
    return (best[1], best[2]) if best else None


def _run(command: list[str]) -> str:
    return subprocess.run(
        command, capture_output=True, text=True, timeout=10, errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ).stdout


def find_network() -> Optional[Network]:
    """The network that has the default gateway, or None if offline."""
    import psutil

    if sys.platform == "win32":
        gateway = parse_route_windows(_run(["route", "print", "-4"]))
        interface = None
    else:
        try:
            route = parse_route_linux(Path("/proc/net/route").read_text())
        except OSError:
            return None
        gateway, interface = route if route else (None, None)
    if not gateway:
        return None
    for name, addresses in psutil.net_if_addrs().items():
        if interface and name != interface:
            continue
        for address in addresses:
            if address.family != socket.AF_INET or not address.netmask:
                continue
            network = ipaddress.IPv4Interface(f"{address.address}/{address.netmask}")
            if ipaddress.IPv4Address(gateway) in network.network:
                return Network(gateway, address.address, network.network.prefixlen, name)
    return None


def probe_hosts(network: Network) -> list[str]:
    """Addresses worth probing, or [] for networks MEDUSA must not sweep."""
    subnet = ipaddress.IPv4Network(f"{network.local_ip}/{network.prefix}", strict=False)
    if not subnet.is_private or subnet.num_addresses - 2 > MAX_HOSTS:
        return []
    return [str(h) for h in subnet.hosts() if str(h) != network.local_ip]


def sweep(network: Network) -> None:
    """Send one UDP packet to every address so the system learns their MACs."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.setblocking(False)
        sock.bind((network.local_ip, 0))
        for host in probe_hosts(network):
            try:
                sock.sendto(b"\x00", (host, 9))  # "discard" port: nothing answers
            except OSError:
                pass  # buffer full or unreachable: the next scan will retry
    finally:
        sock.close()
    time.sleep(SWEEP_WAIT)


def read_neighbors(network: Network) -> list[tuple[str, str]]:
    if sys.platform == "win32":
        pairs = parse_arp_windows(_run(["arp", "-a"]), network.local_ip)
    else:
        try:
            pairs = parse_arp_linux(Path("/proc/net/arp").read_text(), network.interface)
        except OSError:
            return []
    subnet = ipaddress.IPv4Network(f"{network.local_ip}/{network.prefix}", strict=False)
    return [(ip, mac) for ip, mac in pairs if usable_neighbor(ip, mac, subnet)]


def own_mac(interface: str) -> Optional[str]:
    import psutil

    for address in psutil.net_if_addrs().get(interface, []):
        if address.family == psutil.AF_LINK:
            return normalize_mac(address.address)
    return None


# ----------------------------------------------------- names, vendors, types

def resolve_names(ips: list[str], timeout: float = NAME_TIMEOUT) -> dict[str, str]:
    """Reverse DNS for several addresses at once, giving up after ``timeout``."""
    if not ips:
        return {}
    pool = ThreadPoolExecutor(max_workers=min(16, len(ips)))
    futures = {pool.submit(socket.gethostbyaddr, ip): ip for ip in ips}
    done, _ = wait(futures, timeout=timeout)
    pool.shutdown(wait=False, cancel_futures=True)
    names = {}
    for future in done:
        try:
            names[futures[future]] = future.result()[0]
        except (OSError, UnicodeError):
            pass
    return names


def parse_oui(text: str) -> dict[str, str]:
    """IEEE ``oui.txt``: lines like ``AA-BB-CC   (hex)\\t\\tVendor Name``."""
    table = {}
    for line in text.splitlines():
        match = re.match(r"^\s*([0-9A-Fa-f]{2}-[0-9A-Fa-f]{2}-[0-9A-Fa-f]{2})\s+\(hex\)\s+(.+?)\s*$", line)
        if match:
            table[match.group(1).replace("-", ":").lower()] = match.group(2)
    return table


def load_oui(path: Path = OUI_FILE) -> dict[str, str]:
    try:
        return parse_oui(path.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return {}


def vendor_for(mac: str, table: dict[str, str]) -> Optional[str]:
    """Manufacturer from the MAC prefix. A random MAC has no manufacturer."""
    if is_randomized(mac):
        return None
    return table.get(mac[:8])


def update_oui(path: Path = OUI_FILE) -> int:
    """Download the public IEEE list (the only outbound request of this module,
    and only when the user asks for it). Returns the number of prefixes."""
    from urllib.request import Request, urlopen

    request = Request(OUI_URL, headers={"User-Agent": "MEDUSA"})
    with urlopen(request, timeout=30) as response:
        text = response.read().decode("utf-8", errors="replace")
    return _save_oui(text, path)


def _save_oui(text: str, path: Path) -> int:
    table = parse_oui(text)
    if len(table) < 1000:
        raise ValueError("Il file non sembra l'elenco IEEE dei produttori: non lo salvo.")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return len(table)


def import_oui(source: Path, path: Path = OUI_FILE) -> int:
    """Use an ``oui.txt`` the user downloaded with the browser. Returns the prefixes."""
    return _save_oui(source.read_text(encoding="utf-8", errors="replace"), path)


_KIND_WORDS = (
    ("Tablet", {"ipad", "tablet", "tab"}),
    ("Telefono", {"iphone", "android", "galaxy", "pixel", "redmi", "oneplus", "huawei", "oppo"}),
    ("TV", {"tv", "bravia", "roku", "chromecast", "firetv", "webos", "appletv", "smarttv"}),
    ("Stampante", {"printer", "epson", "canon", "brother", "laserjet", "officejet", "deskjet"}),
    ("Assistente vocale", {"echo", "alexa", "homepod", "nest", "googlehome"}),
    ("Dispositivo smart", {"esp", "tasmota", "shelly", "tuya", "sonoff", "hue"}),
    ("PC", {"pc", "desktop", "laptop", "notebook", "macbook", "imac", "workstation"}),
)


def guess_kind(hostname: Optional[str], vendor: Optional[str]) -> str:
    """A guess, not a fact: the UI must call it 'stima' and let the user fix it."""
    text = f"{hostname or ''} {vendor or ''}".lower()
    tokens = set(re.split(r"[^a-z0-9]+", text))
    for kind, words in _KIND_WORDS:
        if tokens & words:
            return kind
    return "Sconosciuto"


# ------------------------------------------------------------------ scanning

def scan(network: Network, oui: Optional[dict[str, str]] = None) -> list[dict]:
    """One observation per device currently on the network, this PC included."""
    oui = load_oui() if oui is None else oui
    sweep(network)
    neighbors = dict(read_neighbors(network))  # ip -> mac
    names = resolve_names(list(neighbors))
    devices = []
    for ip, mac in sorted(neighbors.items(), key=lambda item: ipaddress.IPv4Address(item[0])):
        hostname = names.get(ip)
        vendor = vendor_for(mac, oui)
        is_gateway = ip == network.gateway
        devices.append({
            "mac": mac, "ip": ip, "hostname": hostname, "vendor": vendor,
            "randomized": is_randomized(mac), "is_gateway": is_gateway, "is_self": False,
            "kind": "Router" if is_gateway else guess_kind(hostname, vendor),
        })
    mine = own_mac(network.interface) if sys.platform != "win32" else _windows_own_mac(network.local_ip)
    if mine:
        devices.append({
            "mac": mine, "ip": network.local_ip, "hostname": socket.gethostname(),
            "vendor": vendor_for(mine, oui), "randomized": is_randomized(mine),
            "is_gateway": False, "is_self": True, "kind": "PC",
        })
    return devices


def _windows_own_mac(local_ip: str) -> Optional[str]:
    import psutil

    for addresses in psutil.net_if_addrs().values():
        if any(a.family == socket.AF_INET and a.address == local_ip for a in addresses):
            for a in addresses:
                if a.family == psutil.AF_LINK:
                    return normalize_mac(a.address)
    return None


# ------------------------------------------------------------------- storage

def ensure_schema(store: sqlite3.Connection) -> None:
    store.execute(
        """
        CREATE TABLE IF NOT EXISTS devices (
            mac TEXT PRIMARY KEY,
            ip TEXT,
            hostname TEXT,
            vendor TEXT,
            randomized INTEGER NOT NULL DEFAULT 0,
            kind TEXT NOT NULL DEFAULT 'Sconosciuto',
            custom_name TEXT,
            custom_kind TEXT,
            is_gateway INTEGER NOT NULL DEFAULT 0,
            is_self INTEGER NOT NULL DEFAULT 0,
            online INTEGER NOT NULL DEFAULT 0,
            first_seen TEXT NOT NULL,
            last_seen TEXT NOT NULL
        )
        """
    )


def record_scan(store: sqlite3.Connection, observed: list[dict], now: Optional[str] = None) -> list[dict]:
    """Update the devices table and create one event per never-seen device.

    The very first scan only builds the baseline: everything already on the
    network is "known", otherwise a fresh install would open an event for every
    device at home. Returns the devices that were new.
    """
    from core import defender_events

    defender_events.ensure_schema(store)
    ensure_schema(store)
    now = now or datetime.now(timezone.utc).isoformat()
    baseline = store.execute("SELECT COUNT(*) FROM devices").fetchone()[0] == 0
    known = {row[0] for row in store.execute("SELECT mac FROM devices")}
    seen = {d["mac"] for d in observed}
    new = []
    with store:
        for d in observed:
            if d["mac"] not in known:
                store.execute(
                    "INSERT INTO devices (mac, ip, hostname, vendor, randomized, kind, is_gateway,"
                    " is_self, online, first_seen, last_seen) VALUES (?,?,?,?,?,?,?,?,1,?,?)",
                    (d["mac"], d["ip"], d["hostname"], d["vendor"], int(d["randomized"]),
                     d["kind"], int(d["is_gateway"]), int(d["is_self"]), now, now),
                )
                if not baseline:
                    new.append(d)
                    store.execute(
                        "INSERT OR IGNORE INTO cases (observed_at, kind, evidence, source_key)"
                        " VALUES (?,?,?,?)",
                        (now, KIND, json.dumps(d, ensure_ascii=False), f"device:{d['mac']}"),
                    )
            else:
                # A name or manufacturer once found is kept if this scan could not read it.
                store.execute(
                    "UPDATE devices SET ip=?, hostname=COALESCE(?, hostname),"
                    " vendor=COALESCE(?, vendor), randomized=?, kind=?, is_gateway=?, is_self=?,"
                    " online=1, last_seen=? WHERE mac=?",
                    (d["ip"], d["hostname"], d["vendor"], int(d["randomized"]), d["kind"],
                     int(d["is_gateway"]), int(d["is_self"]), now, d["mac"]),
                )
        store.executemany(
            "UPDATE devices SET online=0 WHERE mac=?", [(m,) for m in known - seen]
        )
    return new


def network_problem(network: Optional[Network]) -> Optional[str]:
    """Why no scan can run on this network, in plain words; None when it can."""
    if network is None:
        return ("Nessuna rete con router (gateway) trovata: il PC e' offline, oppure il router non e' "
                "nella stessa rete di nessuna scheda di rete (VPN o scheda virtuale come VirtualBox?).")
    subnet = ipaddress.IPv4Network(f"{network.local_ip}/{network.prefix}", strict=False)
    if not subnet.is_private:
        return f"La rete {subnet} non e' privata: MEDUSA non la scansiona."
    if subnet.num_addresses - 2 > MAX_HOSTS:
        return (f"La rete {subnet} ha {subnet.num_addresses - 2} indirizzi: sopra il limite di {MAX_HOSTS}, "
                "MEDUSA non la scansiona.")
    return None


def diagnose() -> list[str]:
    """Every step of a scan, one line each, to see where it stops (nothing is stored)."""
    import psutil

    lines = [f"Sistema: {sys.platform}"]
    if sys.platform == "win32":
        gateway = parse_route_windows(_run(["route", "print", "-4"]))
        lines.append(f"Gateway predefinito (route print): {gateway or 'NON TROVATO'}")
    for name, addresses in psutil.net_if_addrs().items():
        for a in addresses:
            if a.family == socket.AF_INET:
                lines.append(f"Scheda '{name}': {a.address} maschera {a.netmask}")
    network = find_network()
    if network is None:
        lines.append("Rete scelta: NESSUNA")
    else:
        lines.append(f"Rete scelta: {network.local_ip}/{network.prefix} (scheda '{network.interface}'), router {network.gateway}")
    problem = network_problem(network)
    if problem:
        lines.append("PROBLEMA: " + problem)
        return lines
    lines.append(f"Indirizzi da sondare: {len(probe_hosts(network))}")
    devices = scan(network)
    lines.append(f"Dispositivi trovati: {len(devices)}")
    if len(devices) <= 1 and sys.platform == "win32":
        lines.append("Uscita grezza di 'arp -a':")
        lines.extend("  " + row for row in _run(["arp", "-a"]).splitlines()[:40])
    return lines


def poll(store: sqlite3.Connection, network: Optional[Network] = None) -> int:
    """One scan, stored. Returns the number of new devices (events created)."""
    network = network or find_network()
    if network_problem(network):
        return 0
    return len(record_scan(store, scan(network)))


def main() -> None:
    parser = argparse.ArgumentParser(description="Elenca i dispositivi della rete locale.")
    parser.add_argument("--update-oui", action="store_true",
                        help="Scarica l'elenco pubblico dei produttori (IEEE) in ~/.medusa/oui.txt")
    parser.add_argument("--diagnose", action="store_true",
                        help="Mostra ogni passo della scansione e dove si ferma (non salva nulla)")
    parser.add_argument("--import-oui", type=Path, metavar="FILE",
                        help="Importa un oui.txt scaricato a mano con il browser")
    args = parser.parse_args()
    if args.import_oui:
        try:
            print(f"Elenco produttori importato: {import_oui(args.import_oui)} prefissi.")
        except (OSError, ValueError) as error:
            print(f"Importazione non riuscita: {error}")
        return
    if args.update_oui:
        try:
            print(f"Elenco produttori salvato: {update_oui()} prefissi.")
        except ssl.SSLError as error:
            print(
                "Download rifiutato: il certificato del sito non e' considerato attendibile da Python\n"
                "(di solito un antivirus, una VPN o un proxy che ispeziona il traffico HTTPS).\n"
                "MEDUSA non disattiva il controllo dei certificati. Scarica il file col browser da\n"
                f"  {OUI_URL}\n"
                "e importalo con:  python -m core.lan_devices --import-oui <percorso del file>\n"
                f"({error})"
            )
        except (OSError, ValueError) as error:  # URLError is an OSError
            print(f"Download non riuscito: {error}")
        return
    if args.diagnose:
        print("\n".join(diagnose()))
        return
    network = find_network()
    problem = network_problem(network)
    if problem:
        print(problem)
        return
    print(f"Rete {network.local_ip}/{network.prefix} · router {network.gateway}")
    for d in scan(network):
        label = "router" if d["is_gateway"] else "questo PC" if d["is_self"] else d["kind"] + " (stima)"
        print(f"{d['ip']:<15} {d['mac']}  {label:<22} {d['hostname'] or '-'}  {d['vendor'] or ''}")


if __name__ == "__main__":
    main()
