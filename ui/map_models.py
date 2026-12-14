"""Small isometric models of everyday devices, drawn with QPainter.

Each model stands on the origin of the painter and is built from shaded boxes
(top, left and right faces), so it reads as a tiny 3D object: a modem with its
antennas, a monitor on a stand, a phone, a TV on two feet, and so on.
``k`` is the size of one model unit in pixels; ``accent`` lights the screen or the LEDs.
"""
import math

from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPen, QRadialGradient, QTransform

COS = math.cos(math.radians(30))
SIN = 0.5

BODY = QColor("#9fb0cc")      # light enclosure, so the accent colour stands out
BODY_DARK = QColor("#2b3752")  # screens and dark parts


def _pt(k, x, y, z):
    """Model coordinates (x to the right-down, y to the left-down, z up) to screen."""
    return QPointF((x - y) * COS * k, (x + y) * SIN * k - z * k)


def _polygon(p, points, fill, edge=None):
    p.setPen(QPen(edge, 0.8) if edge else Qt.NoPen)
    p.setBrush(fill)
    p.drawPolygon(points)


def box(p, k, x, y, z, w, d, h, color: QColor, edge=None):
    """A shaded box with its far-bottom corner at (x, y, z)."""
    x1, y1, z1 = x + w, y + d, z + h
    top = [_pt(k, x, y, z1), _pt(k, x1, y, z1), _pt(k, x1, y1, z1), _pt(k, x, y1, z1)]
    left = [_pt(k, x, y1, z1), _pt(k, x1, y1, z1), _pt(k, x1, y1, z), _pt(k, x, y1, z)]
    right = [_pt(k, x1, y, z1), _pt(k, x1, y1, z1), _pt(k, x1, y1, z), _pt(k, x1, y, z)]
    _polygon(p, left, color, edge)
    _polygon(p, right, color.darker(150), edge)
    _polygon(p, top, color.lighter(125), edge)
    return {"x1": x1, "y1": y1, "z1": z1}


def slab(p, k, half, height, color: QColor, edge=None):
    """A square tile centred on the origin, ``2 * half`` wide, standing ``height`` units tall."""
    return box(p, k, -half, -half, 0, 2 * half, 2 * half, height, color, edge)


def face_text(p, k, face, half, height, text, color, size=5.0, align=Qt.AlignLeft):
    """Write ``text`` on the left or right face of a slab made with ``slab``.

    The text is sheared to lie flat on the face, so it reads like lettering on the object.
    ``face`` is "left" or "right"; ``size`` is the text height in model units.
    """
    p.save()
    if face == "left":      # plane y = half; reading direction goes right-down
        origin = _pt(k, -half, half, height)
        transform = (COS, SIN)
    else:                   # plane x = half; reading direction goes right-up
        origin = _pt(k, half, half, height)
        transform = (COS, -SIN)
    p.translate(origin)
    p.setTransform(QTransform(transform[0], transform[1], 0, 1, 0, 0) * p.transform())
    font = QFont("Segoe UI", 8, QFont.DemiBold)
    font.setPixelSize(max(5, int(size * k)))
    p.setFont(font)
    p.setPen(color)
    width = 2 * half * k * 0.92
    p.drawText(QRectF(2 * half * k * 0.04, 0.08 * height * k, width, height * k * 0.84), align | Qt.AlignVCenter,
               p.fontMetrics().elidedText(text, Qt.ElideRight, int(width)))
    p.restore()


def screen(p, k, x0, x1, y, z0, z1, accent: QColor, glow=0.0):
    """A lit panel on the left-facing side (the plane ``y``), from x0..x1 and z0..z1."""
    pts = [_pt(k, x0, y, z1), _pt(k, x1, y, z1), _pt(k, x1, y, z0), _pt(k, x0, y, z0)]
    gradient = QLinearGradient(pts[0], pts[2])
    gradient.setColorAt(0, accent.lighter(135))
    gradient.setColorAt(1, accent.darker(210))
    _polygon(p, pts, QBrush(gradient))
    if glow:
        sheen = QColor(255, 255, 255, int(70 * glow))
        _polygon(p, [pts[0], pts[1], QPointF((pts[1].x() + pts[2].x()) / 2, (pts[1].y() + pts[2].y()) / 2),
                     QPointF((pts[0].x() + pts[3].x()) / 2, (pts[0].y() + pts[3].y()) / 2)], sheen)


def _led(p, k, x, y, z, color):
    c = _pt(k, x, y, z)
    p.setPen(Qt.NoPen)
    halo = QColor(color)
    halo.setAlpha(90)
    p.setBrush(halo)
    p.drawEllipse(c, 0.9 * k, 0.9 * k)
    p.setBrush(color)
    p.drawEllipse(c, 0.45 * k, 0.45 * k)


def modem(p, k, accent, phase=0.0):
    box(p, k, -8, -2, 0, 1.4, 1.4, 14, BODY_DARK.lighter(120))      # back antennas
    box(p, k, 6.5, -2, 0, 1.4, 1.4, 14, BODY_DARK.lighter(120))
    box(p, k, -10, -6, 0, 20, 12, 5, BODY)
    blink = 0.55 + 0.45 * math.sin(phase * 3)
    for i in range(4):
        led = QColor(accent) if i != 2 else QColor("#7dffb2")
        led.setAlphaF(1.0 if i != 3 else blink)
        _led(p, k, -6 + i * 3.2, 6.05, 2.6, led)


def pc(p, k, accent, phase=0.0):
    box(p, k, -6, -4, 0, 12, 9, 1.2, BODY)                                  # foot
    box(p, k, -1.2, -1.2, 1.2, 2.4, 2.4, 5, BODY.darker(115))               # neck
    box(p, k, -12, -1.5, 6, 24, 3, 15, BODY_DARK.lighter(140))              # monitor
    screen(p, k, -11, 11, 1.52, 7.2, 19.8, accent, glow=1.0)
    box(p, k, -8, 3, 0, 16, 5, 0.9, BODY_DARK.lighter(160))                 # keyboard


def phone(p, k, accent, phase=0.0):
    box(p, k, -3.6, -0.8, 0, 7.2, 1.6, 15, BODY_DARK.lighter(150))
    screen(p, k, -3.0, 3.0, 0.81, 1.2, 14.2, accent, glow=1.0)
    _led(p, k, 0, 0.82, 0.55, QColor(255, 255, 255, 200))


def tablet(p, k, accent, phase=0.0):
    box(p, k, -8, -0.8, 0, 16, 1.6, 12, BODY_DARK.lighter(150))
    screen(p, k, -7.2, 7.2, 0.81, 0.8, 11.2, accent, glow=1.0)


def tv(p, k, accent, phase=0.0):
    box(p, k, -10, -1, 0, 2.4, 2, 4.2, BODY_DARK.lighter(140))              # feet
    box(p, k, 7.6, -1, 0, 2.4, 2, 4.2, BODY_DARK.lighter(140))
    box(p, k, -15, -1.2, 4, 30, 2.4, 17, BODY_DARK.lighter(130))
    screen(p, k, -14.2, 14.2, 1.21, 4.8, 20.2, accent, glow=1.0)


def printer(p, k, accent, phase=0.0):
    box(p, k, -8, -4, 7.6, 16, 7, 1.0, BODY.lighter(115))                   # paper in
    box(p, k, -10, -6, 0, 20, 12, 8, BODY)
    box(p, k, -7, 4, 0.6, 14, 6, 0.8, QColor("#f4f7fb"))                    # paper out
    screen(p, k, 4.5, 8.5, 6.01, 4.2, 6.4, accent)
    _led(p, k, -7, 6.02, 5.3, QColor("#7dffb2"))


def speaker(p, k, accent, phase=0.0):
    r, h = 6.2, 14
    base = _pt(k, 0, 0, 0)
    top = _pt(k, 0, 0, h)
    side = QLinearGradient(base.x() - r * COS * 2 * k, 0, base.x() + r * COS * 2 * k, 0)
    side.setColorAt(0, BODY.darker(160))
    side.setColorAt(0.45, BODY.lighter(105))
    side.setColorAt(1, BODY.darker(170))
    rx, ry = r * 1.35 * k, r * 0.7 * k
    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(side))
    p.drawEllipse(base, rx, ry)
    p.drawRect(QRectF(base.x() - rx, top.y(), 2 * rx, base.y() - top.y()))
    p.drawEllipse(top, rx, ry)
    p.setBrush(BODY.lighter(125))
    p.drawEllipse(top, rx, ry)
    ring = QColor(accent)
    ring.setAlphaF(0.55 + 0.45 * math.sin(phase * 2))
    p.setPen(QPen(ring, max(1.4, k * 0.5)))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(top, rx * 0.62, ry * 0.62)


def bulb(p, k, accent, phase=0.0):
    box(p, k, -2.6, -2.6, 0, 5.2, 5.2, 5, BODY_DARK.lighter(150))
    center = _pt(k, 0, 0, 10)
    glow = QRadialGradient(center, 11 * k)
    glow.setColorAt(0, QColor(accent.red(), accent.green(), accent.blue(), 130))
    glow.setColorAt(1, QColor(accent.red(), accent.green(), accent.blue(), 0))
    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(glow))
    p.drawEllipse(center, 11 * k, 11 * k)
    sphere = QRadialGradient(QPointF(center.x() - 2 * k, center.y() - 2.5 * k), 7 * k)
    sphere.setColorAt(0, QColor("#ffffff"))
    sphere.setColorAt(0.4, accent.lighter(130))
    sphere.setColorAt(1, accent.darker(170))
    p.setBrush(QBrush(sphere))
    p.drawEllipse(center, 5.6 * k, 5.6 * k)


def unknown(p, k, accent, phase=0.0):
    box(p, k, -6, -6, 0, 12, 12, 12, BODY_DARK.lighter(150))
    p.setPen(accent)
    p.setFont(QFont("Segoe UI", max(6, int(7 * k)), QFont.Bold))
    c = _pt(k, 0, 6, 6)
    p.drawText(QRectF(c.x() - 4 * k, c.y() - 4 * k, 8 * k, 8 * k), Qt.AlignCenter, "?")


MODELS = {
    "Router": modem, "PC": pc, "Telefono": phone, "Tablet": tablet, "TV": tv,
    "Stampante": printer, "Assistente vocale": speaker, "Dispositivo smart": bulb,
    "Sconosciuto": unknown,
}


# Some objects are small next to a TV or a PC; this keeps them readable on the same pedestal.
SIZE = {"Telefono": 1.5, "Tablet": 1.25, "Dispositivo smart": 1.15, "Assistente vocale": 1.1, "Sconosciuto": 1.1}


def draw_model(p: QPainter, kind: str, k: float, accent: QColor, phase: float = 0.0) -> None:
    """Draw the model of ``kind`` standing on the painter's origin; ``k`` pixels per unit."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    MODELS.get(kind, unknown)(p, k * SIZE.get(kind, 1.0), accent, phase)
    p.restore()
