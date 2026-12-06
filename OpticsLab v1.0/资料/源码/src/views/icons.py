import math
from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import (
    QColor,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)


def icon(kind, colour="#ffffff", size=24):
    pix = QPixmap(size * 2, size * 2)
    pix.fill(Qt.transparent)
    pix.setDevicePixelRatio(2)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size / 26, size / 26)
    p.setPen(QPen(QColor(colour), 1.55, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))

    def line(a, b, c, d):
        p.drawLine(QPointF(a, b), QPointF(c, d))

    def sine(y):
        path = QPainterPath(QPointF(2, y))
        for i in range(1, 45):
            x = i / 2
            path.lineTo(2 + x, y + 3.5 * math.sin(2 * math.pi * x / 14))
        p.drawPath(path)

    if kind == "brand":
        p.setBrush(QColor("#080808"))
        p.setPen(QPen(QColor("#555555"), .7))
        p.drawRoundedRect(QRectF(.8, .8, 24.4, 24.4), 6, 6)
        p.translate(13, 13)
        p.rotate(-17)
        p.setBrush(Qt.NoBrush)

        def edge(t, side):
            phase = math.tau * (1.35 * t + .06)
            r = side * math.sin(math.pi * t) ** .75
            return QPointF(23 * (t - .5) + 1.8 * r * math.cos(phase), 8 * r * math.sin(phase))

        p.setPen(QPen(QColor("#989898"), .7))
        for i in range(1, 15):
            t = i / 15
            p.drawLine(edge(t, -1), edge(t, 1))
        for side in (-1, 1):
            p.setPen(QPen(QColor("#c1c1c1") if side < 0 else Qt.white, 1.25))
            path = QPainterPath(edge(0, side))
            for i in range(1, 61):
                path.lineTo(edge(i / 60, side))
            p.drawPath(path)
    elif kind == "home":
        line(3, 12, 13, 4)
        line(13, 4, 23, 12)
        p.drawRoundedRect(QRectF(6, 12, 14, 10), 1, 1)
    elif kind == "wave":
        sine(9)
        sine(16)
    elif kind == "interface":
        line(2, 16, 24, 16)
        line(4, 3, 13, 16)
        line(13, 16, 22, 4)
        line(13, 16, 15, 24)
    elif kind == "interference":
        for x in [1, 8]:
            p.drawArc(QRectF(x - 6, 3, 17, 20), -85 * 16, 170 * 16)
            p.drawArc(QRectF(x - 3, 6, 11, 14), -78 * 16, 156 * 16)
    elif kind == "diffraction":
        for i in range(-2, 3):
            line(3, 13, 10, 13)
            line(11, 13, 23, 13 + i * 4)
        line(10, 3, 10, 9)
        line(10, 17, 10, 23)
    elif kind == "polarization":
        p.translate(13, 13)
        p.rotate(-35)
        p.drawEllipse(QRectF(-10, -5, 20, 10))
        line(-12, 0, 12, 0)
    elif kind == "guide":
        line(2, 18, 24, 18)
        line(2, 22, 24, 22)
        p.drawEllipse(QRectF(6, 2, 14, 14))
    elif kind == "notes":
        p.drawRoundedRect(QRectF(5, 3, 16, 20), 2, 2)
        line(9, 3, 9, 23)
        line(12, 9, 17, 9)
        line(12, 13, 17, 13)
    p.end()
    return QIcon(pix)
