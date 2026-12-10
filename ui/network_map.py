"""Network map: the router as a shield on a ring of light, the devices on round pedestals around it.

It is a drawing made with QPainter, not a real 3D scene: the pedestals stand on a tilted ring
that turns slowly; nearer ones are drawn bigger and in front, farther ones smaller and fainter.
Drag with the mouse (or use the arrow keys) to turn it.
"""
import math
import zlib

from PySide6.QtCore import Qt, QPointF, QRectF, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient, QTransform
from PySide6.QtWidgets import QToolTip, QWidget

from core import network_map

TILT = 0.5          # 1 = seen from above, 0 = edge-on
LIFT = 22            # how far nodes float above their shadow on the plane, in pixels
PEDESTAL = 40.0      # radius of a device's round pedestal, in pixels, before perspective
SPIN = 0.0035        # radians per frame while the map turns by itself
FRAME_MS = 33

KIND_COLORS = {
    "Router": "#5cc8ff", "PC": "#6fb7ff", "Telefono": "#c58bff", "Tablet": "#e08bd9",
    "TV": "#ffb35c", "Stampante": "#9bd36b", "Assistente vocale": "#59d8e6",
    "Dispositivo smart": "#f2d95c", "Sconosciuto": "#9aa7b4",
}
ALERT = QColor("#ffb020")


def color_for(kind: str) -> QColor:
    return QColor(KIND_COLORS.get(kind, KIND_COLORS["Sconosciuto"]))


def draw_icon(p: QPainter, kind: str, r: float, color=None) -> None:
    """Draw a simple pictogram for ``kind`` inside a circle of radius ``r`` at the origin."""
    u = r / 10.0
    p.save()
    pen = QPen(color or QColor("#f4fbf9"), max(1.6, u * 0.3), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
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
        self.setMinimumHeight(460)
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
        unit = self._unit()
        return max(40.0, min(w / 2 - PEDESTAL * unit * 1.6, (h / 2 - 108 * unit) / TILT))

    def _unit(self):
        """Pedestals shrink on a small map and grow a little on a big one."""
        return max(0.55, min(1.15, self.width() / 900, self.height() / 520))

    def _center(self):
        return self.width() / 2, self.height() / 2 + 18

    def placed(self):
        """Every drawable thing with its screen position, farthest first.

        Each device stands on a round pedestal on the ring; ``x, y`` is the middle of the
        pedestal and its floating icon, which is also the area that reacts to the mouse.
        """
        cx, cy = self._center()
        rx = self._scale()
        count = len(self.arrangement["nodes"])
        shrink = 1.0 if count <= 14 else max(0.6, 1 - (count - 14) / 90)
        items = []
        router = self.arrangement["router"]
        if router:
            items.append({"device": router, "x": cx, "y": cy - 40, "depth": 0.0, "w": 110.0, "h": 120.0,
                          "sx": 1.0, "shear": 0.0, "flagged": False, "router": True})
        for node in self.arrangement["nodes"]:
            x, y, depth = network_map.project(node["angle"], node["radius"], self.yaw, TILT)
            scale = shrink * self._unit() * (1 + 0.18 * depth)
            items.append({"device": node["device"], "x": cx + x * rx, "y": cy + y * rx - 14 * scale, "depth": depth,
                          "w": PEDESTAL * 2 * scale, "h": 84 * scale, "sx": 1.0, "shear": 0.0,
                          "scale": scale, "flagged": node["flagged"], "router": False})
        items.sort(key=lambda i: i["depth"])
        return items

    @staticmethod
    def card_transform(item) -> QTransform:
        t = QTransform()
        t.translate(item["x"], item["y"])
        return t

    def device_at(self, pos):
        """The device whose pedestal is under ``pos`` (the nearest one wins), or None."""
        for item in reversed(self.placed()):
            if abs(pos.x() - item["x"]) <= item["w"] / 2 and abs(pos.y() - item["y"]) <= item["h"] / 2:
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
        self._draw_backdrop(p)
        items = self.placed()
        if not items:
            p.setPen(QColor("#9fb4c8"))
            p.drawText(self.rect().adjusted(24, 0, -24, 0), Qt.AlignCenter | Qt.TextWordWrap, self.message)
            return
        cx, cy = self._center()
        center = next((i for i in items if i["router"]), None)
        nodes = [i for i in items if not i["router"]]
        if center:
            for item in nodes:
                self._draw_link(p, item, cx, cy)
        back = [i for i in nodes if i["depth"] < 0]
        front = [i for i in nodes if i["depth"] >= 0]
        for item in back:
            self._draw_pedestal(p, item)
        if center:
            self._draw_hub(p, center, cx, cy)
        for item in front:
            self._draw_pedestal(p, item)
        if self.arrangement["hidden"]:
            p.setPen(QColor("#9fb4c8"))
            p.drawText(QRectF(0, self.height() - 26, self.width() - 12, 20), Qt.AlignRight | Qt.AlignVCenter,
                       f"+ altri {self.arrangement['hidden']} dispositivi non mostrati")

    def _draw_backdrop(self, p):
        """Deep blue floor with a soft light in the middle (the window behind is almost black)."""
        cx, cy = self._center()
        wash = QRadialGradient(QPointF(cx, cy), min(self.width() * 0.6, self.height() * 0.95))
        wash.setColorAt(0, QColor(38, 78, 140, 120))
        wash.setColorAt(0.6, QColor(18, 36, 72, 70))
        wash.setColorAt(1, QColor(10, 18, 40, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(wash))
        p.drawRect(self.rect())

    def _draw_link(self, p, item, cx, cy):
        online = bool(item["device"].get("online"))
        a = QPointF(cx, cy)
        s = item.get("scale", 1.0)
        b = QPointF(item["x"], item["y"] + 22 * s)
        color = QColor("#ff5d6c") if item["flagged"] else QColor("#e8f1ff")
        color.setAlpha(150 if online else 50)
        p.setPen(QPen(color, 1.2, Qt.SolidLine if online else Qt.DotLine))
        p.drawLine(a, b)
        if online:  # a small pulse travelling from the router to the device
            t = (self.phase / (2 * math.pi) + (zlib.crc32(item["device"]["mac"].encode()) % 100) / 100) % 1
            p.setPen(Qt.NoPen)
            pulse = QColor("#7fd8ff")
            pulse.setAlpha(230)
            p.setBrush(pulse)
            p.drawEllipse(QPointF(a.x() + (b.x() - a.x()) * t, a.y() + (b.y() - a.y()) * t), 2.4, 2.4)

    def _draw_hub(self, p, item, cx, cy):
        """The router: a blue shield above a ring of light, like in the reference."""
        selected = item["device"]["mac"] == self.selected_mac
        for k, (rad, color, width) in enumerate(((78, QColor(232, 241, 255, 200), 2.0),
                                                 (62, QColor(86, 214, 255, 220), 2.0),
                                                 (46, QColor(255, 93, 108, 200), 2.0))):
            p.setPen(QPen(color, width))
            p.setBrush(QColor(8, 16, 36, 150) if k == 2 else Qt.NoBrush)
            p.drawEllipse(QPointF(cx, cy), rad, rad * TILT)
        grow = (self.phase / (2 * math.pi)) % 1
        wave = QColor(86, 214, 255, int(120 * (1 - grow)))
        p.setPen(QPen(wave, 1.5))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(cx, cy), 78 + grow * 40, (78 + grow * 40) * TILT)
        top = QPointF(item["x"], item["y"] + 4 * math.sin(self.phase))
        glow = QRadialGradient(top, 80)
        glow.setColorAt(0, QColor(70, 160, 255, 120))
        glow.setColorAt(1, QColor(70, 160, 255, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(glow))
        p.drawEllipse(top, 80, 80)
        shield = QPainterPath()
        shield.moveTo(top.x(), top.y() - 46)
        shield.cubicTo(top.x() + 14, top.y() - 38, top.x() + 30, top.y() - 36, top.x() + 40, top.y() - 38)
        shield.cubicTo(top.x() + 42, top.y() + 10, top.x() + 24, top.y() + 36, top.x(), top.y() + 50)
        shield.cubicTo(top.x() - 24, top.y() + 36, top.x() - 42, top.y() + 10, top.x() - 40, top.y() - 38)
        shield.cubicTo(top.x() - 30, top.y() - 36, top.x() - 14, top.y() - 38, top.x(), top.y() - 46)
        fill = QLinearGradient(top.x() - 40, top.y() - 46, top.x() + 40, top.y() + 50)
        fill.setColorAt(0, QColor("#7cc4ff"))
        fill.setColorAt(1, QColor("#1f5fd0"))
        p.setPen(QPen(QColor("#ffffff") if selected else QColor("#bfe0ff"), 2.4 if selected else 1.4))
        p.setBrush(QBrush(fill))
        p.drawPath(shield)
        p.save()
        p.translate(top.x(), top.y() - 2)
        draw_icon(p, "Router", 26)
        p.restore()
        font = QFont("Segoe UI", 10, QFont.DemiBold)
        p.setFont(font)
        p.setPen(QColor("#eef5ff"))
        p.drawText(QRectF(cx - 90, cy + 34, 180, 20), Qt.AlignHCenter | Qt.AlignTop,
                   network_map.display_name(item["device"]))

    def _draw_pedestal(self, p, item):
        device = item["device"]
        s = item["scale"]
        kind = network_map.effective_kind(device)
        base = color_for(kind)
        online = bool(device.get("online"))
        selected = device["mac"] == self.selected_mac
        hovered = device["mac"] == self.hover_mac
        alert = item["flagged"]
        rx = PEDESTAL * s
        ry = rx * 0.44
        thick = 15 * s
        cx, top_y = item["x"], item["y"] + 22 * s       # middle of the pedestal's top face
        p.save()
        p.setOpacity((1.0 if online else 0.45) * (0.72 + 0.28 * (item["depth"] + 1) / 2))
        # dark foot, slightly wider than the disc (a second step, as in the reference)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(6, 12, 26, 230))
        p.drawEllipse(QPointF(cx, top_y + thick + 5 * s), rx * 1.12, ry * 1.12)
        p.drawRect(QRectF(cx - rx * 1.12, top_y + 2 * s, rx * 2.24, thick + 3 * s))
        p.setBrush(QColor(14, 24, 46))
        p.drawEllipse(QPointF(cx, top_y + thick + 5 * s), rx * 1.12, ry * 1.12)
        # light side wall and top face
        side = QLinearGradient(cx - rx, 0, cx + rx, 0)
        side.setColorAt(0, QColor(120, 132, 150))
        side.setColorAt(0.5, QColor(196, 206, 220))
        side.setColorAt(1, QColor(96, 108, 128))
        if alert:
            side.setColorAt(0, QColor(150, 40, 52))
            side.setColorAt(0.5, QColor(226, 82, 92))
            side.setColorAt(1, QColor(120, 30, 42))
        p.setBrush(QBrush(side))
        p.drawEllipse(QPointF(cx, top_y + thick * 0.6), rx, ry)
        p.drawRect(QRectF(cx - rx, top_y, rx * 2, thick * 0.6))
        top = QRadialGradient(QPointF(cx - rx * 0.3, top_y - ry * 0.4), rx * 1.3)
        if alert:
            top.setColorAt(0, QColor("#ff8f98"))
            top.setColorAt(1, QColor("#d2404f"))
        else:
            top.setColorAt(0, QColor("#eef2f8"))
            top.setColorAt(1, QColor("#aab5c6"))
        rim = QColor("#ffffff") if selected else (base.lighter(140) if hovered else QColor(255, 255, 255, 90))
        p.setPen(QPen(rim, 2.2 if selected else 1.0))
        p.setBrush(QBrush(top))
        p.drawEllipse(QPointF(cx, top_y), rx, ry)
        # glow under the icon
        bob = 3 * s * math.sin(self.phase + (zlib.crc32(device["mac"].encode()) % 10))
        icon_y = item["y"] - 4 * s + bob
        light = QRadialGradient(QPointF(cx, top_y), rx)
        light.setColorAt(0, QColor(base.red(), base.green(), base.blue(), 110))
        light.setColorAt(1, QColor(base.red(), base.green(), base.blue(), 0))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(light))
        p.drawEllipse(QPointF(cx, top_y), rx, ry)
        # the icon floats above, in the colour of its kind
        icon_color = QColor("#ff5d6c") if alert else base
        p.save()
        p.translate(cx, icon_y)
        draw_icon(p, kind, 20 * s, icon_color)
        p.restore()
        if alert:
            p.setPen(QPen(QColor("#ff5d6c"), 1.6))
            p.setBrush(Qt.NoBrush)
            for k in (1, 2):
                p.drawArc(QRectF(cx + 10 * s - k * 6 * s, icon_y - 34 * s - k * 6 * s, k * 12 * s, k * 12 * s), 40 * 16, 100 * 16)
        font = QFont("Segoe UI", max(6, int(9 * s)), QFont.DemiBold if selected else QFont.Normal)
        p.setFont(font)
        p.setPen(QColor("#eef5ff") if online else QColor("#9fb0c4"))
        name = QFontMetrics(font).elidedText(network_map.display_name(device), Qt.ElideRight, 130)
        p.drawText(QRectF(cx - 68, top_y + thick + ry * 1.2 + 6 * s, 136, 16 * s), Qt.AlignHCenter | Qt.AlignTop, name)
        p.restore()
