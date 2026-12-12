"""Native canvas for the Cartesian geometrical optics workbench."""
import math
from dataclasses import replace

from PyQt5.QtCore import QPointF, QRectF, QSize, QSizeF, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPen, QPolygonF
from PyQt5.QtWidgets import QWidget

from ..ray_model import GLASS_KINDS, KINDS, SOURCE_KINDS
from ..ray_trace import center, dot, geometry, unit
from .style import ui_font


GROUND = "#0e0d11"
GRID = "#211f27"
AXIS = "#403b48"
INK = "#f3eff7"
RAY = "#ffdf99"
VIOLET = "#c2a4ed"
GLASS = "#b8c6df"


def pen(color, width=1, style=Qt.SolidLine):
    return QPen(QColor(color), width, style, Qt.RoundCap, Qt.RoundJoin)


def distance(p, a, b):
    v = b - a
    fraction = max(0., min(1., dot(p - a, v) / (abs(v) ** 2))) if a != b else 0.
    return abs(p - (a + fraction * v))


def bounded_line(p, q, lo, hi):
    """Liang–Barsky clipping in world coordinates for arrow placement."""
    v = q - p
    t0, t1 = 0., 1.
    for a, b, low, high in ((p.real, v.real, lo.real, hi.real),
                            (p.imag, v.imag, lo.imag, hi.imag)):
        if abs(b) < 1e-12:
            if not low <= a <= high:
                return None
            continue
        t_low, t_high = sorted(((low - a) / b, (high - a) / b))
        t0, t1 = max(t0, t_low), min(t1, t_high)
        if t0 > t1:
            return None
    return p + t0 * v, p + t1 * v


class RayCanvas(QWidget):
    selected = pyqtSignal(object)
    placed = pyqtSignal(str, object)
    moved = pyqtSignal(object)
    edit_started = pyqtSignal()
    edit_finished = pyqtSignal()
    removed = pyqtSignal()
    cancelled = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.scene = self.tracing = None
        self.selection = self.tool = None
        self.origin = 0j
        self.zoom = 1.
        self.drag = self.pan = self.hover = None
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMinimumSize(180, 155)
        self.setAccessibleName("几何光路画布")
        self.setToolTip("左键选择或拖动元件，拖圆柄转动。滚轮缩放，中键或右键平移。")

    def sizeHint(self):
        return QSize(690, 435)

    @property
    def scale(self):
        return min(self.width() / 300, self.height() / 185) * self.zoom

    def pt(self, value):
        delta = (value - self.origin) * self.scale
        return QPointF(self.width() / 2 + delta.real, self.height() / 2 - delta.imag)

    def world(self, point):
        return self.origin + complex(point.x() - self.width() / 2,
                                     self.height() / 2 - point.y()) / self.scale

    def fit(self):
        self.origin, self.zoom = 0j, 1.
        if self.scene and self.scene.elements:
            points = [p for e in self.scene.elements for p in geometry(e)]
            left, right = min(p.real for p in points), max(p.real for p in points)
            low, high = min(p.imag for p in points), max(p.imag for p in points)
            self.origin = complex((left + right) / 2, (low + high) / 2)
            base = self.scale
            self.zoom = min(4., (self.width() - 65) / (max(140, right - left) * base),
                            (self.height() - 62) / (max(90, high - low) * base))
            self.zoom = max(.05, self.zoom)
        self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.update()

    def wheelEvent(self, event):
        before = self.world(event.pos())
        self.zoom = max(.05, min(15., self.zoom * 1.2 ** (event.angleDelta().y() / 120)))
        self.origin += before - self.world(event.pos())
        self.update()
        event.accept()

    def _handle(self, e):
        return center(e) + unit(e.angle) * 28 / self.scale

    def _hit(self, location):
        best, limit = None, 11 / self.scale
        for e in reversed(self.scene.elements):
            v = geometry(e)
            if e.kind in GLASS_KINDS:
                poly = QPolygonF([self.pt(p) for p in v])
                hit = min(distance(location, a, b) for a, b in zip(v, v[1:] + v[:1]))
                if poly.containsPoint(self.pt(location), Qt.OddEvenFill):
                    hit = min(hit, 8 / self.scale)
            elif len(v) == 1:
                hit = abs(location - v[0])
            else:
                hit = distance(location, *v)
            if hit < limit:
                best, limit = e, hit
        return best

    def mousePressEvent(self, event):
        self.setFocus(Qt.MouseFocusReason)
        pos = self.world(event.pos())
        if event.button() in (Qt.MiddleButton, Qt.RightButton):
            self.pan = (event.pos(), self.origin)
            self.setCursor(Qt.ClosedHandCursor)
            return
        if event.button() != Qt.LeftButton or self.scene is None:
            return
        if self.tool:
            self.placed.emit(self.tool, pos)
            return
        e = self.scene.get(self.selection)
        mode = "rotate" if e and abs(pos - self._handle(e)) * self.scale < 9 else "move"
        if mode == "move":
            e = self._hit(pos)
        self.selected.emit(e.id if e else None)
        if e:
            self.drag = (mode, e, pos)
            self.edit_started.emit()
            self.setCursor(Qt.ClosedHandCursor)

    def _drag_to(self, pos):
        mode, e, start = self.drag
        if mode == "rotate":
            delta = pos - center(e)
            if abs(delta) * self.scale > 3:
                angle = round(math.degrees(math.atan2(delta.imag, delta.real)), 2)
                self.moved.emit(replace(e, angle=angle))
        else:
            delta = pos - start
            x = max(-1000, min(1000, round(e.x + delta.real, 2)))
            y = max(-1000, min(1000, round(e.y + delta.imag, 2)))
            self.moved.emit(replace(e, x=x, y=y))

    def mouseMoveEvent(self, event):
        if self.pan:
            start, origin = self.pan
            delta = event.pos() - start
            self.origin = origin - complex(delta.x(), -delta.y()) / self.scale
            self.update()
            return
        self.hover = self.world(event.pos())
        if self.drag:
            self._drag_to(self.hover)
        elif self.tool:
            self.update()
        elif self.scene:
            self.setCursor(Qt.OpenHandCursor if self._hit(self.hover) else Qt.ArrowCursor)

    def mouseReleaseEvent(self, event):
        if self.drag and event.button() == Qt.LeftButton:
            self._drag_to(self.world(event.pos()))
            self.drag = None
            self.edit_finished.emit()
        self.pan = None
        self.setCursor(Qt.CrossCursor if self.tool else Qt.ArrowCursor)

    def leaveEvent(self, event):
        self.hover = None
        self.update()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            self.removed.emit()
        elif event.key() == Qt.Key_Escape:
            self.cancelled.emit()
        elif event.key() == Qt.Key_Home:
            self.fit()
        else:
            super().keyPressEvent(event)

    def _line(self, painter, a, b):
        painter.drawLine(self.pt(a), self.pt(b))

    def _grid(self, p, lo, hi):
        target = 42 / self.scale
        magnitude = 10 ** math.floor(math.log10(target))
        step = min((1, 2, 5, 10), key=lambda factor: abs(factor * magnitude - target)) * magnitude
        p.setPen(pen(GRID))
        for i in range(math.ceil(lo.real / step), math.floor(hi.real / step) + 1):
            self._line(p, complex(i * step, lo.imag), complex(i * step, hi.imag))
        for i in range(math.ceil(lo.imag / step), math.floor(hi.imag / step) + 1):
            self._line(p, complex(lo.real, i * step), complex(hi.real, i * step))
        p.setPen(pen(AXIS, 1, Qt.DashLine))
        if lo.imag < 0 < hi.imag:
            self._line(p, complex(lo.real, 0), complex(hi.real, 0))
        if lo.real < 0 < hi.real:
            self._line(p, complex(0, lo.imag), complex(0, hi.imag))
        return step

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(GROUND))
        p.setRenderHint(QPainter.Antialiasing)
        lo = self.world(QPointF(0, self.height()))
        hi = self.world(QPointF(self.width(), 0))
        step = self._grid(p, lo, hi)
        if self.scene is None:
            return
        for e in self.scene.elements:
            if e.kind in GLASS_KINDS:
                p.setBrush(QColor(131, 151, 196, 38))
                p.setPen(Qt.NoPen)
                p.drawPolygon(QPolygonF([self.pt(v) for v in geometry(e)]))
        p.setBrush(Qt.NoBrush)
        if self.tracing:
            p.setPen(pen("#9882ae", 1, Qt.DashLine))
            for a, b in self.tracing.extensions:
                clipped = bounded_line(a, b, lo, hi)
                if clipped:
                    self._line(p, *clipped)
            for segment in self.tracing.segments:
                clipped = bounded_line(segment.start, segment.end, lo, hi)
                if not clipped:
                    continue
                a, b = clipped
                d = b - a
                p.setPen(pen(RAY, 1.25))
                self._line(p, a, b)
                if abs(d) * self.scale > 85:
                    tip = a + .54 * d
                    step_d = d / (abs(d) * self.scale)
                    self._line(p, tip, tip - step_d * (5 + 2j))
                    self._line(p, tip, tip - step_d * (5 - 2j))
                if segment.event == "screen":
                    p.setBrush(QColor(RAY))
                    p.drawEllipse(self.pt(segment.end), 2.6, 2.6)
                    p.setBrush(Qt.NoBrush)
        for e in self.scene.elements:
            self._draw_element(p, e)
        if not self.scene.elements and not self.tool:
            p.setPen(pen(INK))
            p.setFont(ui_font(15))
            p.drawText(self.rect(), Qt.AlignCenter, "选择上方的光源或元件，然后点击画布放置")
        if self.hover is not None and self.tool:
            pos = self.pt(self.hover)
            p.setPen(pen(VIOLET, 1, Qt.DashLine))
            p.drawEllipse(pos, 8, 8)
            p.setFont(ui_font(11))
            p.drawText(pos + QPointF(12, -8), KINDS[self.tool])
        self._scale_bar(p, step)
        p.end()

    def _scale_bar(self, p, step):
        length, y = step * self.scale, self.height() - 15
        p.setPen(pen("#a39da9", 1))
        p.drawLine(QPointF(13, y), QPointF(13 + length, y))
        for x in (13, 13 + length):
            p.drawLine(QPointF(x, y - 3), QPointF(x, y + 2))
        p.setFont(ui_font(10))
        p.drawText(QPointF(13, y - 5), f"{step:g} mm")

    def _draw_element(self, p, e):
        c, n, v = center(e), unit(e.angle), geometry(e)
        selected = e.id == self.selection
        color = VIOLET if selected else GLASS if e.kind in GLASS_KINDS | {"lens"} else INK
        p.setPen(pen(color, 2))
        p.setBrush(Qt.NoBrush)
        if e.kind in GLASS_KINDS:
            p.drawPolygon(QPolygonF([self.pt(point) for point in v]))
        elif len(v) == 2:
            self._line(p, *v)
        if e.kind == "lens":
            for sign, end in ((-1, v[0]), (1, v[1])):
                side = 1 if e.focal > 0 else -1
                neck = end - n * 1j * sign * 6 / self.scale
                tip, base = (end, neck) if side == 1 else (neck, end)
                for dx in (-4, 4):
                    self._line(p, tip, base + n * dx / self.scale)
            if selected:
                p.setPen(pen("#aaa0b6"))
                for sign in (-1, 1):
                    f = self.pt(c + sign * abs(e.focal) * n)
                    p.drawLine(f - QPointF(3, 0), f + QPointF(3, 0))
                    p.drawLine(f - QPointF(0, 3), f + QPointF(0, 3))
                    p.setFont(ui_font(10))
                    p.drawText(f + QPointF(4, -4), "F")
        elif e.kind in ("mirror", "screen"):
            span = abs(v[1] - v[0]) * self.scale
            marks = max(1, min(28, int(span / 10)))
            p.setPen(pen(color, 1))
            for i in range(marks):
                mark = v[0] + (v[1] - v[0]) * (i + .5) / marks
                self._line(p, mark, mark + (4 + (4j if e.kind == "mirror" else 0)) * n / self.scale)
        if e.kind in SOURCE_KINDS:
            p.setPen(pen(INK, 1.5))
            p.setBrush(QColor("#4b3a54"))
            p.drawEllipse(self.pt(c), 4.8, 4.8)
            p.setBrush(Qt.NoBrush)
            if e.kind == "point":
                p.drawEllipse(self.pt(c), 8, 8)
        if selected:
            p.setPen(pen(VIOLET, 1, Qt.DotLine))
            self._line(p, c, self._handle(e))
            p.setPen(pen(VIOLET, 1.4))
            p.setBrush(QColor(GROUND))
            p.drawEllipse(self.pt(self._handle(e)), 4.2, 4.2)
            p.setBrush(Qt.NoBrush)
            p.drawRect(QRectF(self.pt(c) - QPointF(3, 3), QSizeF(6, 6)))
        pos = min((self.pt(point) for point in v), key=lambda point: point.y())
        p.setFont(ui_font(11))
        p.setPen(pen(color))
        width = p.fontMetrics().horizontalAdvance(e.name)
        pos = QPointF(max(4, min(self.width() - width - 4, pos.x() + 7)), pos.y() - 8)
        if -18 < pos.y() < self.height() + 18:
            p.drawText(QPointF(pos.x(), max(14, pos.y())), e.name)
