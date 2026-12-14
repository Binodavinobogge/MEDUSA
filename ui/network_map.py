"""Network map: the router on a slab in the middle, the devices on square slabs around it.

It is a drawing made with QPainter, not a real 3D scene: slabs and small models are drawn in
isometric view on a blue floor, joined to the router by circuit-style lines. The ring turns
slowly; nearer slabs are drawn bigger and in front. Drag with the mouse (or use the arrow
keys) to turn it.
"""
import math
import zlib

from PySide6.QtCore import Qt, QPointF, QRectF, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPen, QRadialGradient, QTransform
from PySide6.QtWidgets import QToolTip, QWidget

from core import network_map
from ui import map_models
from ui.map_models import draw_model

TILT = 0.5          # 1 = seen from above, 0 = edge-on
LIFT = 22            # how far nodes float above their shadow on the plane, in pixels
ISO_COS, ISO_SIN = map_models.COS, map_models.SIN
PEDESTAL = 40.0      # half the width of a device's slab, in pixels, before perspective
SPIN = 0.0035        # radians per frame while the map turns by itself
FRAME_MS = 33

KIND_COLORS = {
    "Router": "#5cc8ff", "PC": "#6fb7ff", "Telefono": "#c58bff", "Tablet": "#e08bd9",
    "TV": "#ffb35c", "Stampante": "#9bd36b", "Assistente vocale": "#59d8e6",
    "Dispositivo smart": "#f2d95c", "Sconosciuto": "#9aa7b4",
}
SHORT_KIND = {"Assistente vocale": "Voce", "Dispositivo smart": "Smart", "Sconosciuto": "?"}
ALERT = QColor("#ffb020")


def color_for(kind: str) -> QColor:
    return QColor(KIND_COLORS.get(kind, KIND_COLORS["Sconosciuto"]))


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

        Each device stands on a square slab on the ring; ``x, y`` is the middle of the
        slab and its model, which is also the area that reacts to the mouse.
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
            items.append({"device": node["device"], "x": cx + x * rx, "y": cy + y * rx - 13 * scale, "depth": depth,
                          "w": PEDESTAL * 2 * scale, "h": 76 * scale, "sx": 1.0, "shear": 0.0,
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
        self._draw_ring(p, cx, cy)
        if center:
            for index, item in enumerate(nodes):
                self._draw_trace(p, item, cx, cy, index)
        back = [i for i in nodes if i["depth"] < 0]
        front = [i for i in nodes if i["depth"] >= 0]
        for item in back:
            self._draw_slab(p, item)
        if center:
            self._draw_hub(p, center, cx, cy)
        for item in front:
            self._draw_slab(p, item)
        if self.arrangement["hidden"]:
            p.setPen(QColor("#9fb4c8"))
            p.drawText(QRectF(0, self.height() - 26, self.width() - 12, 20), Qt.AlignRight | Qt.AlignVCenter,
                       f"+ altri {self.arrangement['hidden']} dispositivi non mostrati")

    def _draw_backdrop(self, p):
        """A flat dark-blue floor with a soft light in the middle."""
        cx, cy = self._center()
        wash = QRadialGradient(QPointF(cx, cy), min(self.width() * 0.6, self.height() * 0.95))
        wash.setColorAt(0, QColor(30, 64, 120, 90))
        wash.setColorAt(1, QColor(10, 18, 40, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(wash))
        p.drawRect(self.rect())

    def _draw_ring(self, p, cx, cy):
        """The blue ellipse that holds everything, like a floor plan seen from an angle."""
        radius = max((n["radius"] for n in self.arrangement["nodes"]), default=0.7)
        rx = (radius + 0.16) * self._scale()
        p.setPen(QPen(QColor(47, 180, 240, 220), 2.0))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(cx, cy), rx, rx * TILT)

    def _draw_trace(self, p, item, cx, cy, index):
        """A circuit-board line from the router to the device, turning along the floor's axes."""
        online = bool(item["device"].get("online"))
        s = item["scale"]
        a = QPointF(cx, cy)
        b = QPointF(item["x"], item["y"] + 13 * s)
        dx, dy = b.x() - a.x(), b.y() - a.y()
        along_x = (dx / ISO_COS + dy / ISO_SIN) / 2          # distance along the floor's first axis
        along_y = (dy / ISO_SIN - dx / ISO_COS) / 2          # then along the second
        ex, ey = QPointF(ISO_COS, ISO_SIN), QPointF(-ISO_COS, ISO_SIN)
        if index % 2:
            corner = QPointF(a.x() + along_y * ey.x(), a.y() + along_y * ey.y())
        else:
            corner = QPointF(a.x() + along_x * ex.x(), a.y() + along_x * ex.y())
        color = QColor("#ff5d6c") if item["flagged"] else QColor(47, 180, 240)
        color.setAlpha(230 if online else 70)
        p.setPen(QPen(color, 1.6, Qt.SolidLine if online else Qt.DotLine))
        p.setBrush(Qt.NoBrush)
        p.drawPolyline([a, corner, b])
        if online:  # a small light travelling along the line
            first = math.hypot(corner.x() - a.x(), corner.y() - a.y())
            second = math.hypot(b.x() - corner.x(), b.y() - corner.y())
            t = ((self.phase / (2 * math.pi) + (zlib.crc32(item["device"]["mac"].encode()) % 100) / 100) % 1) * (first + second)
            if t <= first and first:
                q = QPointF(a.x() + (corner.x() - a.x()) * t / first, a.y() + (corner.y() - a.y()) * t / first)
            else:
                u = (t - first) / second if second else 0
                q = QPointF(corner.x() + (b.x() - corner.x()) * u, corner.y() + (b.y() - corner.y()) * u)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#d8f3ff"))
            p.drawEllipse(q, 2.6, 2.6)

    def _draw_hub(self, p, item, cx, cy):
        """The router: its modem on a larger blue slab in the middle of the ring."""
        selected = item["device"]["mac"] == self.selected_mac
        k, half, height = 2.0, 17, 9
        p.save()
        p.translate(cx, cy)
        self._floor_marker(p, k, half + 4, selected)
        map_models.slab(p, k, half, height, QColor("#4f86d6"))
        map_models.face_text(p, k, "left", half, height, "Router", QColor("#06182e"), 5.6)
        map_models.face_text(p, k, "right", half, height, item["device"].get("ip") or "", QColor("#06182e"), 5.6)
        p.translate(0, -height * k)
        draw_model(p, "Router", k * 1.0, color_for("Router"), self.phase)
        p.restore()
        font = QFont("Segoe UI", 10, QFont.DemiBold)
        p.setFont(font)
        p.setPen(QColor("#eef5ff"))
        p.drawText(QRectF(cx - 90, cy + (half + 4) * k * ISO_SIN * 2 + 8, 180, 20), Qt.AlignHCenter | Qt.AlignTop,
                   network_map.display_name(item["device"]))

    @staticmethod
    def _floor_marker(p, k, half, selected, color=None):
        """The white outline on the floor around a slab."""
        points = [map_models._pt(k, -half, -half, 0), map_models._pt(k, half, -half, 0),
                  map_models._pt(k, half, half, 0), map_models._pt(k, -half, half, 0)]
        p.setPen(QPen(QColor("#ffffff") if selected else (color or QColor(255, 255, 255, 190)), 2.6 if selected else 1.5))
        p.setBrush(Qt.NoBrush)
        p.drawPolygon(points)

    def _draw_slab(self, p, item):
        device = item["device"]
        s = item["scale"]
        kind = network_map.effective_kind(device)
        accent = color_for(kind)
        online = bool(device.get("online"))
        selected = device["mac"] == self.selected_mac
        hovered = device["mac"] == self.hover_mac
        alert = item["flagged"]
        k, half, height = 1.5 * s, 15, 9
        if alert:
            tile = QColor("#e0505f")
        elif online:
            tile = QColor("#5fd3a4")
        else:
            tile = QColor("#7b8798")
        ground = QPointF(item["x"], item["y"] + 13 * s)
        p.save()
        p.setOpacity((1.0 if online else 0.55) * (0.78 + 0.22 * (item["depth"] + 1) / 2))
        p.translate(ground)
        self._floor_marker(p, k, half + 4, selected or hovered, QColor(255, 255, 255, 190))
        map_models.slab(p, k, half, height, tile.lighter(112) if hovered else tile)
        dark = QColor("#06182e")
        map_models.face_text(p, k, "left", half, height, SHORT_KIND.get(kind, kind), dark, 5.4)
        map_models.face_text(p, k, "right", half, height, "." + (device.get("ip") or "").rsplit(".", 1)[-1], dark, 5.4)
        p.translate(0, -height * k)
        draw_model(p, kind, k * 0.95, QColor("#ff8b95") if alert else accent, self.phase)
        p.restore()
        if alert:
            badge = QPointF(ground.x() + half * ISO_COS * k * 1.4, ground.y() - 40 * s)
            p.setPen(QPen(QColor("#3a0710"), 1))
            p.setBrush(QColor("#ff5d6c"))
            p.drawEllipse(badge, 8 * s, 8 * s)
            p.setPen(QColor("#ffffff"))
            p.setFont(QFont("Segoe UI", max(6, int(9 * s)), QFont.Bold))
            p.drawText(QRectF(badge.x() - 8 * s, badge.y() - 8 * s, 16 * s, 16 * s), Qt.AlignCenter, "!")
        font = QFont("Segoe UI", max(6, int(9 * s)), QFont.DemiBold if selected else QFont.Normal)
        p.setFont(font)
        p.setPen(QColor("#eef5ff") if online else QColor("#9fb0c4"))
        p.drawText(QRectF(ground.x() - 70, ground.y() + (half + 4) * k * ISO_SIN * 2 + 3 * s, 140, 16 * s),
                   Qt.AlignHCenter | Qt.AlignTop,
                   QFontMetrics(font).elidedText(network_map.display_name(device), Qt.ElideRight, 136))
