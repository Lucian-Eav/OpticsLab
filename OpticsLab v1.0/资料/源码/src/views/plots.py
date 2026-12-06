import numpy as np
from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import (
    QColor, QFont, QFontMetrics, QImage, QPainter, QPainterPath, QPen,
)
from .sampling import SampleView, srgb_bytes

from .style import ui_font


def pen(colour, width=1, style=Qt.SolidLine):
    return QPen(QColor(colour), width, style, Qt.RoundCap, Qt.RoundJoin)


def axis_number(value, span):
    if abs(value) < max(abs(span), 1e-20)*1e-9:
        return "0"
    return f"{value:.4g}"


def curve(painter, x, y, rect, xlim, ylim, stroke, width=2, style=Qt.SolidLine):
    px = rect.left() + (np.asarray(x) - xlim[0]) / (xlim[1] - xlim[0]) * rect.width()
    py = rect.bottom() - (np.asarray(y) - ylim[0]) / (ylim[1] - ylim[0]) * rect.height()
    line = QPainterPath(QPointF(px[0], py[0]))
    for a, b in zip(px[1:], py[1:]):
        line.lineTo(float(a), float(b))
    painter.setPen(pen(stroke, width, style))
    painter.drawPath(line)


class FieldView(SampleView):
    def __init__(self):
        super().__init__()
        self.panels = []
        self.images = []
        self.setMinimumHeight(195)
        self.setAccessibleName("实验观测图")

    def update_data(self, panels):
        self.panels = panels
        self.images = []
        title_font = ui_font(14 if len(panels) == 1 else 13, QFont.Medium)
        title_metrics = QFontMetrics(title_font)
        unit_metrics = QFontMetrics(ui_font(12))
        panel_width = 132
        for p in panels:
            units = f"横轴 {p.xunit}   /   纵轴 {p.yunit}"
            panel_width = max(
                panel_width,
                title_metrics.horizontalAdvance(p.name) + 24,
                unit_metrics.horizontalAdvance(units) + 12,
            )
            if p.palette == "vector":
                self.images.append(None)
                continue
            if p.palette == "rgb":
                pixels = srgb_bytes(p.data[::-1])
                h, w = pixels.shape[:2]
                self.images.append(QImage(pixels.data, w, h, pixels.strides[0],
                                          QImage.Format_RGB888).copy())
                continue
            if p.palette == "height":
                span = float(np.ptp(p.data))
                idx = (p.data - np.min(p.data)) * 225 / max(span, 1e-10) + 18
            elif p.palette == "signed":
                idx = (np.clip(p.data, -1, 1) + 1) * 127.5
            else:
                idx = np.sqrt(np.clip(p.data, 0, 1)) * 255
            array = np.ascontiguousarray(idx[::-1], dtype=np.uint8)
            h, w = array.shape
            self.images.append(
                QImage(array.data, w, h, array.strides[0], QImage.Format_Grayscale8).copy()
            )
        self.setMinimumWidth(len(panels) * panel_width)
        self.setAccessibleDescription("，".join(p.name for p in panels))
        self.update()

    def paintEvent(self, event):
        self.pick_regions.clear()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.fillRect(self.rect(), Qt.black)
        count = len(self.panels)
        if not count:
            return
        width = self.width() / count
        for i, (p, image) in enumerate(zip(self.panels, self.images)):
            outer = QRectF(i * width, 0, width, self.height())
            rect = outer.adjusted(40, 49, -14, -27)
            if p.equal:
                side = min(rect.width(), rect.height())
                rect = QRectF(
                    rect.center().x() - side / 2,
                    rect.center().y() - side / 2,
                    side,
                    side,
                )
            elif p.xunit == p.yunit:
                aspect = (p.xlim[1] - p.xlim[0]) / (p.ylim[1] - p.ylim[0])
                w = min(rect.width(), rect.height() * aspect)
                h = w / aspect
                rect = QRectF(
                    rect.center().x() - w / 2, rect.center().y() - h / 2, w, h
                )
            if image:
                painter.drawImage(rect, image)
            else:
                painter.fillRect(rect, Qt.black)
            self.add_panel_region(p, rect)
            painter.setFont(ui_font(12))
            for axis, (lo, hi) in enumerate([p.xlim, p.ylim]):
                ticks = 5 if axis == 0 and rect.width() > 220 else 3
                for index, value in enumerate(np.linspace(lo, hi, ticks)):
                    frac = index / (ticks - 1)
                    painter.setPen(pen("#505050", 0.65, Qt.DotLine))
                    if axis == 0:
                        x = rect.left() + frac * rect.width()
                        painter.drawLine(
                            QPointF(x, rect.top()), QPointF(x, rect.bottom())
                        )
                        box = QRectF(x - 21, rect.bottom() + 3, 42, 17)
                        align = Qt.AlignCenter
                    else:
                        y = rect.bottom() - frac * rect.height()
                        painter.drawLine(
                            QPointF(rect.left(), y), QPointF(rect.right(), y)
                        )
                        box = QRectF(rect.left() - 37, y - 9, 31, 18)
                        align = Qt.AlignRight | Qt.AlignVCenter
                    painter.setPen(Qt.white)
                    painter.drawText(box, align, f"{value:.0f}" if 10 <= abs(value) < 1000 else f"{value:.2g}")
            painter.save()
            painter.setClipRect(rect)
            for xs, ys, style in p.paths:
                stroke, line_style = {
                    "trajectory": ("#ffffff", Qt.SolidLine),
                    "vector": ("#ffffff", Qt.DashLine),
                    "marker": ("#ffffff", Qt.SolidLine),
                    "section": ("#c4c4c4", Qt.DashDotLine),
                    "line": ("#acacac", Qt.SolidLine),
                }[style]
                curve(
                    painter,
                    xs,
                    ys,
                    rect,
                    p.xlim,
                    p.ylim,
                    stroke,
                    1 if style == "line" else 2.3,
                    line_style,
                )
            painter.restore()
            painter.setPen(Qt.white)
            painter.setFont(ui_font(14 if count == 1 else 13, QFont.Medium))
            painter.drawText(
                outer.adjusted(12, 4, -10, 0), Qt.AlignTop | Qt.AlignHCenter, p.name
            )
            painter.setFont(ui_font(12))
            painter.drawText(
                QRectF(outer.left() + 5, 26, outer.width() - 10, 19),
                Qt.AlignCenter,
                f"横轴 {p.xunit}   /   纵轴 {p.yunit}",
            )


class CurveView(SampleView):
    def __init__(self):
        super().__init__()
        self.trace = None
        self.setMinimumHeight(138)
        self.setAccessibleName("定量曲线")

    def update_data(self, trace):
        self.trace = trace
        self.update()

    def paintEvent(self, event):
        self.pick_regions.clear()
        if self.trace is None:
            return
        tr = self.trace
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), Qt.black)
        rect = QRectF(54, 27, self.width() - 78, self.height() - 70)
        xlim = (tr.x[0], tr.x[-1])
        if tr.pick_x:
            self.pick_regions.append((tr.pick_x, rect, xlim))
        ymin = min(0, min(float(np.min(y)) for _, y in tr.curves))
        ymax = max(float(np.max(y)) for _, y in tr.curves)
        ylim = (ymin, ymax if ymax > ymin + 1e-12 else ymin + 1)
        painter.setFont(ui_font(12))
        for value in np.linspace(*ylim, 3):
            y = rect.bottom() - (value - ymin) / (ylim[1] - ymin) * rect.height()
            painter.setPen(pen("#393939", 1, Qt.DashLine))
            painter.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
            painter.setPen(Qt.white)
            painter.drawText(
                QRectF(0, y - 10, rect.left() - 7, 20),
                Qt.AlignVCenter | Qt.AlignRight,
                axis_number(value, ylim[1] - ylim[0]),
            )
        for value in np.linspace(*xlim, 5):
            x = rect.left() + (value - xlim[0]) / (xlim[1] - xlim[0]) * rect.width()
            painter.setPen(Qt.white)
            painter.drawText(
                QRectF(x - 24, rect.bottom() + 1, 48, 21),
                Qt.AlignCenter,
                axis_number(value, xlim[1] - xlim[0]),
            )
        painter.drawText(QRectF(0, 2, 100, 20), Qt.AlignCenter, tr.ylabel)
        painter.drawText(
            QRectF(rect.left(), rect.bottom() + 19, rect.width(), 23),
            Qt.AlignCenter,
            tr.xlabel,
        )
        colours = ["#ffffff", "#bdbdbd", "#999999"]
        styles = [Qt.SolidLine, Qt.DashLine, Qt.DotLine]
        legend_right = rect.right()
        for i, (label, _) in reversed(list(enumerate(tr.curves))):
            length = painter.fontMetrics().horizontalAdvance(label) + 9
            painter.setPen(Qt.white)
            painter.drawText(
                QRectF(legend_right - length, 0, length, 22),
                Qt.AlignVCenter | Qt.AlignLeft,
                label,
            )
            painter.setPen(pen(colours[i], 2, styles[i]))
            painter.drawLine(
                QPointF(legend_right - length - 20, 11),
                QPointF(legend_right - length - 5, 11),
            )
            legend_right -= length + 32
        painter.save()
        painter.setClipRect(rect.adjusted(-1, -2, 1, 2))
        for name, value in tr.marks:
            if xlim[0] <= value <= xlim[1]:
                pos = rect.left() + (value-xlim[0]) * rect.width() / (xlim[1]-xlim[0])
                painter.setPen(pen("#eeeeee", 1, Qt.DashDotLine))
                painter.drawLine(QPointF(pos, rect.top()), QPointF(pos, rect.bottom()))
                painter.drawText(QPointF(min(pos+3, rect.right()-13), rect.top()+13), name)
        if tr.marker is not None:
            curve(
                painter,
                [tr.marker] * 2,
                ylim,
                rect,
                xlim,
                ylim,
                "#c4c4c4",
                1,
                Qt.DotLine,
            )
        # Dashed series sit on top of the solid curve when two solutions coincide.
        for i, (_, ys) in enumerate(tr.curves):
            curve(
                painter,
                tr.x,
                ys,
                rect,
                xlim,
                ylim,
                colours[i],
                2 if i == 0 else 1.6,
                styles[i],
            )
        painter.restore()
