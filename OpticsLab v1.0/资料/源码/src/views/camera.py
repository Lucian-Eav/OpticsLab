"""A simulated integrating monochrome camera for experiments with an image plane."""

import numpy as np
from PyQt5.QtCore import QRectF, Qt
from PyQt5.QtGui import QColor, QImage, QPainter
from PyQt5.QtWidgets import QWidget


IMAGE_PLANES = {
    "double": 0,
    "michelson": 0,
    "newton": 0,
    "fp": 0,
    "fresnel": 0,
    "grating": 0,
    "airy": 0,
    "abbe": 2,
}


def expose(intensity, ev, noisy, seed=31):
    """Relative exposure at unit irradiance. Return linear sensor counts in [0,1]."""
    capacity = 1024
    expected = np.maximum(np.asarray(intensity), 0) * 800 * 2.0**ev
    if noisy:
        rng = np.random.default_rng(seed)
        expected = rng.poisson(expected) + rng.normal(0, 2, expected.shape)
    return np.clip(np.rint(expected), 0, capacity) / capacity


class CameraView(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(155)
        self.setAccessibleName("模拟探测器曝光图像")
        self.image = QImage()
        self.aspect = 1.0

    def capture(self, panel, ev, noisy, hue):
        signal = expose(panel.data, ev, noisy)
        rgb = np.array(QColor(hue).getRgb()[:3]) / 255
        # Apply the wavelength tint after monochrome detection; display in sRGB.
        linear = signal[::-1, :, None] * rgb[None, None, :] ** 2.2
        encoded = np.where(
            linear <= 0.0031308, 12.92 * linear, 1.055 * linear ** (1 / 2.4) - 0.055
        )
        buf = np.ascontiguousarray(np.uint8(np.clip(encoded * 255, 0, 255)))
        h, w = buf.shape[:2]
        self.image = QImage(buf.data, w, h, buf.strides[0], QImage.Format_RGB888).copy()
        self.aspect = (panel.xlim[1] - panel.xlim[0]) / (panel.ylim[1] - panel.ylim[0])
        self.update()
        return np.mean(signal == 1) * 100

    def paintEvent(self, event):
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
        painter.setPen(QColor("#565656"))
        painter.drawRect(frame)
