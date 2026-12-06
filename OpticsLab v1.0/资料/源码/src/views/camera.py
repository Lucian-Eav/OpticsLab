"""A simulated integrating monochrome camera for experiments with an image plane."""

import numpy as np
from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QImage, QPainter, QPen
from .sampling import SampleView, srgb_bytes


IMAGE_PLANES = {
    "slab": 1,
    **dict.fromkeys(("vectorlight", "polarimeter", "compensator", "calcite", "prisms", "rotation", "lcdpixel"), 0),
    **dict.fromkeys(("pinhole", "babinet", "zones", "talbot", "aperturefield",
                     "imagequality", "fourierbench", "gratingspec", "hologram"), 0),
    **dict.fromkeys(("youngpol", "virtual", "localization", "michelsonlab", "fplab", "wedge", "whitescan"), 0),
    "double": 0,
    "michelson": 0,
    "newton": 0,
    "fp": 0,
    "fresnel": 0,
    "grating": 0,
    "airy": 0,
    "abbe": 2,
    "window": 0,
    "filmcolor": 0,
    "ghshift": 0,
}


def expose(intensity, ev, noisy, seed=31):
    """Relative exposure at unit irradiance. Return linear sensor counts in [0,1]."""
    capacity = 1024
    expected = np.maximum(np.asarray(intensity), 0) * 800 * 2.0**ev
    if noisy:
        rng = np.random.default_rng(seed)
        expected = rng.poisson(expected) + rng.normal(0, 2, expected.shape)
    return np.clip(np.rint(expected), 0, capacity) / capacity


class CameraView(SampleView):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(155)
        self.setAccessibleName("模拟探测器曝光图像")
        self.image = QImage()
        self.aspect = 1.0
        self.panel = None

    def capture(self, panel, ev, noisy, hue, recorded=False):
        signal = panel.data if recorded else expose(panel.data, ev, noisy)
        self.panel = panel
        if panel.palette == "rgb":
            linear = signal[::-1]
            saturated = (signal == 1).any(axis=2)
        else:
            rgb = np.array(QColor(hue).getRgb()[:3]) / 255
            linear = signal[::-1, :, None] * rgb[None, None, :] ** 2.2
            saturated = signal == 1
        buf = srgb_bytes(linear)
        h, w = buf.shape[:2]
        self.image = QImage(buf.data, w, h, buf.strides[0], QImage.Format_RGB888).copy()
        self.aspect = (panel.xlim[1] - panel.xlim[0]) / (panel.ylim[1] - panel.ylim[0])
        self.update()
        return np.mean(saturated) * 100

    def paintEvent(self, event):
        self.pick_regions.clear()
        painter = QPainter(self)
        painter.fillRect(self.rect(), Qt.black)
        if self.image.isNull():
            return
        space = QRectF(self.rect()).adjusted(14, 14, -14, -14)
        width = min(space.width(), space.height() * self.aspect)
        height = width / self.aspect
        frame = QRectF(
            space.center().x() - width / 2,
            space.center().y() - height / 2,
            width,
            height,
        )
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.drawImage(frame, self.image)
        if self.panel.pick_x:
            self.add_panel_region(self.panel, frame)
            xmin, xmax = self.panel.xlim
            for xs, _, style in self.panel.paths:
                if not self.panel.pick_y and style in ("section", "marker") and len(xs) and np.ptp(xs) == 0:
                    x = round(frame.left() + (xs[0] - xmin) / (xmax - xmin) * frame.width())
                    painter.setPen(Qt.white)
                    painter.drawLine(x, round(frame.top()), x, round(frame.top()) + 7)
                    painter.drawLine(x, round(frame.bottom()) - 7, x, round(frame.bottom()))
            for name, px, py in self.panel.probes:
                ymin, ymax = self.panel.ylim
                x = frame.left() + (px - xmin) / (xmax - xmin) * frame.width()
                y = frame.bottom() - (py - ymin) / (ymax - ymin) * frame.height()
                for color, width in ((Qt.black, 3), (Qt.white, 1)):
                    painter.setPen(QPen(color, width))
                    painter.drawLine(QPointF(x-6, y), QPointF(x+6, y))
                    painter.drawLine(QPointF(x, y-6), QPointF(x, y+6))
                label = QRectF(min(frame.right()-16, x+4), max(frame.top(), y-19), 16, 17)
                painter.fillRect(label, QColor(0, 0, 0, 180))
                painter.drawText(label, Qt.AlignCenter, name)
        painter.setPen(QColor("#565656"))
        painter.drawRect(frame)
