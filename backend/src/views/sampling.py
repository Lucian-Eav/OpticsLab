"""Map mouse positions on a sensor or plot to a calibrated parameter."""

import numpy as np
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import QWidget


class SampleView(QWidget):
    parameterPicked = pyqtSignal(str, float)
    pointPicked = pyqtSignal(str, float, str, float)

    def __init__(self):
        super().__init__()
        self.pick_regions = []
        self._sampling = None
        self.setMouseTracking(True)

    def add_panel_region(self, panel, rect):
        if panel.pick_x:
            region = (panel.pick_x, rect, panel.xlim)
            if panel.pick_y:
                region += (panel.pick_y, panel.ylim)
            self.pick_regions.append(region)

    def _sample(self, x, y):
        key, rect, limits = self._sampling[:3]
        fraction = min(1., max(0., (x - rect.left()) / rect.width()))
        px = limits[0] + fraction * (limits[1] - limits[0])
        if len(self._sampling) == 5:
            ykey, ylim = self._sampling[3:]
            fy = min(1., max(0., (rect.bottom() - y) / rect.height()))
            self.pointPicked.emit(key, px, ykey, ylim[0] + fy * (ylim[1] - ylim[0]))
        else:
            self.parameterPicked.emit(key, px)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            for region in self.pick_regions:
                if region[1].contains(event.localPos()):
                    self._sampling = region
                    self._sample(event.x(), event.y())
                    event.accept()
                    return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._sampling is not None:
            self._sample(event.x(), event.y())
            return
        active = any(region[1].contains(event.localPos()) for region in self.pick_regions)
        self.setCursor(Qt.CrossCursor if active else Qt.ArrowCursor)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._sampling = None
        super().mouseReleaseEvent(event)


def srgb_bytes(linear):
    """Display transfer for color images from the solver (rows left in input order)."""
    values = np.clip(linear, 0., 1.)
    encoded = np.where(values <= 0.0031308, 12.92 * values,
                       1.055 * values ** (1 / 2.4) - 0.055)
    return np.ascontiguousarray(np.rint(encoded * 255), dtype=np.uint8)
