"""The entrance to the lab, with a vector study of elliptically polarized light."""

import math

from PyQt5.QtCore import QPointF, QRectF, QSize, Qt
from PyQt5.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt5.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton,
                             QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

from ..experiments import THEMES
from .icons import icon
from .style import ui_font


class PolarizationMark(QWidget):
    """Project the transverse field of a polarized wave packet onto the page."""

    def __init__(self):
        super().__init__()
        self.setMinimumSize(280, 185)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setAccessibleName("椭圆偏振光波包")

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        scale = min(self.width() / 540, self.height() / 295)
        p.translate(self.width() / 2, self.height() / 2)
        p.scale(scale, scale)
        p.rotate(-12)

        def field(t, radial=1):
            phase = math.tau * (2.7 * t + 0.085)
            envelope = math.exp(-((t - 0.52) / 0.38) ** 2)
            # Project an ellipse in the transverse plane; the envelope tapers both ends.
            return QPointF((t - .5) * 452 + radial * envelope * 38 * math.cos(phase),
                           radial * envelope * 99 * math.sin(phase))

        def line(radial):
            path = QPainterPath(field(0, radial))
            for i in range(1, 301):
                path.lineTo(field(i / 300, radial))
            return path

        p.setPen(QPen(QColor(83, 83, 83), .8, Qt.DashLine))
        p.drawLine(QPointF(-256, 0), QPointF(253, 0))
        p.setPen(QPen(QColor(245, 245, 245, 110), 1))
        p.drawLine(QPointF(246, -3), QPointF(253, 0))
        p.drawLine(QPointF(246, 3), QPointF(253, 0))
        # The opposing edge and transverse rulings define a twisted field ribbon.
        for i in range(125):
            t = i / 124
            depth = .5 + .5 * math.cos(math.tau * (2.7 * t + .085))
            p.setPen(QPen(QColor(235, 235, 235, round(45 + 111 * depth)), .85))
            p.drawLine(field(t, -1), field(t))
        for radial in (-1, -.65, .65, 1):
            rim = QLinearGradient(-235, 0, 235, 0)
            strength = 252 if radial == 1 else 165 if radial == -1 else 57
            for u, alpha in ((0, .14), (.18, .75), (.5, 1), (.82, .82), (1, .18)):
                rim.setColorAt(u, QColor(255, 255, 255, round(strength * alpha)))
            p.setPen(QPen(rim, 1.8 if radial == 1 else 1))
            p.drawPath(line(radial))
        p.end()


class ThemeButton(QPushButton):
    def __init__(self, theme, enter):
        super().__init__()
        self.theme = theme
        self.symbol = icon(theme.key, size=30)
        self.setObjectName("homeTheme")
        self.setAccessibleName(theme.name)
        self.setToolTip("、".join(e.name for e in theme.experiments))
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(73)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.clicked.connect(lambda: enter(theme))

    def sizeHint(self):
        return QSize(190, 73)

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        self.symbol.paint(p, 18, (self.height() - 30) // 2, 30, 30)
        p.setFont(ui_font(17, QFont.Medium))
        p.setPen(Qt.white)
        p.drawText(QRectF(64, 0, self.width() - 99, self.height()), Qt.AlignVCenter, self.theme.name)
        x, y = self.width() - 23, self.height() / 2
        p.setPen(QPen(QColor(255, 255, 255, 163), 1.2))
        p.drawLine(QPointF(x - 3, y - 4), QPointF(x + 1, y))
        p.drawLine(QPointF(x + 1, y), QPointF(x - 3, y + 4))
        p.end()


class HomePage(QScrollArea):
    def __init__(self, enter, back=None):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setAccessibleName("专题实验库")
        body = QWidget()
        body.setObjectName("homePage")
        outer = QHBoxLayout(body)
        outer.setContentsMargins(35, 16, 35, 24)
        content = QWidget()
        content.setMaximumWidth(1070)
        outer.addWidget(content)
        col = QVBoxLayout(content)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(17)
        if back is not None:
            go_back = QPushButton("返回自由光学台")
            go_back.setObjectName("quiet")
            go_back.setCursor(Qt.PointingHandCursor)
            go_back.clicked.connect(back)
            col.addWidget(go_back, 0, Qt.AlignLeft)
        col.addStretch(2)
        hero = QHBoxLayout()
        hero.setSpacing(14)
        words = QVBoxLayout()
        words.setSpacing(0)
        words.addStretch()
        brand = QLabel("OpticsLab")
        brand.setObjectName("homeTitle")
        words.addWidget(brand)
        subject = QLabel("专题实验库")
        subject.setObjectName("homeSubject")
        words.addWidget(subject)
        words.addStretch()
        hero.addLayout(words, 3)
        hero.addWidget(PolarizationMark(), 5)
        col.addLayout(hero, 4)
        rule = QFrame()
        rule.setObjectName("rule")
        rule.setFixedHeight(1)
        col.addWidget(rule)
        grid = QGridLayout()
        grid.setSpacing(10)
        self.tiles = []
        for idx, theme in enumerate(THEMES):
            tile = ThemeButton(theme, enter)
            self.tiles.append(tile)
            grid.addWidget(tile, idx // 3, idx % 3)
        col.addLayout(grid)
        col.addStretch(3)
        self.setWidget(body)
