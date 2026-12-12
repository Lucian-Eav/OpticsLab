"""A rotatable, calibrated view of heights reconstructed from the camera stack."""

import numpy as np
from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QPainter, QPen, QPolygonF
from PyQt5.QtWidgets import QWidget

from .style import ui_font


class TopographyView(QWidget):
    def __init__(self):
        super().__init__()
        self.panel = None
        self.drag = None
        self.setMinimumHeight(175)
        self.setAccessibleName("重建表面，拖动旋转，双击复位")
        self.reset()

    def reset(self):
        self.yaw, self.pitch = -.66, .60
        self.update()

    def set_panel(self, panel):
        self.panel = panel
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.drag = event.pos()
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self.drag is not None:
            delta = event.pos() - self.drag
            self.yaw += delta.x() * .011
            self.pitch = float(np.clip(self.pitch + delta.y() * .009, .08, 1.48))
            self.drag = event.pos()
            self.update()

    def mouseReleaseEvent(self, event):
        self.drag = None
        self.unsetCursor()

    def mouseDoubleClickEvent(self, event):
        self.reset()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), Qt.black)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setFont(ui_font(13))
        painter.setPen(Qt.white)
        p = self.panel
        if p is None:
            painter.drawText(self.rect(), Qt.AlignCenter, "采集轴向序列后可查看重建表面")
            return
        zmin, zmax = np.min(p.data), np.max(p.data)
        painter.drawText(QRectF(10, 5, self.width()-20, 24), Qt.AlignCenter,
                         f"表面高度　{zmin:+.3f} 至 {zmax:+.3f} μm")
        ny, nx = p.data.shape
        # Keep both sides of a sharp edge while reducing the painter's mesh.
        ix = np.unique(np.r_[0:nx:3, nx//2-1, nx//2, nx-1])
        iy = np.unique(np.r_[0:ny:3, ny-1])
        xs, ys = np.meshgrid(np.linspace(*p.xlim, nx)[ix], np.linspace(*p.ylim, ny)[iy])
        horizontal = max(np.ptp(p.xlim), np.ptp(p.ylim))
        z = p.data[np.ix_(iy, ix)]
        span = max(float(zmax-zmin), 1e-6)
        heights = (z - zmin) / span * .28
        x, y = (xs-np.mean(p.xlim))/horizontal, (ys-np.mean(p.ylim))/horizontal
        c, s = np.cos(self.yaw), np.sin(self.yaw)
        tilt, level = np.sin(self.pitch), np.cos(self.pitch)
        depth = x*s + y*c
        fac = min((self.width()-32) / 1.45, (self.height()-75) / 1.5)
        px = self.width()/2 + fac*(x*c-y*s)
        py = self.height()/2 + fac*(depth*tilt-(heights-.14)*level)
        dzdy, dzdx = np.gradient(heights, ys[:, 0]/horizontal, xs[0]/horizontal)
        shade = np.clip((.82 - .30*dzdx - .25*dzdy) /
                        np.sqrt(1+dzdx**2+dzdy**2), 0, 1)
        cells = (depth*level + heights*tilt)[:-1, :-1]
        for i, j in zip(*np.unravel_index(np.argsort(cells, axis=None), cells.shape)):
            idx = ((i,j), (i,j+1), (i+1,j+1), (i+1,j))
            points = QPolygonF([QPointF(px[a,b], py[a,b]) for a,b in idx])
            tone = int(46 + 100*shade[i,j] + 76*(z[i,j]-zmin)/span)
            color = QColor(tone, tone, min(255, tone+3))
            painter.setPen(QPen(color.darker(109), .6))
            painter.setBrush(color)
            painter.drawPolygon(points)
        painter.setPen(Qt.white)
        origin = QPointF(36, self.height()-59)
        for name, dx, dy in (("x", c, s*tilt), ("y", -s, c*tilt), ("z", 0, -level)):
            tip = origin + QPointF(19*dx, 19*dy)
            painter.drawLine(origin, tip)
            painter.drawText(tip + QPointF(5*dx-2, 5*dy), name)
        painter.drawText(QRectF(4, self.height()-29, self.width()-8, 24), Qt.AlignCenter,
                         f"视场 x × y　{np.ptp(p.xlim):g} × {np.ptp(p.ylim):g} μm　·　高度放大显示")
