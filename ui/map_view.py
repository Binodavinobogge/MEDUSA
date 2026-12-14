"""The map shown in the dashboard: the 3D (WebGL) view, or the classic QPainter one as a fallback.

The 3D view needs QtWebEngine and WebGL. If either is missing, or the page fails while running,
the classic map takes over so the dashboard never ends up with an empty space. Set the
environment variable ``MEDUSA_MAP=classic`` to force the classic map.
"""
import os

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QStackedWidget

from ui.network_map import NetworkMap


def choose_backend(env=None, webengine_available=True) -> str:
    """Return "classic" or "web"."""
    env = os.environ if env is None else env
    if env.get("MEDUSA_MAP", "").strip().lower() == "classic" or not webengine_available:
        return "classic"
    return "web"


def _load_web():
    try:
        from ui.map_web import WebMap
    except ImportError:  # QtWebEngine is not installed
        return None
    return WebMap


class MapView(QStackedWidget):
    device_selected = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.classic = NetworkMap()
        self.classic.device_selected.connect(self.device_selected)
        self.addWidget(self.classic)
        self.web = None
        self.fallback_reason = None
        self._data = None
        self._message = None
        web_class = _load_web()
        if choose_backend(webengine_available=web_class is not None) == "web":
            self.web = web_class()
            self.web.device_selected.connect(self.device_selected)
            self.web.failed.connect(self._fall_back)
            self.addWidget(self.web)
            self.setCurrentWidget(self.web)

    @property
    def active(self):
        return self.currentWidget()

    def _fall_back(self, reason: str) -> None:
        if self.web is None:
            return
        self.fallback_reason = reason
        self.setCurrentWidget(self.classic)
        self.web.deleteLater()
        self.web = None
        if self._data is not None or self._message is not None:
            self.classic.set_data(self._data)
            if self._message is not None:
                self.set_message(self._message)

    def set_data(self, data) -> None:
        self._data = data
        self._message = None
        self.active.set_data(data)

    def set_message(self, text: str) -> None:
        self._message = text
        if self.web is not None:
            self.web.set_message(text)
        else:
            self.classic.message = text
            self.classic.update()

    def selected_device(self):
        return self.active.selected_device()
