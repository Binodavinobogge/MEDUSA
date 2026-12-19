"""Read-only link to AdGuard Home or Pi-hole (a DNS filter running on your network).

What it does, and what it does not:

* It READS three things from the DNS filter's local API: the clients (who uses
  it, with name and IP), the query log (which sites a device asked for and
  which were blocked) and the statistics (totals, percent blocked, top domains).
* It never changes anything on AdGuard Home / Pi-hole. The only non-GET request
  is the Pi-hole login (POST /api/auth) and its logout.
* It sees DNS requests, not all traffic: a device that uses another DNS server
  does not show up here.
* The HTTPS certificate is always verified. Plain http is accepted only for
  local addresses (private IP, localhost, .local / .lan / single-label names),
  so a password never travels in clear text over the Internet.
* The password is never written to the settings file: it goes to the system
  keyring (Windows Credential Manager) when the `keyring` package is installed,
  otherwise it is read from the MEDUSA_DNS_PASSWORD environment variable.

Compatibility: AdGuard Home (`/control/...`) and Pi-hole v6 (`/api/...`).
Pi-hole v5 (`api.php`) is not supported.

Standard library only.
"""

import argparse
import base64
import getpass
import ipaddress
import json
import os
import sqlite3
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional

CONFIG_FILE = Path.home() / ".medusa" / "integrations.json"
KEYRING_SERVICE = "MEDUSA-dns"
PASSWORD_ENV = "MEDUSA_DNS_PASSWORD"
KINDS = ("adguard", "pihole")
TIMEOUT = 6.0
MAX_BYTES = 4 * 1024 * 1024
MAX_QUERIES = 500
LOCAL_SUFFIXES = (".local", ".lan", ".home", ".internal", ".home.arpa")

# Pi-hole v6 query statuses that mean "the filter blocked it".
PIHOLE_BLOCKED = {
    "GRAVITY", "REGEX", "DENYLIST", "EXTERNAL_BLOCKED_IP", "EXTERNAL_BLOCKED_NULL",
    "EXTERNAL_BLOCKED_NXRA", "GRAVITY_CNAME", "REGEX_CNAME", "DENYLIST_CNAME",
    "SPECIAL_DOMAIN",
}


class IntegrationError(Exception):
    """Anything that stops the link: bad settings, login refused, unreachable."""


@dataclass
class Stats:
    total: int = 0
    blocked: int = 0
    top_domains: list = field(default_factory=list)   # [(domain, count)]
    top_blocked: list = field(default_factory=list)   # [(domain, count)]

    @property
    def percent_blocked(self) -> float:
        return round(100.0 * self.blocked / self.total, 1) if self.total else 0.0


@dataclass
class Query:
    time: str          # ISO 8601, UTC
    client_ip: str
    client_name: str
    domain: str
    blocked: bool


# ---------------------------------------------------------------- settings --

def validate_url(url: str) -> str:
    """Return the base URL without trailing slash, or raise IntegrationError."""
    parts = urllib.parse.urlsplit(url.strip())
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise IntegrationError("L'indirizzo deve iniziare con http:// o https://")
    if parts.username or parts.password:
        raise IntegrationError("Non scrivere utente e password nell'indirizzo: usa i campi dedicati.")
    if parts.scheme == "http" and not _is_local_host(parts.hostname):
        raise IntegrationError(
            "http e' accettato solo per indirizzi della rete locale. "
            "Per un indirizzo esterno usa https (il certificato viene sempre verificato)."
        )
    return f"{parts.scheme}://{parts.netloc}{parts.path}".rstrip("/")


def _is_local_host(host: str) -> bool:
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        name = host.lower().rstrip(".")
        return name in ("localhost", "pi.hole") or "." not in name or name.endswith(LOCAL_SUFFIXES)
    return address.is_private or address.is_loopback or address.is_link_local


def load_config(path: Path = CONFIG_FILE) -> Optional[dict]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("kind") not in KINDS or not data.get("url"):
        return None
    return {"kind": data["kind"], "url": data["url"], "user": data.get("user", "")}


def save_config(kind: str, url: str, user: str, path: Path = CONFIG_FILE) -> None:
    """Save kind, URL and user. The password is NOT stored here."""
    if kind not in KINDS:
        raise IntegrationError("Tipo non valido: usa 'adguard' o 'pihole'.")
    url = validate_url(url)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"kind": kind, "url": url, "user": user}, indent=2), encoding="utf-8")


def store_password(user: str, password: str) -> bool:
    """Put the password in the system keyring. False when no keyring is available."""
    try:
        import keyring
        keyring.set_password(KEYRING_SERVICE, user or "-", password)
        return True
    except Exception:  # package missing or no usable backend
        return False


def read_password(user: str) -> Optional[str]:
    try:
        import keyring
        stored = keyring.get_password(KEYRING_SERVICE, user or "-")
        if stored:
            return stored
    except Exception:
        pass
    return os.environ.get(PASSWORD_ENV) or None


# --------------------------------------------------------------- transport --

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # never follow: credentials must not leave the chosen host


Transport = Callable[[str, str, dict, Optional[dict]], object]


def http_json(method: str, url: str, headers: dict, body: Optional[dict] = None) -> object:
    """One bounded JSON request. Certificates are verified (default SSL context)."""
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, method=method, headers={
        "Accept": "application/json", **({"Content-Type": "application/json"} if data else {}), **headers})
    opener = urllib.request.build_opener(_NoRedirect, urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    try:
        with opener.open(request, timeout=TIMEOUT) as response:
            raw = response.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as error:
        if error.code == 401:
            raise IntegrationError("Accesso rifiutato (401): utente o password non corretti.") from None
        if error.code == 403:
            raise IntegrationError(
                "Accesso vietato (403): non e' detto che la password sia sbagliata. AdGuard blocca "
                "per qualche minuto dopo troppi tentativi falliti: aspetta 5-10 minuti e riprova.") from None
        raise IntegrationError(f"Il server ha risposto con errore {error.code}.") from None
    except ssl.SSLError as error:
        raise IntegrationError(
            "Certificato HTTPS non attendibile. MEDUSA non disattiva mai la verifica: "
            f"usa un certificato valido oppure l'indirizzo http della rete locale. ({error})") from None
    except (urllib.error.URLError, OSError) as error:
        raise IntegrationError(f"Server non raggiungibile: {getattr(error, 'reason', error)}") from None
    if len(raw) > MAX_BYTES:
        raise IntegrationError("Risposta troppo grande, ignorata.")
    if not raw.strip():
        return {}
    try:
        return json.loads(raw)
    except ValueError:
        raise IntegrationError("Risposta non valida (non e' JSON): l'indirizzo e' quello giusto?") from None


def _iso(value) -> str:
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, timezone.utc).isoformat(timespec="seconds")
    return str(value or "")


def _pairs(items) -> list:
    """AdGuard lists top domains as [{"example.com": 12}, ...]; Pi-hole as [{"domain":..,"count":..}]."""
    result = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        if "domain" in item:
            result.append((str(item["domain"]), int(item.get("count", 0))))
        else:
            result.extend((str(k), int(v)) for k, v in item.items())
    return result


# --------------------------------------------------------------- providers --

class AdGuardHome:
    kind = "adguard"

    def __init__(self, url: str, user: str, password: str, transport: Transport = http_json):
        self.url, self.transport = validate_url(url), transport
        token = base64.b64encode(f"{user}:{password}".encode()).decode()
        self.headers = {"Authorization": f"Basic {token}"}

    def _get(self, path: str, **params) -> object:
        query = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        return self.transport("GET", f"{self.url}{path}" + (f"?{query}" if query else ""), self.headers, None)

    def check(self) -> str:
        info = self._get("/control/status")
        return f"AdGuard Home {info.get('version', '')}".strip()

    def clients(self) -> dict:
        """{ip: name} for every client that has a name."""
        data = self._get("/control/clients") or {}
        names = {}
        for client in data.get("auto_clients") or []:
            if client.get("ip") and client.get("name"):
                names[client["ip"]] = client["name"]
        for client in data.get("clients") or []:  # names given by hand win
            for identifier in client.get("ids") or []:
                if _is_ip(identifier):
                    names[identifier] = client.get("name", identifier)
        return names

    def stats(self) -> Stats:
        data = self._get("/control/stats") or {}
        return Stats(int(data.get("num_dns_queries", 0)), int(data.get("num_blocked_filtering", 0)),
                     _pairs(data.get("top_queried_domains")), _pairs(data.get("top_blocked_domains")))

    def queries(self, limit: int = 100, client: Optional[str] = None) -> list:
        limit = max(1, min(int(limit), MAX_QUERIES))
        data = self._get("/control/querylog", limit=limit, search=client) or {}
        result = []
        for row in data.get("data") or []:
            result.append(Query(
                _iso(row.get("time")), row.get("client", ""),
                (row.get("client_info") or {}).get("name", ""),
                (row.get("question") or {}).get("name", ""),
                str(row.get("reason", "")).startswith("Filtered")))
        return result


class PiHole:
    """Pi-hole v6. The login gives a session id that is closed again by close()."""
    kind = "pihole"

    def __init__(self, url: str, user: str, password: str, transport: Transport = http_json):
        self.url, self.transport, self.password, self.sid = validate_url(url), transport, password, None

    def _login(self) -> None:
        reply = self.transport("POST", f"{self.url}/api/auth", {}, {"password": self.password}) or {}
        session = reply.get("session") or {}
        if not session.get("valid") or not session.get("sid"):
            raise IntegrationError("Accesso rifiutato: controlla la password di Pi-hole.")
        self.sid = session["sid"]

    def _get(self, path: str, **params) -> object:
        if self.sid is None:
            self._login()
        query = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        return self.transport("GET", f"{self.url}{path}" + (f"?{query}" if query else ""), {"sid": self.sid}, None)

    def close(self) -> None:
        if self.sid:
            try:
                self.transport("DELETE", f"{self.url}/api/auth", {"sid": self.sid}, None)
            except IntegrationError:
                pass
            self.sid = None

    def check(self) -> str:
        self._get("/api/stats/summary")
        return "Pi-hole"

    def clients(self) -> dict:
        data = self._get("/api/network/devices") or {}
        names = {}
        for device in data.get("devices") or []:
            for entry in device.get("ips") or []:
                if entry.get("ip") and entry.get("name"):
                    names[entry["ip"]] = entry["name"]
        return names

    def stats(self) -> Stats:
        queries = (self._get("/api/stats/summary") or {}).get("queries") or {}
        top = (self._get("/api/stats/top_domains", blocked="false", count=10) or {}).get("domains")
        top_blocked = (self._get("/api/stats/top_domains", blocked="true", count=10) or {}).get("domains")
        return Stats(int(queries.get("total", 0)), int(queries.get("blocked", 0)), _pairs(top), _pairs(top_blocked))

    def queries(self, limit: int = 100, client: Optional[str] = None) -> list:
        limit = max(1, min(int(limit), MAX_QUERIES))
        data = self._get("/api/queries", length=limit, client_ip=client) or {}
        result = []
        for row in data.get("queries") or []:
            who = row.get("client") or {}
            result.append(Query(_iso(row.get("time")), who.get("ip", ""), who.get("name") or "",
                                row.get("domain", ""), row.get("status") in PIHOLE_BLOCKED))
        return result


def _is_ip(text: str) -> bool:
    try:
        ipaddress.ip_address(text)
        return True
    except ValueError:
        return False


def connect(kind: str, url: str, user: str, password: str, transport: Transport = http_json):
    providers = {"adguard": AdGuardHome, "pihole": PiHole}
    if kind not in providers:
        raise IntegrationError("Tipo non valido: usa 'adguard' o 'pihole'.")
    return providers[kind](url, user, password, transport)


# ------------------------------------------------------- MEDUSA connection --

def apply_names(store: sqlite3.Connection, names: dict) -> int:
    """Give a name to known devices that have none. Never overwrites a name the
    router found or one the user typed (custom_name). Returns how many were filled."""
    filled = 0
    for ip, name in names.items():
        cursor = store.execute(
            "UPDATE devices SET hostname=? WHERE ip=? AND (hostname IS NULL OR hostname='')", (name, ip))
        filled += cursor.rowcount
    store.commit()
    return filled


# --------------------------------------------------------------------- CLI --

def main() -> None:
    parser = argparse.ArgumentParser(description="Collega MEDUSA ad AdGuard Home o Pi-hole (sola lettura).")
    parser.add_argument("--kind", choices=KINDS, help="adguard oppure pihole")
    parser.add_argument("--url", help="es. http://192.168.1.2:3000 (AdGuard) o http://192.168.1.2 (Pi-hole)")
    parser.add_argument("--user", default="", help="utente (solo AdGuard Home)")
    parser.add_argument("--save", action="store_true", help="salva indirizzo e utente; la password va nel portachiavi")
    parser.add_argument("--queries", type=int, metavar="N", default=0, help="mostra le ultime N richieste DNS")
    args = parser.parse_args()
    config = {"kind": args.kind, "url": args.url, "user": args.user} if args.kind and args.url else load_config()
    if not config:
        print("Nessuna configurazione: usa --kind e --url (vedi --help).")
        return
    password = read_password(config["user"]) or getpass.getpass("Password: ")
    try:
        provider = connect(config["kind"], config["url"], config["user"], password)
        print("Collegato:", provider.check())
        if args.save:
            save_config(config["kind"], config["url"], config["user"])
            print("Impostazioni salvate in", CONFIG_FILE)
            print("Password salvata nel portachiavi." if store_password(config["user"], password) else
                  f"Portachiavi non disponibile: imposta la variabile {PASSWORD_ENV} (la password non e' stata salvata).")
        stats = provider.stats()
        print(f"Richieste: {stats.total} · bloccate: {stats.blocked} ({stats.percent_blocked}%)")
        for domain, count in stats.top_blocked[:5]:
            print(f"  bloccato  {domain}  x{count}")
        clients = provider.clients()
        print(f"Client con nome: {len(clients)}")
        for ip, name in sorted(clients.items()):
            print(f"  {ip:<15} {name}")
        if args.queries:
            for q in provider.queries(args.queries):
                print(f"  {q.time}  {q.client_ip:<15} {'BLOCCATA' if q.blocked else 'ok      '} {q.domain}")
        if hasattr(provider, "close"):
            provider.close()
    except IntegrationError as error:
        print(f"Errore: {error}")
        sys.exit(1)


if __name__ == "__main__":
    main()
