"""Network map: the router in the middle, the devices on tilted rings around it.

It is a drawing made with QPainter, not a real 3D scene: the rings lie on a plane
that is seen from an angle (``TILT``) and turns slowly, so nearer devices are drawn
bigger and in front.  Drag with the mouse (or use the arrow keys) to turn it.
"""
import math

from PySide6.QtCore import Qt, QPointF, QRectF, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QToolTip, QWidget

from core import network_map

TILT = 0.46          # 1 = seen from above, 0 = edge-on
LIFT = 16            # how far nodes float above their shadow on the plane, in pixels
SPIN = 0.0035        # radians per frame while the map turns by itself
FRAME_MS = 33

KIND_COLORS = {
    "Router": "#65e7c5", "PC": "#6fb7ff", "Telefono": "#c58bff", "Tablet": "#e08bd9",
    "TV": "#ffb35c", "Stampante": "#9bd36b", "Assistente vocale": "#59d8e6",
    "Dispositivo smart": "#f2d95c", "Sconosciuto": "#9aa7b4",
}
ALERT = QColor("#ffb020")


def color_for(kind: str) -> QColor:
    return QColor(KIND_COLORS.get(kind, KIND_COLORS["Sconosciuto"]))


def draw_icon(p: QPainter, kind: str, r: float) -> None:
    """Draw a simple pictogram for ``kind`` inside a circle of radius ``r`` at the origin."""
    u = r / 10.0
    p.save()
    pen = QPen(QColor("#f4fbf9"), max(1.4, u * 0.2), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    if kind == "Router":
        p.drawRoundedRect(QRectF(-6 * u, 1 * u, 12 * u, 4.5 * u), u, u)
        for k in (1, 2):  # signal arcs
            p.drawArc(QRectF(-k * 2.6 * u, -k * 2.6 * u - 1.5 * u, k * 5.2 * u, k * 5.2 * u), 50 * 16, 80 * 16)
        p.drawPoint(QPointF(-3 * u, 3.2 * u))
    elif kind == "PC":
        p.drawRoundedRect(QRectF(-6.5 * u, -5.5 * u, 13 * u, 8.5 * u), u, u)
        p.drawLine(QPointF(0, 3 * u), QPointF(0, 5.5 * u))
        p.drawLine(QPointF(-3.5 * u, 5.8 * u), QPointF(3.5 * u, 5.8 * u))
    elif kind == "Telefono":
        p.drawRoundedRect(QRectF(-3.4 * u, -6.5 * u, 6.8 * u, 13 * u), 1.4 * u, 1.4 * u)
        p.drawPoint(QPointF(0, 4.6 * u))
    elif kind == "Tablet":
        p.drawRoundedRect(QRectF(-5.5 * u, -6.5 * u, 11 * u, 13 * u), 1.4 * u, 1.4 * u)
        p.drawPoint(QPointF(0, 4.8 * u))
    elif kind == "TV":
        p.drawRoundedRect(QRectF(-7 * u, -5 * u, 14 * u, 9 * u), u, u)
        p.drawLine(QPointF(-3.5 * u, 6 * u), QPointF(3.5 * u, 6 * u))
        p.drawLine(QPointF(-2 * u, -5 * u), QPointF(-4 * u, -7 * u))
        p.drawLine(QPointF(2 * u, -5 * u), QPointF(4 * u, -7 * u))
    elif kind == "Stampante":
        p.drawRect(QRectF(-4 * u, -6 * u, 8 * u, 4 * u))
        p.drawRoundedRect(QRectF(-7 * u, -2 * u, 14 * u, 6 * u), u, u)
        p.drawRect(QRectF(-4 * u, 1.5 * u, 8 * u, 5 * u))
    elif kind == "Assistente vocale":
        p.drawRoundedRect(QRectF(-4 * u, -6 * u, 8 * u, 12 * u), 3 * u, 3 * u)
        p.drawEllipse(QRectF(-4 * u, -6.8 * u, 8 * u, 3.2 * u))
    elif kind == "Dispositivo smart":
        p.drawEllipse(QRectF(-4.5 * u, -7 * u, 9 * u, 9 * u))
        p.drawLine(QPointF(-2 * u, 4 * u), QPointF(2 * u, 4 * u))
        p.drawLine(QPointF(-1.2 * u, 6.2 * u), QPointF(1.2 * u, 6.2 * u))
    else:  # unknown
        p.setFont(QFont("Segoe UI", max(8, int(u * 1.9)), QFont.Bold))
        p.drawText(QRectF(-r, -r, 2 * r, 2 * r), Qt.AlignCenter, "?")
    p.restore()


class NetworkMap(QWidget):
    device_selected = Signal(dict)   # a device was clicked; {} when the selection is cleared

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(420)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Mappa dei dispositivi di rete")
        self.arrangement = {"router": None, "nodes": [], "hidden": 0}
        self.message = "Nessuna scansione ancora."
        self.yaw = 0.0
        self.phase = 0.0
        self.selected_mac = None
        self.hover_mac = None
        self._drag_from = None
        self._dragged = False
        self.timer = QTimer(self)
        self.timer.setInterval(FRAME_MS)
        self.timer.timeout.connect(self._advance)

    # ------------------------------------------------------------------ data
    def set_data(self, data) -> None:
        """``data`` comes from ``network_map.load``; None means the archive is missing."""
        if data is None:
            self.message = "Archivio Detect non ancora disponibile."
            self.arrangement = {"router": None, "nodes": [], "hidden": 0}
        else:
            self.arrangement = network_map.arrange(data["devices"], data["flagged"])
            self.message = ("" if data["devices"] else
                            "Nessun dispositivo registrato. Il collector (Detect) li cerca ogni pochi minuti.")
        macs = {self.arrangement["router"]["mac"]} if self.arrangement["router"] else set()
        macs |= {n["device"]["mac"] for n in self.arrangement["nodes"]}
        if self.selected_mac not in macs:
            self.selected_mac = None
        self.update()

    def selected_device(self):
        for item in self.placed():
            if item["device"]["mac"] == self.selected_mac:
                return item["device"]
        return None

    # -------------------------------------------------------------- geometry
    def _scale(self):
        w, h = self.width(), self.height()
        return max(40.0, min(w / 2 - 70, (h / 2 - 56 - LIFT) / TILT))

    def placed(self):
        """Every drawable thing with its screen position, farthest first."""
        cx, cy, rx = self.width() / 2, self.height() / 2 + LIFT / 2, self._scale()
        items = []
        router = self.arrangement["router"]
        if router:
            items.append({"device": router, "x": cx, "y": cy, "depth": 0.0, "size": 30.0,
                          "flagged": False, "router": True})
        for node in self.arrangement["nodes"]:
            x, y, depth = network_map.project(node["angle"], node["radius"], self.yaw, TILT)
            items.append({"device": node["device"], "x": cx + x * rx, "y": cy + y * rx, "depth": depth,
                          "size": 19.0 * (1 + 0.22 * depth), "flagged": node["flagged"], "router": False})
        items.sort(key=lambda i: i["depth"])
        return items

    def device_at(self, pos):
        """The device under ``pos`` (nearest one wins), or None."""
        for item in reversed(self.placed()):
            if math.hypot(pos.x() - item["x"], pos.y() - (item["y"] - LIFT)) <= item["size"] + 4:
                return item["device"]
        return None

    # ----------------------------------------------------------- animation
    def showEvent(self, event):
        super().showEvent(event)
        self.timer.start()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.timer.stop()

    def _advance(self):
        self.phase = (self.phase + 0.04) % (2 * math.pi)
        if self._drag_from is None and self.hover_mac is None:
            self.yaw = (self.yaw + SPIN) % (2 * math.pi)
        self.update()

    # ----------------------------------------------------------- interaction
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_from = event.position()
            self._dragged = False
            self.setFocus()

    def mouseMoveEvent(self, event):
        if self._drag_from is not None:
            dx = event.position().x() - self._drag_from.x()
            if abs(dx) > 3 or self._dragged:
                self._dragged = True
                self.yaw = (self.yaw + dx * 0.01) % (2 * math.pi)
                self._drag_from = event.position()
                self.update()
            return
        device = self.device_at(event.position())
        mac = device["mac"] if device else None
        if mac != self.hover_mac:
            self.hover_mac = mac
            self.setCursor(Qt.PointingHandCursor if device else Qt.ArrowCursor)
            if device:
                QToolTip.showText(event.globalPosition().toPoint(), self.describe(device), self)
            else:
                QToolTip.hideText()

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        was_click = not self._dragged
        self._drag_from = None
        if was_click:
            device = self.device_at(event.position())
            self.selected_mac = device["mac"] if device else None
            self.device_selected.emit(device or {})
            self.update()

    def leaveEvent(self, event):
        self.hover_mac = None
        super().leaveEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Left, Qt.Key_Right):
            self.yaw = (self.yaw + (0.12 if event.key() == Qt.Key_Right else -0.12)) % (2 * math.pi)
            self.update()
        else:
            super().keyPressEvent(event)

    @staticmethod
    def describe(device) -> str:
        kind = network_map.effective_kind(device)
        if network_map.is_estimated(device):
            kind += " (stima)"
        lines = [network_map.display_name(device), kind, f"IP {device.get('ip') or '—'}", f"MAC {device.get('mac')}"]
        if device.get("vendor"):
            lines.append(f"Produttore: {device['vendor']}")
        if device.get("randomized"):
            lines.append("Indirizzo MAC casuale (privacy del telefono)")
        lines.append("In linea" if device.get("online") else "Non visto nell'ultima scansione")
        return "\n".join(lines)

    # --------------------------------------------------------------- painting
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        items = self.placed()
        if not items:
            p.setPen(QColor("#b5cac5"))
            p.drawText(self.rect().adjusted(24, 0, -24, 0), Qt.AlignCenter | Qt.TextWordWrap, self.message)
            return
        cx, cy, rx = self.width() / 2, self.height() / 2 + LIFT / 2, self._scale()
        self._draw_plane(p, cx, cy, rx)
        center = next((i for i in items if i["router"]), None)
        for item in items:
            if item["router"]:
                continue
            self._draw_link(p, center, item)
        for item in items:
            self._draw_node(p, item)
        if self.arrangement["hidden"]:
            p.setPen(QColor("#b5cac5"))
            p.drawText(QRectF(0, self.height() - 26, self.width() - 12, 20), Qt.AlignRight | Qt.AlignVCenter,
                       f"+ altri {self.arrangement['hidden']} dispositivi non mostrati")

    def _draw_plane(self, p, cx, cy, rx):
        radii = sorted({round(n["radius"], 3) for n in self.arrangement["nodes"]}) or [0.7]
        for radius in radii:
            p.setPen(QPen(QColor(120, 220, 200, 46), 1.2, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QPointF(cx, cy), radius * rx, radius * rx * TILT)
        glow = QRadialGradient(QPointF(cx, cy), max(radii) * rx)
        glow.setColorAt(0, QColor(101, 231, 197, 34))
        glow.setColorAt(1, QColor(101, 231, 197, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(glow))
        p.drawEllipse(QPointF(cx, cy), max(radii) * rx, max(radii) * rx * TILT)

    def _draw_link(self, p, center, item):
        if center is None:
            return
        online = bool(item["device"].get("online"))
        a = QPointF(center["x"], center["y"] - LIFT)
        b = QPointF(item["x"], item["y"] - LIFT)
        color = QColor("#ffb020") if item["flagged"] else QColor("#65e7c5")
        color.setAlpha(120 if online else 40)
        p.setPen(QPen(color, 1.3 if online else 1.0, Qt.SolidLine if online else Qt.DotLine))
        p.drawLine(a, b)
        if online:  # a small pulse travelling from the router to the device
            t = (self.phase / (2 * math.pi) + (hash(item["device"]["mac"]) % 100) / 100) % 1
            q = QPointF(a.x() + (b.x() - a.x()) * t, a.y() + (b.y() - a.y()) * t)
            pulse = QColor(color)
            pulse.setAlpha(230)
            p.setPen(Qt.NoPen)
            p.setBrush(pulse)
            p.drawEllipse(q, 2.2, 2.2)

    def _draw_node(self, p, item):
        device, x, y, r = item["device"], item["x"], item["y"], item["size"]
        kind = network_map.effective_kind(device)
        base = color_for(kind)
        online = bool(device.get("online")) or item["router"]
        selected = device["mac"] == self.selected_mac
        hovered = device["mac"] == self.hover_mac
        p.save()
        p.setOpacity(1.0 if online else 0.42)
        # shadow on the ring plane, which gives the feeling of floating
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 90))
        p.drawEllipse(QPointF(x, y), r * 0.9, r * 0.9 * TILT)
        p.setPen(QPen(QColor(base.red(), base.green(), base.blue(), 70), 1))
        p.drawLine(QPointF(x, y), QPointF(x, y - LIFT))
        top = QPointF(x, y - LIFT)
        if item["router"]:
            for k in range(3):  # pulsing rings around the router
                grow = (self.phase / (2 * math.pi) + k / 3) % 1
                ring = QColor(base)
                ring.setAlpha(int(110 * (1 - grow)))
                p.setPen(QPen(ring, 1.4))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(top, r + grow * 26, r + grow * 26)
        halo = QRadialGradient(top, r * 1.9)
        halo.setColorAt(0, QColor(base.red(), base.green(), base.blue(), 110 if (selected or hovered) else 60))
        halo.setColorAt(1, QColor(base.red(), base.green(), base.blue(), 0))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(halo))
        p.drawEllipse(top, r * 1.9, r * 1.9)
        body = QRadialGradient(QPointF(top.x() - r * 0.3, top.y() - r * 0.4), r * 1.4)
        body.setColorAt(0, base.lighter(130))
        body.setColorAt(1, base.darker(190))
        p.setPen(QPen(QColor("#ffffff") if selected else base.lighter(125), 2.2 if selected else 1.3))
        p.setBrush(QBrush(body))
        p.drawEllipse(top, r, r)
        p.translate(top)
        draw_icon(p, kind, r)
        p.translate(-top.x(), -top.y())
        if item["flagged"]:
            badge = QPointF(top.x() + r * 0.8, top.y() - r * 0.8)
            wobble = 1 + 0.12 * math.sin(self.phase * 2)
            p.setPen(QPen(QColor("#2a1d05"), 1))
            p.setBrush(ALERT)
            p.drawEllipse(badge, 7 * wobble, 7 * wobble)
            p.setPen(QColor("#2a1d05"))
            p.setFont(QFont("Segoe UI", 8, QFont.Bold))
            p.drawText(QRectF(badge.x() - 7, badge.y() - 7, 14, 14), Qt.AlignCenter, "!")
        font = QFont("Segoe UI", 9, QFont.DemiBold if (selected or item["router"]) else QFont.Normal)
        p.setFont(font)
        text = QFontMetrics(font).elidedText(network_map.display_name(device), Qt.ElideRight, 120)
        p.setPen(QColor("#f0f6f4") if online else QColor("#9fb0ac"))
        p.drawText(QRectF(x - 62, y + 6, 124, 18), Qt.AlignHCenter | Qt.AlignTop, text)
        p.restore()
