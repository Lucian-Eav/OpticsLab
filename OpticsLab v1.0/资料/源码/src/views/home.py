"""The laboratory entrance and its interactive reflected-light plate."""

import numpy as np
from PyQt5.QtCore import QPointF, QRectF, QSize, Qt
from PyQt5.QtGui import QColor, QFont, QImage, QPainter, QPen
from PyQt5.QtWidgets import (
    QButtonGroup, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from .. import VERSION
from ..experiments import THEMES
from ..experiments.interference import newton_intensity
from .bench_scenes import wavelength_colour
from .icons import icon
from .style import ui_font


def label(value, role):
    item = QLabel(value)
    item.setObjectName(role)
    return item


class RingPlate(QWidget):
    """Resample the same radial intensity function used by the Newton bench."""

    def __init__(self, radius):
        super().__init__()
        self.radius = radius
        self.wavelength = 532
        self.raster = None
        self.setMinimumSize(180, 142)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setAccessibleName("牛顿环反射光强预览")

    def set_wavelength(self, value):
        self.wavelength = value
        self.raster = None
        self.update()

    def resizeEvent(self, event):
        self.raster = None
        super().resizeEvent(event)

    def paintEvent(self, event):
        w, h = self.width(), self.height()
        scale = h / 3.6  # logical pixels per millimetre
        if self.raster is None:
            density = min(self.devicePixelRatioF(), 2)
            y, x = np.ogrid[:round(h * density), :round(w * density)]
            r2 = ((x / density - w * .53) ** 2 + (y / density - h * .49) ** 2) / scale**2
            signal = newton_intensity(r2, self.wavelength, self.radius, 0)
            # Smooth visual falloff at the edge of the illuminated field.
            signal = np.sqrt(signal) * np.exp(-r2 / 3.0)
            hue = QColor(wavelength_colour(self.wavelength)).getRgb()[:3]
            pixels = np.ascontiguousarray((signal[..., None] * hue).astype("uint8"))
            self.raster = QImage(pixels.data, pixels.shape[1], pixels.shape[0],
                                 pixels.strides[0], QImage.Format_RGB888).copy()
        p = QPainter(self)
        p.drawImage(self.rect(), self.raster)
        p.setPen(QPen(Qt.white, 1))
        p.setFont(ui_font(11))
        x0, y0 = w - 20 - scale / 2, h - 18
        p.drawLine(QPointF(x0, y0), QPointF(w - 20, y0))
        for pos in (x0, w - 20):
            p.drawLine(QPointF(pos, y0 - 3), QPointF(pos, y0 + 3))
        p.drawText(QRectF(w - 97, y0 - 22, 78, 18), Qt.AlignRight, "0.5 mm")


class ThemeButton(QPushButton):
    def __init__(self, theme, enter):
        super().__init__()
        self.theme = theme
        self.symbol = icon(theme.key, size=28)
        self.setObjectName("homeTheme")
        self.setAccessibleName(f"{theme.name}，{len(theme.experiments)} 项实验")
        self.setToolTip("、".join(e.name for e in theme.experiments))
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(77)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.clicked.connect(lambda: enter(theme))

    def sizeHint(self):
        return QSize(182, 77)

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setPen(Qt.white)
        self.symbol.paint(p, 15, 24, 28, 28)
        p.setFont(ui_font(16, QFont.DemiBold))
        p.drawText(QRectF(54, 10, self.width() - 78, 30), Qt.AlignVCenter, self.theme.name)
        p.setFont(ui_font(11))
        p.drawText(QRectF(55, 39, self.width() - 68, 24), Qt.AlignVCenter,
                   f"{self.theme.chapters}   ·   {len(self.theme.experiments)} 项实验")
        p.drawText(QRectF(self.width() - 27, 12, 16, 25), Qt.AlignCenter, "↗")


class HomePage(QScrollArea):
    def __init__(self, enter, start_plate):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setAccessibleName("物理光学实验室主页")
        body = QWidget()
        body.setObjectName("homePage")
        outer = QHBoxLayout(body)
        outer.setContentsMargins(20, 10, 20, 18)
        content = QWidget()
        content.setMaximumWidth(1100)
        outer.addWidget(content)
        col = QVBoxLayout(content)
        col.setSpacing(14)
        col.setContentsMargins(0, 0, 0, 0)
        mast = QHBoxLayout()
        mast.addWidget(label("OPTICSLAB   /   PHYSICAL OPTICS", "homeKicker"))
        mast.addStretch()
        mast.addWidget(label(f"物理光学实验室     v{VERSION}", "homeSmall"))
        col.addLayout(mast)
        rule = QFrame()
        rule.setObjectName("rule")
        rule.setFixedHeight(1)
        col.addWidget(rule)

        hero = QFrame()
        hero.setObjectName("homeHero")
        split = QHBoxLayout(hero)
        split.setSpacing(12)
        split.setContentsMargins(22, 16, 13, 16)
        copy = QVBoxLayout()
        copy.setSpacing(7)
        copy.addStretch()
        copy.addWidget(label("反射干涉   /   NEWTON’S RINGS", "homeKicker"))
        copy.addWidget(label("牛顿环", "homeTitle"))
        desc = label("透镜与平板之间的空气膜，如何把一道单色光变成一圈圈明暗相间的圆环？", "homeLead")
        desc.setWordWrap(True)
        copy.addWidget(desc)
        copy.addSpacing(4)
        self.plate = RingPlate(next(e for t in THEMES for e in t.experiments if e.key == "newton").defaults()["r"])
        switches = QHBoxLayout()
        switches.setSpacing(5)
        self.wavelengths = QButtonGroup(self)
        for wavelength in (450, 532, 635):
            b = QPushButton(f"{wavelength} nm")
            b.setObjectName("homeWave")
            b.setAccessibleName(f"用 {wavelength} 纳米光照明")
            b.setCheckable(True)
            b.setChecked(wavelength == self.plate.wavelength)
            b.setCursor(Qt.PointingHandCursor)
            self.wavelengths.addButton(b, wavelength)
            b.clicked.connect(lambda checked, v=wavelength: self.plate.set_wavelength(v))
            switches.addWidget(b)
        switches.addStretch()
        copy.addLayout(switches)
        self.open_feature = QPushButton("进入牛顿环实验    →")
        self.open_feature.setObjectName("primary")
        self.open_feature.setCursor(Qt.PointingHandCursor)
        self.open_feature.clicked.connect(lambda: start_plate(self.plate.wavelength))
        copy.addWidget(self.open_feature, 0, Qt.AlignLeft)
        copy.addStretch()
        split.addLayout(copy, 4)
        split.addWidget(self.plate, 5)
        hero.setMinimumHeight(238)
        hero.setMaximumHeight(335)
        col.addWidget(hero, 4)

        section = QHBoxLayout()
        section.addWidget(label("按主题进入实验", "homeSection"))
        section.addStretch()
        section.addWidget(label(f"{len(THEMES)} 个主题    /    {sum(len(t.experiments) for t in THEMES)} 项实验", "homeSmall"))
        col.addLayout(section)
        grid = QGridLayout()
        grid.setSpacing(10)
        self.tiles = []
        for idx, theme in enumerate(THEMES):
            tile = ThemeButton(theme, enter)
            self.tiles.append(tile)
            grid.addWidget(tile, idx // 3, idx % 3)
        col.addLayout(grid)
        col.addStretch(1)
        self.setWidget(body)
