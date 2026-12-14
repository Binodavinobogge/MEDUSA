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

TILT = 0.55          # 1 = seen from above, 0 = edge-on
LIFT = 22            # how far nodes float above their shadow on the plane, in pixels
ISO_COS, ISO_SIN = map_models.COS, map_models.SIN
PEDESTAL = 62.0      # half the width of a device's slab, in pixels, before perspective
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
        self.setMinimumHeight(520)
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
            self.arrangement["info"] = network_map.summarize(data["devices"], data["flagged"])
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
    def _scales(self):
        """Horizontal and vertical reach of the ring, each from the room it has (the map is wider than tall)."""
        w, h = self.width(), self.height()
        unit = self._unit()
        return (max(40.0, w / 2 - PEDESTAL * unit * 1.2), max(40.0, (h / 2 - 84 * unit) / TILT))

    def _unit(self):
        """Slabs shrink on a small map and grow on a big one."""
        return max(0.5, min(1.3, self.width() / 900, self.height() / 520))

    def _center(self):
        return self.width() / 2, self.height() / 2 + 34

    def placed(self):
        """Every drawable thing with its screen position, farthest first.

        ``x, y`` is the point of the floor under a device's slab; the area that reacts to the
        mouse covers the slab, its model and the name chip under it.
        """
        cx, cy = self._center()
        rx, ry = self._scales()
        count = len(self.arrangement["nodes"])
        shrink = max(0.58, min(1.0, 1.3 - count * 0.045))
        items = []
        router = self.arrangement["router"]
        if router:
            items.append({"device": router, "x": cx, "y": cy, "depth": 0.0, "w": 170.0, "h": 190.0,
                          "sx": 1.0, "shear": 0.0, "flagged": False, "router": True})
        for node in self.arrangement["nodes"]:
            x, y, depth = network_map.project(node["angle"], node["radius"], self.yaw, TILT)
            scale = shrink * self._unit() * (1 + 0.16 * depth)
            items.append({"device": node["device"], "x": cx + x * rx, "y": cy + y * ry, "depth": depth,
                          "w": PEDESTAL * 2 * scale, "h": 142 * scale, "sx": 1.0, "shear": 0.0,
                          "scale": scale, "flagged": node["flagged"], "router": False})
        items.sort(key=lambda i: i["depth"])
        return items

    @staticmethod
    def card_transform(item) -> QTransform:
        t = QTransform()
        t.translate(item["x"], item["y"])
        return t

    def device_at(self, pos):
        """The device whose slab, model or name chip is under ``pos`` (nearest wins), or None."""
        for item in reversed(self.placed()):
            top = 70 if not item["router"] else 100
            bottom = 72 if not item["router"] else 90
            scale = item.get("scale", 1.0)
            if (abs(pos.x() - item["x"]) <= item["w"] / 2
                    and -top * scale <= pos.y() - item["y"] <= bottom * scale):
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
        self._draw_header(p)
        items = self.placed()
        if not items:
            p.setPen(QColor("#9fb4c8"))
            p.drawText(self.rect().adjusted(24, 0, -24, 0), Qt.AlignCenter | Qt.TextWordWrap, self.message)
            return
        cx, cy = self._center()
        center = next((i for i in items if i["router"]), None)
        nodes = [i for i in items if not i["router"]]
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
        """A dark floor with a faint isometric grid and a soft light in the middle."""
        cx, cy = self._center()
        wash = QRadialGradient(QPointF(cx, cy), min(self.width() * 0.6, self.height() * 0.95))
        wash.setColorAt(0, QColor(30, 64, 120, 90))
        wash.setColorAt(1, QColor(10, 18, 40, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(wash))
        p.drawRect(self.rect())
        p.setPen(QPen(QColor(70, 160, 200, 26), 1))
        step, reach = 64.0, max(self.width(), self.height()) * 1.2
        ex = QPointF(ISO_COS, ISO_SIN)
        ey = QPointF(-ISO_COS, ISO_SIN)
        for i in range(-30, 31):
            for along, across in ((ex, ey), (ey, ex)):
                start = QPointF(cx + across.x() * step * i, cy + across.y() * step * i)
                p.drawLine(QPointF(start.x() - along.x() * reach, start.y() - along.y() * reach),
                           QPointF(start.x() + along.x() * reach, start.y() + along.y() * reach))

    def _draw_header(self, p):
        """The title in the corner: which network this is and how many devices it has."""
        info = self.arrangement.get("info") or {}
        title = QFont("Segoe UI", 15, QFont.Bold)
        p.setFont(title)
        p.setPen(QColor("#f2f7ff"))
        p.drawText(QRectF(20, 12, self.width() - 40, 26), Qt.AlignLeft | Qt.AlignVCenter, "La tua rete")
        p.setFont(QFont("Segoe UI", 10))
        p.setPen(QColor("#9fb4c8"))
        parts = []
        if info.get("router_ip"):
            parts.append(f"Router {info['router_ip']}")
        if info.get("subnet"):
            parts.append(f"rete {info['subnet']}")
        parts.append(f"{info.get('total', 0)} dispositivi")
        parts.append(f"{info.get('online', 0)} in linea")
        if info.get("flagged"):
            parts.append(f"{info['flagged']} da controllare")
        p.drawText(QRectF(20, 38, self.width() - 40, 20), Qt.AlignLeft | Qt.AlignVCenter, "  ·  ".join(parts))

    def _draw_trace(self, p, item, cx, cy, index):
        """A circuit-board line from the router to the device, turning along the floor's axes."""
        online = bool(item["device"].get("online"))
        a = QPointF(cx, cy)
        b = QPointF(item["x"], item["y"])
        dx, dy = b.x() - a.x(), b.y() - a.y()
        along_x = (dx / ISO_COS + dy / ISO_SIN) / 2          # distance along the floor's first axis
        along_y = (dy / ISO_SIN - dx / ISO_COS) / 2          # then along the second
        ex, ey = QPointF(ISO_COS, ISO_SIN), QPointF(-ISO_COS, ISO_SIN)
        if index % 2:
            corner = QPointF(a.x() + along_y * ey.x(), a.y() + along_y * ey.y())
        else:
            corner = QPointF(a.x() + along_x * ex.x(), a.y() + along_x * ex.y())
        color = QColor("#ff7a86") if item["flagged"] else QColor("#9be564")
        color.setAlpha(210 if online else 60)
        p.setPen(QPen(color, 1.8, Qt.SolidLine if online else Qt.DotLine))
        p.setBrush(Qt.NoBrush)
        p.drawPolyline([a, corner, b])
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        p.drawEllipse(b, 3.6, 3.6)
        if online:  # a small light travelling along the line
            first = math.hypot(corner.x() - a.x(), corner.y() - a.y())
            second = math.hypot(b.x() - corner.x(), b.y() - corner.y())
            t = ((self.phase / (2 * math.pi) + (zlib.crc32(item["device"]["mac"].encode()) % 100) / 100) % 1) * (first + second)
            if t <= first and first:
                q = QPointF(a.x() + (corner.x() - a.x()) * t / first, a.y() + (corner.y() - a.y()) * t / first)
            else:
                u = (t - first) / second if second else 0
                q = QPointF(corner.x() + (b.x() - corner.x()) * u, corner.y() + (b.y() - corner.y()) * u)
            p.setBrush(QColor("#f1ffd8"))
            p.drawEllipse(q, 2.8, 2.8)

    @staticmethod
    def _edge(p, k, half, height, color, width=2.6):
        """The bright line along the two front edges of a slab's top face."""
        pts = [map_models._pt(k, half, -half, height), map_models._pt(k, half, half, height),
               map_models._pt(k, -half, half, height)]
        p.setPen(QPen(color, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawPolyline(pts)

    def _chip(self, p, x, y, width, height, name, value, accent, value_color, selected=False, online=True):
        """A small dark label: the name on the left, a value on the right."""
        rect = QRectF(x - width / 2, y, width, height)
        p.setPen(QPen(QColor("#ffffff") if selected else accent, 1.6 if selected else 1.0))
        p.setBrush(QColor(8, 20, 44, 225))
        p.drawRoundedRect(rect, height * 0.3, height * 0.3)
        name_font = QFont("Segoe UI", 8, QFont.DemiBold)
        name_font.setPixelSize(max(8, int(height * 0.44)))
        value_font = QFont("Consolas", 8, QFont.Bold)
        value_font.setPixelSize(max(8, int(height * 0.44)))
        p.setFont(value_font)
        value_w = p.fontMetrics().horizontalAdvance(value) + 6
        p.setPen(value_color)
        p.drawText(QRectF(rect.right() - value_w - height * 0.25, rect.top(), value_w, height), Qt.AlignRight | Qt.AlignVCenter, value)
        p.setFont(name_font)
        p.setPen(QColor("#f2f7ff") if online else QColor("#9fb0c4"))
        room = int(rect.width() - value_w - height * 0.75)
        p.drawText(QRectF(rect.left() + height * 0.35, rect.top(), room, height), Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(name, Qt.ElideRight, room))

    def _draw_hub(self, p, item, cx, cy):
        """The router: its modem on a large slab with rings of light, in the middle of the floor."""
        device = item["device"]
        selected = device["mac"] == self.selected_mac
        crowd = max(0.58, min(1.0, 1.3 - len(self.arrangement["nodes"]) * 0.045))
        unit = max(0.6, self._unit()) * max(0.75, crowd + 0.3)
        k, half, height = 2.1 * unit, 22, 8
        p.save()
        p.translate(cx, cy)
        map_models.slab(p, k, half, height, QColor("#1f4a94"))
        self._edge(p, k, half, height, QColor("#ffffff") if selected else QColor("#9be564"))
        for radius, alpha in ((19, 190), (13.5, 150), (8, 120)):  # circles drawn on the slab's top
            p.setPen(QPen(QColor(155, 229, 100, alpha), 1.4))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QPointF(0, -height * k), radius * k * 1.2247, radius * k * 0.7071)
        grow = (self.phase / (2 * math.pi)) % 1
        p.setPen(QPen(QColor(155, 229, 100, int(160 * (1 - grow))), 1.4))
        p.drawEllipse(QPointF(0, -height * k), (8 + 12 * grow) * k * 1.2247, (8 + 12 * grow) * k * 0.7071)
        p.translate(0, -height * k)
        draw_model(p, "Router", k * 1.55, color_for("Router"), self.phase)
        p.restore()

    def _draw_slab(self, p, item):
        device = item["device"]
        s = item["scale"]
        kind = network_map.effective_kind(device)
        accent = color_for(kind)
        online = bool(device.get("online"))
        selected = device["mac"] == self.selected_mac
        hovered = device["mac"] == self.hover_mac
        alert = item["flagged"]
        k, half, height = 2.0 * s, 18, 7
        edge = QColor("#ff8a8a") if alert else (QColor("#9be564") if online else QColor("#6b7a90"))
        body = QColor("#1f4a94") if online else QColor("#33455f")
        if alert:
            body = QColor("#5a2a4a")
        ground = QPointF(item["x"], item["y"])
        p.save()
        p.setOpacity((1.0 if online else 0.6) * (0.8 + 0.2 * (item["depth"] + 1) / 2))
        p.translate(ground)
        map_models.slab(p, k, half, height, body.lighter(115) if hovered else body)
        self._edge(p, k, half, height, QColor("#ffffff") if selected else edge)
        p.translate(0, -height * k)
        draw_model(p, kind, k * 0.95, QColor("#ff8b95") if alert else accent, self.phase)
        p.restore()
        ip = device.get("ip") or ""
        value = ("!" if alert else "." + ip.rsplit(".", 1)[-1]) if online else "off"
        self._chip(p, ground.x(), ground.y() + 36 * s + 5 * s, 128 * s, 26 * s,
                   network_map.display_name(device), value,
                   QColor("#ff8a8a") if alert else QColor(255, 255, 255, 60),
                   QColor("#ff8a8a") if alert else (QColor("#9be564") if online else QColor("#8190a6")),
                   selected, online)
