"""Orthographic volume rendering of a rectangular cavity's signed Ez mode."""
from functools import lru_cache
from itertools import product

import numpy as np
from PyQt5.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QImage, QPainter, QPen, QPolygonF, QTransform
from PyQt5.QtWidgets import QWidget

from ..experiments.resonance_lab import MODE_NAMES, rect_field
from .style import ui_font


_CORNERS = np.array(list(product((0., 1.), repeat=3)))
_PLANES = ((0, 1, 2), (0, 2, 1), (1, 2, 0))
_COLOURS = np.array([[123, 165, 224], [251, 216, 169]], dtype=np.uint8)


def _quad(i, j, normal, pos):
    result = np.zeros((4, 3))
    result[:, i] = (0, 1, 1, 0)
    result[:, j] = (0, 0, 1, 1)
    result[:, normal] = pos
    return result


def _rgba(field, section):
    # The field sign is encoded in hue. Only |Ez| controls the opacity.
    buf = np.empty((*field.shape, 4), np.uint8)
    buf[..., :3] = _COLOURS[(field > 0).astype(np.int8)]
    buf[..., 3] = np.rint(139 * abs(field) if section else 36 * abs(field)**2.5)
    return QImage(buf.data, buf.shape[1], buf.shape[0], buf.strides[0],
                  QImage.Format_RGBA8888).copy()


def _slice_image(mode, axes, position, section=False):
    u = np.linspace(0, 1, 83)
    i, j, normal = axes
    coordinates = [None] * 3
    coordinates[i], coordinates[j], coordinates[normal] = u[None, :], u[:, None], position
    # Rectangular PEC TM mode shapes depend on fractional coordinates.
    field = rect_field({"mode": mode, "Lx": 1, "Ly": 1, "Lz": 1}, *coordinates)
    return _rgba(np.broadcast_to(field, (len(u), len(u))), section)


@lru_cache(maxsize=9)
def _stack(mode, axes):
    return tuple((_quad(*axes, p), _slice_image(mode, axes, p))
                 for p in (np.arange(64) + .5) / 64)


def _texture(painter, corners, image):
    a, b, _, d = corners
    ab, ad = (b-a) / image.width(), (d-a) / image.height()
    transform = QTransform(ab[0], ab[1], ad[0], ad[1], a[0], a[1])
    painter.save()
    painter.setTransform(transform, True)
    painter.drawImage(QPointF(), image)
    painter.restore()


class CavityVolume(QWidget):
    sliceChanged = pyqtSignal(float)

    def __init__(self, external_slice=False):
        super().__init__()
        self.external_slice = external_slice
        self.setMinimumHeight(195)
        self.setAccessibleName('三维腔模，拖动旋转，在右侧移动剖面' if external_slice else '三维腔模，拖动旋转，底部标尺移动剖面')
        self.values = None
        self.drag = None
        self.slicing = False
        self.rail = QRectF()
        self.reset_camera()

    def reset_camera(self):
        self.yaw, self.pitch, self.zoom = -.65, .38, 1.
        self.update()

    def set_mode(self, params):
        self.values = params.copy()
        self.update()

    def _set_slice(self, x):
        self.sliceChanged.emit(float(np.clip((x-self.rail.left()) / self.rail.width(), 0, 1)*100))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.slicing = not self.external_slice and self.rail.adjusted(-8, -8, 8, 8).contains(event.pos())
            if self.slicing:
                self._set_slice(event.x())
            else:
                self.drag = event.pos()
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self.slicing:
            self._set_slice(event.x())
        elif self.drag is not None:
            delta = event.pos() - self.drag
            self.yaw += delta.x() * .01
            self.pitch = float(np.clip(self.pitch + delta.y()*.009, -1.50, 1.50))
            self.drag = event.pos()
            self.update()

    def mouseReleaseEvent(self, event):
        self.slicing, self.drag = False, None
        self.unsetCursor()

    def wheelEvent(self, event):
        self.zoom = float(np.clip(self.zoom * 1.1**(event.angleDelta().y()/120), .60, 1.40))
        self.update()
        event.accept()

    def mouseDoubleClickEvent(self, event):
        self.reset_camera()

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#090a0d"))
        v = self.values
        if not v:
            return
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.setFont(ui_font(12))
        dims = np.array([v[k] for k in ("Lx", "Ly", "Lz")])
        cy, sy = np.cos(self.yaw), np.sin(self.yaw)
        ce, se = np.cos(self.pitch), np.sin(self.pitch)
        right, up, normal = np.array((cy, sy, 0)), np.array((-sy*se, cy*se, ce)), np.array((sy*ce, -cy*ce, se))
        plane = np.vstack((right, -up))
        extrema = (_CORNERS-.5)*dims @ plane.T
        span = np.ptp(extrema, axis=0)
        scale = self.zoom * min((self.width() - 78)/span[0], (self.height()-100)/span[1])

        def project(coords):
            return (np.asarray(coords)-.5)*dims @ plane.T * scale + (self.width()/2, self.height()/2-5)

        def line(a, b):
            p.drawLine(QPointF(*a), QPointF(*b))

        corners = project(_CORNERS)
        edges = [(i, j) for i in range(8) for j in range(i+1, 8)
                 if np.count_nonzero(_CORNERS[i] != _CORNERS[j]) == 1]
        p.setPen(QPen(QColor("#555c67"), 1, Qt.DotLine))
        for i, j in edges:
            line(corners[i], corners[j])
        mode = int(v["mode"])
        axis = int(np.argmax(abs(normal)/dims))
        axes = next(a for a in _PLANES if a[2] == axis)
        layers = _stack(mode, axes)
        for quad, texture in (layers if normal[axis] > 0 else reversed(layers)):
            _texture(p, project(quad), texture)

        cut_axes = _PLANES[int(v["plane"])]
        percent = v["slice"] / 100
        cut = project(_quad(*cut_axes, percent))
        _texture(p, cut, _slice_image(mode, cut_axes, percent, True))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor("#c8cbd1"), 1, Qt.DashLine))
        p.drawPolygon(QPolygonF([QPointF(*pt) for pt in cut]))
        front = normal > 0
        p.setPen(QPen(QColor("#b3bac4"), 1.1))
        for i, j in edges:
            fixed = _CORNERS[i] == _CORNERS[j]
            if np.any((_CORNERS[i] == front) & fixed):
                line(corners[i], corners[j])
        p.setPen(Qt.white)
        p.drawText(QRectF(14, 8, self.width()/2, 22), Qt.AlignLeft, f"{MODE_NAMES[mode]}   ·   纵向电场")
        origin = np.array([40., self.height()-68.])
        for name, direction in zip("xyz", plane.T):
            tip = origin+21*direction
            p.setPen(QPen(QColor("#888e98"), 1))
            line(origin, tip)
            p.setPen(Qt.white)
            p.drawText(QPointF(*(tip+7*direction)), name)
        for i, text in enumerate(("−E", "+E")):
            x = self.width()-108+i*50
            p.setBrush(QColor(*map(int, _COLOURS[i])))
            p.setPen(Qt.NoPen)
            p.drawEllipse(QPointF(x, 18), 3.5, 3.5)
            p.setPen(Qt.white)
            p.drawText(QPointF(x+8, 22), text)
        if self.external_slice:
            return
        self.rail = QRectF(18, self.height()-25, max(45, self.width()-175), 8)
        y = self.rail.center().y()
        p.setPen(QPen(QColor("#52545d"), 2))
        line((self.rail.left(), y), (self.rail.right(), y))
        p.setPen(Qt.NoPen)
        p.setBrush(Qt.white)
        p.drawEllipse(QPointF(self.rail.left()+self.rail.width()*percent, y), 4, 4)
        p.setPen(Qt.white)
        axis_name = "xyz"[cut_axes[2]]
        p.drawText(QRectF(self.rail.right()+9, y-11, 138, 22), Qt.AlignCenter,
                   f"剖面 {axis_name} = {dims[cut_axes[2]]*percent:.2f} μm")
