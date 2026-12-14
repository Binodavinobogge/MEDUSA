"""3D network map: a WebGL page (ui/web) shown inside QtWebEngine.

The page draws the scene; this widget only feeds it data and listens to it. Python talks to the
page with ``runJavaScript``; the page talks back with console lines that start with ``MEDUSA:``
(``ready``, ``select:<mac>``, ``nowebgl``). No network access is involved: the page is a local
file and everything it needs is bundled with it.
"""
import json
from pathlib import Path

from PySide6.QtCore import QUrl, Signal
from PySide6.QtWebEngineCore import QWebEnginePage
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QVBoxLayout, QWidget

from core import network_map

PAGE = Path(__file__).with_name("web") / "index.html"
PREFIX = "MEDUSA:"


def parse_event(text: str):
    """``"MEDUSA:select:aa:bb"`` -> ``("select", "aa:bb")``; None for any other console line."""
    if not text.startswith(PREFIX):
        return None
    kind, _, value = text[len(PREFIX):].partition(":")
    return kind, value


class _Page(QWebEnginePage):
    event = Signal(str, str)

    def javaScriptConsoleMessage(self, level, message, line, source):
        parsed = parse_event(message)
        if parsed:
            self.event.emit(*parsed)


class WebMap(QWidget):
    device_selected = Signal(dict)   # {} when the selection is cleared
    failed = Signal(str)             # the page cannot draw (no WebGL, load error, render crash)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAccessibleName("Mappa 3D dei dispositivi di rete")
        self.ready = False
        self._pending = []
        self._devices = {}
        self._selected = None
        self.view = QWebEngineView(self)
        self.page = _Page(self.view)
        self.view.setPage(self.page)
        self.page.event.connect(self._on_event)
        self.page.loadFinished.connect(lambda ok: None if ok else self.failed.emit("caricamento della pagina 3D non riuscito"))
        self.page.renderProcessTerminated.connect(lambda *_: self.failed.emit("il motore di rendering si è fermato"))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.view)
        self.view.load(QUrl.fromLocalFile(str(PAGE)))

    # ------------------------------------------------------------------ data
    def set_data(self, data) -> None:
        if data is None:
            self._devices = {}
            self.set_message("Archivio Detect non ancora disponibile.")
            self._call("setScene", {"info": None, "router": None, "nodes": [], "hidden": 0})
            return
        payload = network_map.scene_payload(data)
        self._devices = {d["mac"]: d for d in data["devices"]}
        if not data["devices"]:
            self.set_message("Nessun dispositivo registrato. Il collector (Detect) li cerca ogni pochi minuti.")
        else:
            self.set_message("")
        if self._selected not in self._devices:
            self._selected = None
        self._call("setScene", payload)

    def set_message(self, text: str) -> None:
        self._call("setMessage", text)

    def selected_device(self):
        return self._devices.get(self._selected)

    # ----------------------------------------------------------------- bridge
    def _call(self, name, argument) -> None:
        script = f"window.MedusaMap && window.MedusaMap.{name}({json.dumps(argument)});"
        if self.ready:
            self.page.runJavaScript(script)
        else:
            # keep only the latest call of each kind until the page says it is ready
            self._pending = [(n, s) for n, s in self._pending if n != name] + [(name, script)]

    def _on_event(self, kind: str, value: str) -> None:
        if kind == "ready":
            self.ready = True
            pending, self._pending = self._pending, []
            for _, script in pending:
                self.page.runJavaScript(script)
        elif kind == "select":
            self._selected = value if value in self._devices else None
            self.device_selected.emit(self._devices.get(self._selected, {}))
        elif kind == "nowebgl":
            self.failed.emit("WebGL non disponibile")
