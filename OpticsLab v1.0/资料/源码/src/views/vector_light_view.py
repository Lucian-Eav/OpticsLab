"""Native instrument for inspecting two coherent vector waves at the same (z,t)."""
import numpy as np
from PyQt5.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF
from PyQt5.QtWidgets import QComboBox, QHBoxLayout, QPushButton, QWidget

from ..experiments import vector_light
from .perspective import Camera
from .style import ui_font


CHANNELS = (("E₁", "#79d9e2"), ("E₂", "#c5a5fa"), ("E₁+E₂", "#ffd38a"))
MAGNETIC = "#c3ceda"
BACKGROUND = "#101015"
AXIS = "#4a4852"
MUTED = "#b5afbb"
ZS = np.linspace(0., 2., 129)
PERIOD = np.linspace(0., 1., 129)


def stroke(color, width=1., style=Qt.SolidLine):
    return QPen(QColor(color), width, style, Qt.RoundCap, Qt.RoundJoin)


def arrow(p, origin, end, color, width=2., style=Qt.SolidLine):
    dx, dy = end.x() - origin.x(), end.y() - origin.y()
    length = np.hypot(dx, dy)
    if length < 1:
        return
    p.setPen(stroke(color, width, style))
    p.drawLine(origin, end)
    head = min(7., length * .28)
    dx, dy = dx / length * head, dy / length * head
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    p.drawPolygon(QPolygonF([end, end + QPointF(-dx - .45*dy, -dy + .45*dx),
                             end + QPointF(-dx + .45*dy, -dy - .45*dx)]))
    p.setBrush(Qt.NoBrush)


def polyline(p, points, color, width, style=Qt.SolidLine):
    path = QPainterPath(points[0])
    for pos in points[1:]:
        path.lineTo(pos)
    p.setPen(stroke(color, width, style))
    p.drawPath(path)


def label(painter, text, x, baseline, color=MUTED, size=11):
    painter.setFont(ui_font(size))
    painter.setPen(QColor(color))
    painter.drawText(QPointF(x, baseline), text)


def component(value):
    return f"{0. if abs(value) < .005 else value:.2f}"


class VectorScope(QWidget):
    parameterDragged = pyqtSignal(str, float)
    hintChanged = pyqtSignal(str)

    def __init__(self, external_probe=False):
        super().__init__()
        self.external_probe = external_probe
        self.params = None
        self.rail = QRectF()
        self.drag = False
        self.orbit_anchor = None
        self.reset_camera()
        self.setMinimumSize(315, 182)
        self.setAccessibleName("偏振场与探针")
        self.setMouseTracking(True)
        self.toolbar = QWidget(self)
        controls = QHBoxLayout(self.toolbar)
        controls.setContentsMargins(8, 2, 8, 2)
        controls.setSpacing(4)
        self.buttons = []
        for channel, (title, color) in enumerate(CHANNELS):
            button = QPushButton(title)
            button.setToolTip(("显示第一束入射电场", "显示第二束入射电场", "显示相干叠加后的总场")[channel])
            button.setAccessibleName(button.toolTip())
            button.setCheckable(True)
            button.setChecked(True)
            button.setCursor(Qt.PointingHandCursor)
            button.setStyleSheet(
                "QPushButton{color:#908995;background:#151419;border:1px solid #3a353e;"
                "border-radius:4px;font-size:12px;min-height:15px;padding:3px 8px;}"
                f"QPushButton:checked{{color:{color};border-color:{color};background:#252129;}}"
                "QPushButton:disabled{color:#746f77;border-color:#363239;background:#17151a;}")
            button.toggled.connect(self.update)
            controls.addWidget(button)
            self.buttons.append(button)
        controls.addStretch()
        self.view = QComboBox()
        for title, key in (("三维场景", "orbit"), ("沿传播方向展开", "propagation"), ("横截面端视", "front")):
            self.view.addItem(title, key)
        self.view.setAccessibleName("场演化视角")
        self.view.setStyleSheet("QComboBox{font-size:12px;padding:2px 5px;min-height:18px;}")
        self.view.currentIndexChanged.connect(self._view_changed)
        controls.addWidget(self.view)
        self._view_changed()

    def reset_camera(self):
        self.azimuth, self.elevation, self.zoom = -41., 14., 1.
        self.update()

    def _view_changed(self):
        self.drag = False
        self.orbit_anchor = None
        self.rail = QRectF()
        orbit = self.view.currentData() == "orbit"
        self.hint = ("拖动画面旋转 · 滚轮缩放 · 双击复位 · 拖动底部标尺移动探针" if orbit else
                     "拖动底部标尺移动探针 · 点击通道比较入射波和合场")
        if self.external_probe:
            self.hint = ('拖动旋转 · 滚轮缩放 · 双击复位 · ' if orbit else '') + '在右侧移动探针或切换通道'
        self.hintChanged.emit(self.hint)
        self.setCursor(Qt.OpenHandCursor if orbit else Qt.ArrowCursor)
        self.update()

    def resizeEvent(self, event):
        if self.toolbar.parentWidget() is self:
            self.toolbar.setGeometry(0, 0, self.width(), 31)
        super().resizeEvent(event)

    def set_fields(self, params):
        self.params = dict(params)
        electric = self.params["vectors"] != 2
        for i, button in enumerate(self.buttons):
            button.setEnabled(i == 2 or electric)
        self.buttons[2].setText(CHANNELS[2][0] if electric else "ηH")
        self.buttons[2].setToolTip("显示相干叠加后的总场" if electric else "显示合成磁场")
        self.update()

    def place(self, pos):
        if self.rail.width() > 0:
            fraction = np.clip((pos.x() - self.rail.left()) / self.rail.width(), 0., 1.)
            self.parameterDragged.emit("probe", float(2 * fraction))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            if self.rail.contains(event.localPos()):
                self.drag = True
                self.place(event.localPos())
            elif self.view.currentData() == "orbit":
                self.orbit_anchor = event.pos()
                self.setCursor(Qt.ClosedHandCursor)
            event.accept()

    def mouseMoveEvent(self, event):
        if self.drag:
            self.place(event.localPos())
        elif self.orbit_anchor is not None:
            delta = event.pos() - self.orbit_anchor
            self.orbit_anchor = event.pos()
            self.azimuth = (self.azimuth - .55 * delta.x()) % 360
            self.elevation = float(np.clip(self.elevation + .45 * delta.y(), -89., 89.))
            self.update()
        else:
            cursor = Qt.OpenHandCursor if self.view.currentData() == "orbit" else Qt.ArrowCursor
            self.setCursor(Qt.SizeHorCursor if self.rail.contains(event.localPos()) else cursor)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            if self.drag:
                self.place(event.localPos())
            self.drag = False
            self.orbit_anchor = None
            self.mouseMoveEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton and self.view.currentData() == "orbit" and not self.rail.contains(event.localPos()):
            self.orbit_anchor = None
            self.reset_camera()
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)

    def wheelEvent(self, event):
        if self.view.currentData() != "orbit":
            return super().wheelEvent(event)
        self.zoom = float(np.clip(self.zoom * 1.14 ** (event.angleDelta().y() / 120), .55, 3.))
        self.update()
        event.accept()

    def _traces(self, channel, samples):
        """Normalized magnetic vectors use eta*H = (-Ey, Ex)."""
        x, y = samples[channel]
        if channel == 2 and self.params["vectors"] != 1:
            yield (-y, x), MAGNETIC, Qt.DashLine, 1.15
        if self.params["vectors"] != 2:
            yield (x, y), CHANNELS[channel][1], Qt.SolidLine, 1.85

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(BACKGROUND))
        v = self.params
        if v is None:
            p.end()
            return
        selected = [i for i, b in enumerate(self.buttons) if b.isChecked() and b.isEnabled()]
        top = 35 if self.toolbar.parentWidget() is self else 5
        graph = QRectF(7, top, self.width() - 14, self.height() - top - (5 if self.external_probe else 28))
        probe = vector_light.electric_channels(v, v["probe"], v["time"])
        waves = vector_light.channel_phasors(v)
        # All orientations and channels use the same physical scale; destructive
        # interference never enlarges the residual to imitate a bright resultant.
        extent = max(1., float(np.abs(waves).max()))
        if selected:
            if self.view.currentData() == "orbit":
                self._scene(p, graph, selected, probe, extent)
            elif self.view.currentData() == "propagation":
                self._propagation(p, graph, selected, probe, extent)
            else:
                self._front(p, graph, selected, probe, extent)
        else:
            p.setFont(ui_font(12))
            p.setPen(QColor(MUTED))
            p.drawText(graph, Qt.AlignCenter, "选择上方通道，显示场矢量")
        if self.external_probe:
            self.rail = QRectF()
        else:
            self._probe_bar(p)
        p.end()

    def _scene(self, p, graph, selected, probe, extent):
        v = self.params
        camera = Camera(self.azimuth, self.elevation, self.zoom, graph.width(), graph.height(),
                        center=(0, 0, 0), span=(8.6, 3.5))
        p.save()
        p.setClipRect(graph)
        p.translate(graph.topLeft())

        def project(vertices):
            xy, depth = camera.project(vertices)
            return [QPointF(*point) for point in xy], depth

        # Camera world basis is (propagation z, transverse x, transverse y).
        # This cyclic ordering keeps x × y = z even when seen from the other side.
        axial = 3.75 * (ZS - 1.)
        plane = 3.75 * (v["probe"] - 1.)
        origins, _ = project(np.column_stack((axial, np.zeros((len(ZS), 2)))))
        base, tip = project([[-4., 0, 0], [4.07, 0, 0]])[0]
        arrow(p, base, tip, "#827b90", 1.1)
        label(p, "+z", tip.x()+3, tip.y()+3)
        for point in origins[::32]:
            p.setPen(stroke("#686270"))
            p.drawEllipse(point, 1.8, 1.8)

        corners, _ = project([(plane, x, y) for x, y in
                              ((-1.12, -1.12), (1.12, -1.12), (1.12, 1.12), (-1.12, 1.12))])
        p.setBrush(QColor(150, 131, 189, 28))
        p.setPen(stroke("#685977", 1.))
        p.drawPolygon(QPolygonF(corners))
        p.setBrush(Qt.NoBrush)
        for x, y, name in ((1.12, 0., "x"), (0., 1.12, "y")):
            a, b = project([(plane, -x, -y), (plane, x, y)])[0]
            p.setPen(stroke("#84778f", 1., Qt.DotLine))
            p.drawLine(a, b)
            label(p, name, b.x()+3, b.y()-2, "#b5a8c7", 10)

        samples = vector_light.electric_channels(v, ZS, v["time"])
        cycle = vector_light.electric_channels(v, v["probe"], PERIOD)
        # Sort short world-space strokes far-to-near so crossings change as the camera orbits.
        strokes = []
        for channel in selected:
            for (x, y), ink, style, width in self._traces(channel, samples):
                if not (np.any(x) or np.any(y)):
                    continue
                points, depths = project(np.column_stack((axial, x / extent, y / extent)))
                curve_color = QColor(ink)
                curve_color.setAlpha(245 if channel == 2 else 175)
                for i in range(0, len(ZS)-1, 4):
                    strokes.append((depths[i:i+5].mean(), points[i:i+5], curve_color, width, style))
                stem_color = QColor(ink)
                stem_color.setAlpha(110 if channel == 2 else 65)
                for i in range(0, len(ZS), 8):
                    strokes.append(((depths[i] + np.dot([axial[i], 0, 0], camera.eye))/2,
                                    [origins[i], points[i]], stem_color, 1., Qt.SolidLine))
        for _, points, ink, width, style in sorted(strokes, key=lambda item: item[0]):
            polyline(p, points, ink, width, style)

        origin = project([(plane, 0., 0.)])[0][0]
        for channel in selected:
            # The ring on the sampling plane is the locus over time at a single z.
            for (x, y), ink, style, _ in self._traces(channel, cycle):
                points, _ = project(np.column_stack((np.full_like(x, plane), x/extent, y/extent)))
                faint = QColor(ink)
                faint.setAlpha(150 if channel == 2 else 82)
                polyline(p, points, faint, 1., style)
            for (x, y), ink, style, _ in self._traces(channel, probe):
                end = project([(plane, x/extent, y/extent)])[0][0]
                arrow(p, origin, end, ink, 2.6 if channel == 2 else 1.7, style)
        p.restore()
        if 2 in selected and v["vectors"] != 1:
            p.setPen(stroke(MAGNETIC, 1.5, Qt.DashLine))
            p.drawLine(graph.topLeft()+QPointF(7, 9), graph.topLeft()+QPointF(26, 9))
            label(p, "ηH", graph.left()+31, graph.top()+13, MAGNETIC)
        self.rail = QRectF(11, self.height()-28, self.width()-22, 28)

    def _propagation(self, p, graph, selected, probe, extent):
        v = self.params
        wave = vector_light.electric_channels(v, ZS, v["time"])
        left, right = graph.left() + 40, graph.right() - 31
        # Wider drawings have larger perspective offsets, so reserve room at each end.
        height = graph.height() / len(selected)
        size = min(height * .37 / extent, 47. / extent)
        for row, channel in enumerate(selected):
            top = graph.top() + row * height
            center = top + height * .52
            name, color = CHANNELS[channel]
            if channel == 2 and v["vectors"] == 2:
                name, color = "ηH", MAGNETIC
            label(p, name, graph.left() + 2, center + 4, color)
            if row:
                p.setPen(stroke("#28262e"))
                p.drawLine(QPointF(graph.left(), top), QPointF(graph.right(), top))

            def project(z, x=0., y=0.):
                return QPointF(left + (right-left)*z/2 - .57*size*x,
                               center + size*(.37*x - .89*y))

            p.setPen(stroke(AXIS))
            p.drawLine(project(0), project(2))
            if row == 0:
                label(p, "+z", right+6, center+3, MUTED, 10)
            for z in (0, .5, 1, 1.5, 2):
                pos = project(z)
                p.drawLine(pos - QPointF(0, 2), pos + QPointF(0, 2))
            for (x, y), ink, style, width in self._traces(channel, wave):
                points = [project(z, a, b) for z, a, b in zip(ZS, x, y)]
                polyline(p, points, ink, width, style)
                for i in range(8, len(ZS), 16):
                    arrow(p, project(ZS[i]), points[i], ink, .9, style)
            here = project(v["probe"])
            p.setPen(stroke("#a29aa9", .9, Qt.DotLine))
            p.drawLine(QPointF(here.x(), top+4), QPointF(here.x(), top+height-4))
            for (x, y), ink, style, width in self._traces(channel, probe):
                arrow(p, here, project(v["probe"], x, y), ink, 2., style)
            if channel == 2 and v["vectors"] != 1:
                label(p, "ηH ┄", right-18, top+12, MAGNETIC, 10)
        self.rail = QRectF(left, graph.top(), right-left, self.height()-graph.top())

    def _front(self, p, graph, selected, probe, extent):
        v = self.params
        waves = vector_light.electric_channels(v, v["probe"], PERIOD)
        flip = -1 if v["observe"] else 1
        side = graph.width() / len(selected)
        radius = max(9., min((side-28)*.42, (graph.height()-48)*.46))
        cy = graph.center().y() - 3
        for i, channel in enumerate(selected):
            x0 = graph.left()+i*side
            cx = x0 + side*.5
            if i:
                p.setPen(stroke("#2e2a33"))
                p.drawLine(QPointF(x0, graph.top()+7), QPointF(x0, graph.bottom()-3))
            name, color = CHANNELS[channel]
            if channel == 2 and v["vectors"] == 2:
                name, color = "ηH", MAGNETIC
            label(p, name, x0 + 5, graph.top()+13, color)
            if channel == 2 and v["vectors"] != 1 and v["vectors"] != 2:
                label(p, "ηH ┄", x0 + 65, graph.top()+13, MAGNETIC, 10)
            origin = QPointF(cx, cy)

            def project(x, y):
                return QPointF(cx + flip*radius*x/extent, cy - radius*y/extent)

            p.setPen(stroke("#302f37", .9, Qt.DotLine))
            p.drawEllipse(origin, radius, radius)
            p.setPen(stroke(AXIS))
            p.drawLine(QPointF(cx-radius-3, cy), QPointF(cx+radius+3, cy))
            p.drawLine(QPointF(cx, cy-radius-3), QPointF(cx, cy+radius+3))
            label(p, "x", cx+flip*(radius+6)-3, cy+4, MUTED, 9)
            label(p, "y", cx+4, cy-radius-2, MUTED, 9)
            for (x, y), ink, style, width in self._traces(channel, waves):
                polyline(p, [project(a, b) for a, b in zip(x, y)], ink, width, style)
            for (x, y), ink, style, width in self._traces(channel, probe):
                end = project(x, y)
                arrow(p, origin, end, ink, 2.5, style)
                p.setPen(stroke(ink, 1.))
                p.setBrush(QColor(ink))
                p.drawEllipse(end, 2.3, 2.3)
                p.setBrush(Qt.NoBrush)
            x, y = probe[channel]
            if channel == 2 and v["vectors"] == 2:
                x, y = -y, x
            p.setFont(ui_font(10))
            p.setPen(QColor(MUTED))
            p.drawText(QRectF(x0, graph.bottom()-17, side, 16), Qt.AlignCenter,
                       f"({component(x)}, {component(y)}) V/m")
        self.rail = QRectF(11, self.height()-30, self.width()-22, 30)

    def _probe_bar(self, p):
        v = self.params
        if not any(b.isEnabled() and b.isChecked() for b in self.buttons):
            self.rail = QRectF(11, self.height()-30, self.width()-22, 30)
        base = self.height()-20
        left, right = self.rail.left(), self.rail.right()
        p.setPen(stroke("#655c72", 1.3))
        p.drawLine(QPointF(left, base), QPointF(right, base))
        chosen = left + (right-left)*v["probe"]/2
        p.setPen(stroke("#c5a5fa", 1))
        p.setBrush(QColor("#c5a5fa"))
        p.drawEllipse(QPointF(chosen, base), 3.5, 3.5)
        p.setBrush(Qt.NoBrush)
        view = ("迎着光看" if not v["observe"] else "顺着光看") if self.view.currentData() == "front" else "传播 +z"
        label(p, f"探针 {v['probe']:.2f} λ  ·  t = {v['time']:.2f} T  ·  {view}",
              left, self.height()-4, MUTED, 10)
        if v["vectors"] == 0 and self.buttons[2].isChecked() and self.width() > 385:
            ex, ey = vector_light.electric_channels(v, v["probe"], v["time"])[2]
            flux = (ex**2 + ey**2) * v["index"]/vector_light.Z0 * 1000
            readout = f"能流  {flux:.2f} mW/m²"
            p.setFont(ui_font(10))
            x = max(left, right - p.fontMetrics().horizontalAdvance(readout))
            label(p, readout, x, self.height()-4, "#dccac0", 10)


def vector_bench(s, v, r):
    z = np.linspace(0, 2, 85)
    x = -2.25 + 2.25*z
    electric = vector_light.electric_channels(v, z, v["time"])
    s.part("laser", -3.18, "相干平面波")
    s.beam(-2.98, -2.26, radius=.038)
    waves = []
    if v["vectors"] != 2:
        waves.extend((a, b, CHANNELS[i][1]) for i, (a, b) in enumerate(electric))
    if v["vectors"] != 1:
        a, b = electric[2]
        waves.append((-b, a, MAGNETIC))
    for a, b, color in waves:
        line = np.column_stack((x, .54*a, 1.25+.54*b))
        s.path(line, color, width=2)
        for i in range(0, len(z), 7):
            s.path([(x[i], 0, 1.25), line[i]], color, width=1)
    probe = -2.25 + 2.25*v["probe"]
    s.part("marker", (probe, -.7, .32), "场探针", radius=.07, tone="#ced8e4")
    s.scene["handles"] = [("probe", (probe, -.7, .32), (2.25, 0, 0))]
    s.screen(2.85, r.panels[0], "积分探测器", width=.8, height=.8)
    return "拖动探针取样。青色、紫色、金色分别表示第一束、第二束与合成电场。"


SCENES = {"vectorlight": vector_bench}
