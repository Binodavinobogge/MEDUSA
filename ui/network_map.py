"""Network map: the router on a glowing base, the devices as glass cards around it.

It is a drawing made with QPainter, not a real 3D scene: the cards stand on a tilted ring
that turns slowly. Cards in front are big and full width, cards at the sides are narrow and
sheared (as if curved around the router), cards behind are smaller and fainter.
Drag with the mouse (or use the arrow keys) to turn it.
"""
import math
import zlib

from PySide6.QtCore import Qt, QPointF, QRectF, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPen, QRadialGradient, QTransform
from PySide6.QtWidgets import QToolTip, QWidget

from core import network_map

TILT = 0.46          # 1 = seen from above, 0 = edge-on
LIFT = 22            # how far nodes float above their shadow on the plane, in pixels
CARD_W, CARD_H = 132.0, 52.0   # a device card, in pixels, before perspective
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
        return max(40.0, min(w / 2 - CARD_W * 0.6, (h / 2 - 70 - LIFT) / TILT))

    def _center(self):
        return self.width() / 2, self.height() / 2 + 26

    def placed(self):
        """Every drawable thing with its screen position, farthest first.

        Devices are glass cards standing on a ring and facing the router: the cards
        at the sides are seen edge-on (narrow and sheared), the ones in front are full width.
        """
        cx, cy = self._center()
        rx = self._scale()
        count = len(self.arrangement["nodes"])
        shrink = 1.0 if count <= 16 else max(0.62, 1 - (count - 16) / 90)
        items = []
        router = self.arrangement["router"]
        if router:
            items.append({"device": router, "x": cx, "y": cy - 34, "depth": 0.0, "w": 74.0, "h": 74.0,
                          "sx": 1.0, "shear": 0.0, "flagged": False, "router": True})
        for node in self.arrangement["nodes"]:
            x, y, depth = network_map.project(node["angle"], node["radius"], self.yaw, TILT)
            facing = abs(math.sin(node["angle"] + self.yaw))       # 1 in front/behind, 0 at the sides
            scale = shrink * (1 + 0.22 * depth)
            items.append({"device": node["device"], "x": cx + x * rx, "y": cy + y * rx - LIFT, "depth": depth,
                          "w": CARD_W * scale, "h": CARD_H * scale, "sx": 0.42 + 0.58 * facing,
                          "shear": -0.22 * math.cos(node["angle"] + self.yaw) * (1 - facing * 0.4),
                          "flagged": node["flagged"], "router": False})
        items.sort(key=lambda i: i["depth"])
        return items

    @staticmethod
    def card_transform(item) -> QTransform:
        t = QTransform()
        t.translate(item["x"], item["y"])
        t.shear(0, item["shear"])
        t.scale(item["sx"], 1.0)
        return t

    def device_at(self, pos):
        """The device whose card is under ``pos`` (the nearest one wins), or None."""
        for item in reversed(self.placed()):
            local, ok = self.card_transform(item).inverted()
            if not ok:
                continue
            point = local.map(pos)
            if abs(point.x()) <= item["w"] / 2 and abs(point.y()) <= item["h"] / 2:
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
        cx, cy = self._center()
        rx = self._scale()
        self._draw_plane(p, cx, cy, rx)
        center = next((i for i in items if i["router"]), None)
        back = [i for i in items if i["depth"] < 0 and not i["router"]]
        front = [i for i in items if i["depth"] >= 0 and not i["router"]]
        for item in back:
            self._draw_card(p, item, center)
        if center:
            self._draw_pedestal(p, center, cx, cy)
        for item in front:
            self._draw_card(p, item, center)
        if self.arrangement["hidden"]:
            p.setPen(QColor("#b5cac5"))
            p.drawText(QRectF(0, self.height() - 26, self.width() - 12, 20), Qt.AlignRight | Qt.AlignVCenter,
                       f"+ altri {self.arrangement['hidden']} dispositivi non mostrati")

    def _draw_plane(self, p, cx, cy, rx):
        radii = sorted({round(n["radius"], 3) for n in self.arrangement["nodes"]}) or [0.7]
        for radius in radii:
            p.setPen(QPen(QColor(101, 231, 197, 70), 1.4))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QPointF(cx, cy), radius * rx, radius * rx * TILT)
        glow = QRadialGradient(QPointF(cx, cy), max(radii) * rx)
        glow.setColorAt(0, QColor(60, 140, 255, 55))
        glow.setColorAt(1, QColor(60, 140, 255, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(glow))
        p.drawEllipse(QPointF(cx, cy), max(radii) * rx, max(radii) * rx * TILT)

    def _draw_pedestal(self, p, item, cx, cy):
        """The router floats above a round glowing base, like a hologram."""
        base = color_for("Router")
        for k, (w, h, alpha) in enumerate(((120, 120 * TILT, 255), (96, 96 * TILT, 255), (74, 74 * TILT, 255))):
            p.setPen(QPen(QColor(base.red(), base.green(), base.blue(), 70 + 60 * k), 1.2))
            p.setBrush(QColor(14 + 6 * k, 22 + 6 * k, 34 + 8 * k, alpha))
            p.drawEllipse(QPointF(cx, cy + 10 - k * 5), w / 2, h / 2)
        for k in range(2):  # light rings rising from the base
            grow = (self.phase / (2 * math.pi) + k / 2) % 1
            ring = QColor(base)
            ring.setAlpha(int(150 * (1 - grow)))
            p.setPen(QPen(ring, 1.6))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QPointF(cx, cy + 2 - grow * 30), 58 + grow * 14, (58 + grow * 14) * TILT)
        beam = QLinearGradient(0, cy - 70, 0, cy + 4)
        beam.setColorAt(0, QColor(base.red(), base.green(), base.blue(), 0))
        beam.setColorAt(1, QColor(base.red(), base.green(), base.blue(), 90))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(beam))
        p.drawPolygon([QPointF(cx - 22, cy - 70), QPointF(cx + 22, cy - 70), QPointF(cx + 52, cy), QPointF(cx - 52, cy)])
        selected = item["device"]["mac"] == self.selected_mac
        top = QPointF(item["x"], item["y"] - 4 + 3 * math.sin(self.phase))
        halo = QRadialGradient(top, 64)
        halo.setColorAt(0, QColor(base.red(), base.green(), base.blue(), 140))
        halo.setColorAt(1, QColor(base.red(), base.green(), base.blue(), 0))
        p.setBrush(QBrush(halo))
        p.drawEllipse(top, 64, 64)
        body = QRadialGradient(QPointF(top.x() - 10, top.y() - 14), 52)
        body.setColorAt(0, base.lighter(135))
        body.setColorAt(1, base.darker(200))
        p.setPen(QPen(QColor("#ffffff") if selected else base.lighter(130), 2.4 if selected else 1.6))
        p.setBrush(QBrush(body))
        p.drawEllipse(top, 30, 30)
        p.save()
        p.translate(top)
        draw_icon(p, "Router", 30)
        p.restore()
        font = QFont("Segoe UI", 10, QFont.DemiBold)
        p.setFont(font)
        p.setPen(QColor("#f0f6f4"))
        p.drawText(QRectF(item["x"] - 80, cy + 26, 160, 20), Qt.AlignHCenter | Qt.AlignTop,
                   network_map.display_name(item["device"]))

    def _draw_card(self, p, item, center):
        device, w, h = item["device"], item["w"], item["h"]
        kind = network_map.effective_kind(device)
        base = color_for(kind)
        online = bool(device.get("online"))
        selected = device["mac"] == self.selected_mac
        hovered = device["mac"] == self.hover_mac
        depth_fade = 0.72 + 0.28 * (item["depth"] + 1) / 2
        p.save()
        p.setOpacity((1.0 if online else 0.45) * depth_fade)
        cx, cy = self._center()
        # link from the base of the router to the foot of the card, with a travelling pulse
        if center:
            a = QPointF(cx, cy)
            b = QPointF(item["x"], item["y"] + h / 2 + LIFT * 0.6)
            line = QColor("#ffb020") if item["flagged"] else base
            line.setAlpha(90 if online else 30)
            p.setPen(QPen(line, 1.1, Qt.SolidLine if online else Qt.DotLine))
            p.drawLine(a, b)
            if online:
                t = (self.phase / (2 * math.pi) + (zlib.crc32(device["mac"].encode()) % 100) / 100) % 1
                p.setPen(Qt.NoPen)
                pulse = QColor(line)
                pulse.setAlpha(230)
                p.setBrush(pulse)
                p.drawEllipse(QPointF(a.x() + (b.x() - a.x()) * t, a.y() + (b.y() - a.y()) * t), 2.2, 2.2)
        # glowing foot on the plane
        p.setPen(Qt.NoPen)
        foot = QRadialGradient(QPointF(item["x"], item["y"] + h / 2 + LIFT * 0.6), w * 0.36 * item["sx"])
        foot.setColorAt(0, QColor(base.red(), base.green(), base.blue(), 90))
        foot.setColorAt(1, QColor(base.red(), base.green(), base.blue(), 0))
        p.setBrush(QBrush(foot))
        p.drawEllipse(QPointF(item["x"], item["y"] + h / 2 + LIFT * 0.6), w * 0.36 * item["sx"], w * 0.36 * item["sx"] * TILT)
        p.setTransform(self.card_transform(item), True)
        rect = QRectF(-w / 2, -h / 2, w, h)
        glass = QLinearGradient(rect.topLeft(), rect.bottomRight())
        glass.setColorAt(0, QColor(190, 225, 255, 70 if (selected or hovered) else 46))
        glass.setColorAt(1, QColor(80, 130, 200, 26))
        p.setPen(QPen(QColor("#ffffff") if selected else QColor(base.red(), base.green(), base.blue(), 190 if hovered else 130),
                      2.0 if selected else 1.2))
        p.setBrush(QBrush(glass))
        p.drawRoundedRect(rect, 9 * w / CARD_W, 9 * w / CARD_W)
        u = h / CARD_H
        icon_r = 15 * u
        icon_center = QPointF(rect.left() + 10 * u + icon_r, 0)
        orb = QRadialGradient(QPointF(icon_center.x() - 4 * u, icon_center.y() - 5 * u), icon_r * 1.5)
        orb.setColorAt(0, base.lighter(130))
        orb.setColorAt(1, base.darker(200))
        p.setPen(QPen(base.lighter(125), 1.1))
        p.setBrush(QBrush(orb))
        p.drawEllipse(icon_center, icon_r, icon_r)
        p.save()
        p.translate(icon_center)
        draw_icon(p, kind, icon_r)
        p.restore()
        text_left = icon_center.x() + icon_r + 8 * u
        text_w = rect.right() - 8 * u - text_left
        name_font = QFont("Segoe UI", max(6, int(9 * u)), QFont.DemiBold)
        small = QFont("Segoe UI", max(5, int(7.5 * u)))
        p.setFont(name_font)
        p.setPen(QColor("#f0f6f4"))
        p.drawText(QRectF(text_left, -h / 2 + 8 * u, text_w, 16 * u), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetrics(name_font).elidedText(network_map.display_name(device), Qt.ElideRight, int(text_w)))
        p.setFont(small)
        p.setPen(QColor(base.lighter(150)))
        label = kind + (" (stima)" if network_map.is_estimated(device) else "")
        p.drawText(QRectF(text_left, -h / 2 + 24 * u, text_w, 12 * u), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetrics(small).elidedText(label, Qt.ElideRight, int(text_w)))
        p.setPen(QColor(190, 205, 215))
        p.drawText(QRectF(text_left, -h / 2 + 36 * u, text_w, 12 * u), Qt.AlignLeft | Qt.AlignVCenter, device.get("ip") or "")
        dot = QColor("#4ee6a8") if online else QColor("#7d8a96")
        p.setPen(Qt.NoPen)
        p.setBrush(dot)
        p.drawEllipse(QPointF(rect.right() - 9 * u, rect.top() + 9 * u), 3 * u, 3 * u)
        if item["flagged"]:
            badge = QPointF(rect.right() - 2 * u, rect.top() - 2 * u)
            wobble = 1 + 0.12 * math.sin(self.phase * 2)
            p.setPen(QPen(QColor("#2a1d05"), 1))
            p.setBrush(ALERT)
            p.drawEllipse(badge, 8 * u * wobble, 8 * u * wobble)
            p.setPen(QColor("#2a1d05"))
            p.setFont(QFont("Segoe UI", max(6, int(9 * u)), QFont.Bold))
            p.drawText(QRectF(badge.x() - 8 * u, badge.y() - 8 * u, 16 * u, 16 * u), Qt.AlignCenter, "!")
        p.restore()
