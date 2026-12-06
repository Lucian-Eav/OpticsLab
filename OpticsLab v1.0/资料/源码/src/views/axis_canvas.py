"""Native 2D rail and calibrated CMOS field displays for the editable bench."""

import math

import numpy as np
from PyQt5.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import QSizePolicy, QWidget

from .style import ui_font


PAPER = QColor("#eeeef3")
MUTED = QColor("#b3adbd")
ACCENT = QColor("#c69af5")
GRID = QColor("#39343e")


def _tick_step(span, target):
    raw = span / max(1, target)
    magnitude = 10 ** math.floor(math.log10(raw))
    return min((1, 2, 5, 10), key=lambda n: abs(n - raw / magnitude)) * magnitude


def _glyph(painter, kind, selected=False):
    """Draw one component in local coordinates centered on the optical axis."""
    color = ACCENT if selected else PAPER
    painter.setPen(QPen(color, 1.8))
    painter.setBrush(QColor("#3d284f") if selected else QColor("#211c27"))
    if kind == "lens":
        path = QPainterPath(QPointF(0, -25))
        path.quadTo(-12, 0, 0, 25)
        path.quadTo(12, 0, 0, -25)
        painter.drawPath(path)
    elif kind == "source":
        painter.drawRoundedRect(QRectF(-12, -9, 19, 18), 3, 3)
        painter.drawRect(QRectF(7, -5, 5, 10))
        painter.drawLine(-7, -3, 1, -3)
    elif kind == "camera":
        painter.drawRoundedRect(QRectF(-5, -23, 12, 46), 2, 2)
        for y in range(-17, 19, 6):
            painter.drawLine(-5, y, 1, y)
    elif kind == "object":
        painter.drawLine(0, 22, 0, -20)
        painter.drawLine(0, -20, 11, -20)
        painter.drawLine(0, -9, 8, -9)
    elif kind in ("slit", "double_slit", "aperture"):
        segments = ((-24, -8), (8, 24)) if kind == "aperture" else ((-24, -3), (3, 24))
        if kind == "double_slit":
            segments = ((-24, -10), (-6, 6), (10, 24))
        for a, b in segments:
            painter.drawRect(QRectF(-3, a, 6, b - a))
    else:
        painter.drawRoundedRect(QRectF(-5, -22, 10, 44), 2, 2)
        if kind == "grating":
            for y in range(-18, 20, 5):
                painter.drawLine(-4, y, 4, y)
        elif kind == "polarizer":
            for y in range(-14, 18, 9):
                painter.drawLine(-4, y + 4, 4, y - 4)
        elif kind == "waveplate":
            painter.drawLine(0, -18, 0, 18)


class AxisRail(QWidget):
    selected = pyqtSignal(str)
    moved = pyqtSignal(str, float)

    def __init__(self):
        super().__init__()
        self.elements = ()
        self.selected_id = None
        self._moving = None
        self._origin = None
        self._dragging = False
        self._domain = (0.0, 200.0)
        self.setMinimumHeight(122)
        self.setMouseTracking(True)
        self.setToolTip("沿光轴拖动可更改位置；同一位置的器件也可从左侧列表选择。")

    def set_state(self, elements, selected_id):
        self.elements = elements
        self.selected_id = selected_id
        if not self._moving:
            positions = [e.z_mm for e in elements]
            low = min([0.0, *positions])
            high = max([low + 100.0, *positions]) if positions else 200.0
            self._domain = low, high
        self.update()

    def x_for_z(self, z):
        low, high = self._domain
        return 33 + (z - low) / (high - low) * max(1, self.width() - 66)

    def _z_for_x(self, x):
        low, high = self._domain
        return low + (x - 33) * (high - low) / max(1, self.width() - 66)

    def _axis_y(self):
        return self.height() / 2 - 7

    def _hits(self, position):
        if abs(position.y() - self._axis_y()) > 39:
            return []
        return sorted(
            (e for e in self.elements if abs(position.x() - self.x_for_z(e.z_mm)) < 15),
            key=lambda e: abs(position.x() - self.x_for_z(e.z_mm)),
        )

    def mousePressEvent(self, event):
        hits = self._hits(event.pos())
        if event.button() != Qt.LeftButton or not hits:
            return super().mousePressEvent(event)
        # Repeated clicks on a stack cycle its members.
        nearest = hits[0]
        tied = [e for e in hits if abs(self.x_for_z(e.z_mm) - self.x_for_z(nearest.z_mm)) < 3]
        ids = [e.id for e in tied]
        index = (ids.index(self.selected_id) + 1) % len(ids) if self.selected_id in ids else 0
        element = tied[index]
        self._origin = (event.x(), element.z_mm)
        self._moving = element.id
        self._dragging = False
        self.selected.emit(element.id)
        self.setCursor(Qt.ClosedHandCursor)

    def _drag(self, x):
        distance = x - self._origin[0]
        if abs(distance) < 3 and not self._dragging:
            return
        self._dragging = True
        delta = self._z_for_x(x) - self._z_for_x(self._origin[0])
        self.moved.emit(self._moving, round(self._origin[1] + delta, 2))

    def mouseMoveEvent(self, event):
        if self._moving:
            self._drag(event.x())
        else:
            self.setCursor(Qt.OpenHandCursor if self._hits(event.pos()) else Qt.ArrowCursor)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._moving:
            self._drag(event.x())
            self._moving = None
            self._origin = None
            self.set_state(self.elements, self.selected_id)
            self.unsetCursor()
        else:
            super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#111014"))
        width, height = self.width(), self.height()
        cy, ruler = self._axis_y(), height - 24
        low, high = self._domain
        step = _tick_step(high - low, max(2, (width - 65) // 73))
        tick = math.ceil(low / step) * step
        p.setFont(ui_font(10))
        while tick <= high + step * 0.001:
            x = self.x_for_z(tick)
            p.setPen(QPen(QColor("#27242b"), 1, Qt.DotLine))
            p.drawLine(QPointF(x, 13), QPointF(x, ruler))
            p.setPen(MUTED)
            p.drawLine(QPointF(x, ruler), QPointF(x, ruler + 4))
            p.drawText(QRectF(x - 24, ruler + 5, 48, 17), Qt.AlignHCenter, f"{tick:g}")
            tick += step
        p.setPen(GRID)
        p.drawLine(15, int(ruler), width - 15, int(ruler))
        p.setPen(QPen(QColor("#947ba6"), 1.1, Qt.DashLine))
        p.drawLine(12, int(cy), width - 13, int(cy))
        p.setPen(ACCENT)
        p.drawLine(QPointF(width - 19, cy - 3), QPointF(width - 13, cy))
        p.drawLine(QPointF(width - 19, cy + 3), QPointF(width - 13, cy))
        if not self.elements:
            p.setPen(MUTED)
            p.setFont(ui_font(13))
            p.drawText(QRectF(0, cy - 35, width, 26), Qt.AlignCenter, "从左侧添加第一个器件")
        numbered = list(enumerate(self.elements, 1))
        for index, element in sorted(numbered, key=lambda pair: pair[1].id == self.selected_id):
            x = self.x_for_z(element.z_mm)
            selected = element.id == self.selected_id
            p.save()
            p.translate(x, cy)
            if selected:
                p.setBrush(QColor("#261c30"))
                p.setPen(QPen(QColor("#755387"), 1))
                p.drawRoundedRect(QRectF(-16, -31, 32, 62), 6, 6)
            _glyph(p, element.kind, selected)
            p.restore()
        clusters = []
        for index, e in numbered:
            x = self.x_for_z(e.z_mm)
            if clusters and x - clusters[-1][-1][1] < 26:
                clusters[-1].append((index, x, e.id))
            else:
                clusters.append([(index, x, e.id)])
        p.setFont(ui_font(10, QFont.DemiBold))
        for group in clusters:
            first, last = group[0][0], group[-1][0]
            text = f"{first:02d}" if first == last else f"{first:02d}–{last:02d}"
            x = (group[0][1] + group[-1][1]) * 0.5
            p.setPen(ACCENT if any(item[2] == self.selected_id for item in group) else MUTED)
            p.drawText(QRectF(x - 27, cy - 49, 54, 16), Qt.AlignCenter, text)
        p.end()


class CameraField(QWidget):
    """Square sensor and centerline use the same physical x coordinate."""

    def __init__(self):
        super().__init__()
        self.image = None
        self.profile = None
        self.extent = 0.0
        self.message = ""
        self.setMinimumHeight(132)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)

    def clear(self, message):
        self.message = message
        self.image = self.profile = None
        self.update()

    def set_result(self, result, autoscale=False):
        if result.intensity is None:
            self.clear(result.message)
            return
        data = np.asarray(result.intensity)
        self.extent = float(result.extent_mm)
        self.peak = float(np.max(data))
        normalized = np.clip(data / self.peak, 0, 1) if self.peak > 0 else np.zeros_like(data)
        displayed = normalized if autoscale else np.clip(data, 0, 1)
        pixels = np.ascontiguousarray(np.rint(255 * np.sqrt(displayed[::-1])), dtype=np.uint8)
        h, w = pixels.shape
        self.image = QImage(pixels.data, w, h, pixels.strides[0], QImage.Format_Grayscale8).copy()
        self.profile = normalized[h // 2]
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#101013"))
        p.setRenderHint(QPainter.Antialiasing)
        width, height = self.width(), self.height()
        if self.image is None:
            mid = QPointF(width / 2, height * 0.38)
            p.setPen(QPen(QColor("#6f627e"), 1.4))
            p.drawRoundedRect(QRectF(mid.x() - 13, mid.y() - 10, 26, 20), 3, 3)
            p.drawEllipse(mid, 5, 5)
            p.setFont(ui_font(13))
            p.setPen(MUTED)
            p.drawText(QRectF(15, mid.y() + 19, width - 30, height - mid.y() - 20),
                       Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, self.message)
            return

        # Plot the measured sensor at a 1:1 aspect ratio; its physical size
        # comes from the selected detector, independent of the widget size.
        left_width = width * 0.53
        side = max(12, min(left_width - 22, height - 40))
        side = int(side)
        x = (left_width - side) / 2
        y = (height - side) / 2 - 5
        box = QRectF(x, y, side, side)
        p.drawImage(box, self.image)
        p.setPen(GRID)
        p.drawRect(box)
        p.setPen(MUTED)
        p.setFont(ui_font(11))
        p.drawText(QRectF(1, box.bottom() + 4, left_width - 2, 21), Qt.AlignCenter,
                   f"视场 {self.extent:g} × {self.extent:g} mm")

        left = left_width + 18
        right = width - 14
        center_y = height * 0.51
        plot_h = min(max(25, height - 86), 136)
        top, bottom = center_y - plot_h / 2, center_y + plot_h / 2
        p.setPen(PAPER)
        p.setFont(ui_font(12, QFont.DemiBold))
        p.drawText(QRectF(left - 10, top - 27, right - left + 12, 22),
                   Qt.AlignCenter, "中心行   I / Imax")
        for level in (0, 0.5, 1):
            py = bottom - level * plot_h
            p.setPen(QPen(GRID, 1, Qt.DotLine if level else Qt.SolidLine))
            p.drawLine(QPointF(left, py), QPointF(right, py))
            if level != 0.5:
                p.setPen(MUTED)
                p.setFont(ui_font(10))
                p.drawText(QRectF(left - 17, py - 8, 13, 16), Qt.AlignRight, f"{level:g}")
        p.setPen(GRID)
        p.drawLine(QPointF(left, top), QPointF(left, bottom))
        p.setPen(QPen(ACCENT, 1.6))
        path = QPainterPath()
        # Each value is the center of a detector pixel.
        n = len(self.profile)
        for i, value in enumerate(self.profile):
            point = QPointF(left + (i + 0.5) / n * (right - left), bottom - float(value) * plot_h)
            if i:
                path.lineTo(point)
            else:
                path.moveTo(point)
        p.drawPath(path)
        p.setPen(MUTED)
        p.setFont(ui_font(10))
        half = self.extent / 2
        p.drawText(QRectF(left - 4, bottom + 5, 50, 16), Qt.AlignLeft, f"−{half:.3g}")
        p.drawText(QRectF(right - 50, bottom + 5, 52, 16), Qt.AlignRight, f"+{half:.3g}")
        p.drawText(QRectF(left, bottom + 5, right - left, 16), Qt.AlignCenter, "x / mm")
