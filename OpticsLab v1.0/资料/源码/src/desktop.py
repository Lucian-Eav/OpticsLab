import json
import sys
from pathlib import Path

from PyQt5.QtCore import (
    QElapsedTimer,
    QSize,
    QStandardPaths,
    Qt,
    QTimer,
)
from PyQt5.QtWidgets import (
    QApplication,
    QAbstractSpinBox,
    QButtonGroup,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSlider,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from . import VERSION
from .experiments import THEMES
from .views.bench import BenchView
from .views.bench_scenes import wavelength_colour
from .views.camera import IMAGE_PLANES, CameraView
from .views.icons import icon
from .views.home import HomePage
from .views.lesson import LessonPage
from .views.plots import CurveView, FieldView
from .views.style import STYLE, apply_palette

SCAN_KEYS = {
    "wave": "phase", "material": "freq", "rayleigh": "w",
    "interface": "angle", "film": "d", "double": "d", "michelson": "move",
    "newton": "gap", "fp": "gap", "fresnel": "z", "grating": "count",
    "airy": "s", "abbe": "cut", "waveplate": "axis", "crystal": "theta",
    "slab": "d", "coupler": "k", "ring": "f",
}


def label(text="", name="", wrap=False):
    w = QLabel(text)
    w.setTextFormat(Qt.PlainText)
    w.setObjectName(name)
    w.setWordWrap(wrap)
    return w


def button(text, name, action):
    w = QPushButton(text)
    w.setObjectName(name)
    w.setCursor(Qt.PointingHandCursor)
    w.clicked.connect(action)
    return w


class ViewStack(QStackedWidget):
    """Fit the active instrument and avoid reserving space for hidden plots."""

    def minimumSizeHint(self):
        w = self.currentWidget()
        return w.minimumSizeHint().expandedTo(w.minimumSize()) if w else super().minimumSizeHint()

    def sizeHint(self):
        w = self.currentWidget()
        return w.sizeHint() if w else super().sizeHint()


def layout(widget, vertical=True, pad=0, spacing=8):
    box = QVBoxLayout(widget) if vertical else QHBoxLayout(widget)
    box.setContentsMargins(pad, pad, pad, pad)
    box.setSpacing(spacing)
    return box


def card(name="card", pad=15):
    w = QFrame()
    w.setObjectName(name)
    return w, layout(w, pad=pad)


def rule(name="rule"):
    w = QFrame()
    w.setObjectName(name)
    w.setFixedHeight(1)
    return w


class Parameter(QWidget):
    def __init__(self, knob, value, changed):
        super().__init__()
        col = layout(self, spacing=4)
        row = QHBoxLayout()
        row.addWidget(label(knob.label, "param"))
        row.addStretch()
        col.addLayout(row)
        if knob.choices:
            self.input = QComboBox()
            self.input.addItems(knob.choices)
            self.input.setCurrentIndex(int(value))
            self.input.setAccessibleName(knob.label)
            self.input.currentIndexChanged.connect(changed)
            col.addWidget(self.input)
            return
        spin = QDoubleSpinBox()
        spin.setButtonSymbols(QAbstractSpinBox.NoButtons)
        spin.setDecimals(knob.decimals)
        spin.setRange(knob.low, knob.high)
        spin.setSingleStep(knob.step)
        spin.setKeyboardTracking(False)
        spin.setSuffix(" " + knob.unit if knob.unit else "")
        spin.setAccessibleName(knob.label)
        spin.setValue(value)
        spin.setMinimumWidth(88)
        row.addWidget(spin)
        slider = QSlider(Qt.Horizontal)
        slider.setAccessibleName(knob.label)
        slider.setRange(0, round((knob.high - knob.low) / knob.step))
        slider.setValue(round((value - knob.low) / knob.step))
        slider.setMinimumHeight(18)
        col.addWidget(slider)
        self.input = spin
        self.slider = slider

        def set_value(val):
            slider.blockSignals(True)
            slider.setValue(round((val - knob.low) / knob.step))
            slider.blockSignals(False)
            changed(val)

        spin.valueChanged.connect(set_value)
        slider.valueChanged.connect(
            lambda tick: spin.setValue(knob.low + tick * knob.step)
        )


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"OpticsLab v{VERSION} · 物理光学实验室")
        self.setWindowIcon(icon("brand", size=48))
        self.resize(1320, 850)
        self.setMinimumSize(890, 570)
        self.values = {}
        self.last = {}
        self.expanded = set()
        self.play_path = True
        self.ev = 0
        self.sensor_noise = True
        self.scan_timer = QTimer(self)
        self.scan_timer.setInterval(100)
        self.scan_timer.timeout.connect(self.advance_scan)
        self.scan_clock = QElapsedTimer()
        self.current = None
        self.screen_update = QTimer(self)
        self.screen_update.setSingleShot(True)
        self.screen_update.timeout.connect(self.render)
        central = QWidget()
        central.setObjectName("desk")
        self.setCentralWidget(central)
        cols = layout(central, False, spacing=0)
        rail = QWidget()
        rail.setObjectName("rail")
        rail.setFixedWidth(191)
        cols.addWidget(rail)
        sidebar = layout(rail, pad=15, spacing=6)
        sidebar.addSpacing(14)
        head = QHBoxLayout()
        mark = QLabel()
        mark.setPixmap(icon("brand", size=34).pixmap(34, 34))
        head.addWidget(mark)
        head.addWidget(label("OpticsLab", "brand"))
        head.addStretch()
        sidebar.addLayout(head)
        sidebar.addWidget(label("物理光学实验室   /   v" + VERSION, "brandSub"))
        sidebar.addSpacing(21)
        sidebar.addWidget(rule("railLine"))
        sidebar.addSpacing(13)
        self.nav_group = QButtonGroup(self)
        self.home_button = button("   实验室主页", "nav", self.show_home)
        self.home_button.setIcon(icon("home"))
        self.home_button.setIconSize(QSize(22, 22))
        self.home_button.setCheckable(True)
        self.home_button.setFixedHeight(42)
        self.nav_group.addButton(self.home_button)
        sidebar.addWidget(self.home_button)
        sidebar.addSpacing(8)
        sidebar.addWidget(label("实验主题", "railcap"))
        self.nav = []
        for theme in THEMES:
            b = button(
                "   " + theme.name, "nav", lambda checked, t=theme: self.select(t)
            )
            b.setIcon(icon(theme.key))
            b.setIconSize(QSize(22, 22))
            b.setCheckable(True)
            b.setFixedHeight(45)
            self.nav_group.addButton(b)
            self.nav.append(b)
            sidebar.addWidget(b)
        sidebar.addStretch()
        if self.notes_path().exists():
            sidebar.addWidget(rule("railLine"))
            b = button("   历史实验记录", "nav", self.notebook)
            b.setIcon(icon("notes"))
            b.setFixedHeight(42)
            sidebar.addWidget(b)
        self.desk = layout(None, pad=18, spacing=12)
        cols.addLayout(self.desk, 1)
        self.page = None
        self.lesson_page = None
        self.home_page = HomePage(self.select, self.open_feature)
        self.desk.addWidget(self.home_page)
        self.show_home()
        self.home_page.open_feature.setFocus()

    def show_home(self):
        self.dismiss_lesson()
        if self.page is not None:
            self.stop_scan()
            self.page.hide()
        self.home_button.setChecked(True)
        self.home_page.show()

    def open_feature(self, wavelength):
        theme = next(t for t in THEMES if t.key == "interference")
        experiment = next(e for e in theme.experiments if e.key == "newton")
        self.values[experiment.key] = dict(experiment.defaults(), w=wavelength)
        self.select(theme, experiment)

    def select(self, theme, experiment=None):
        if self.home_page.isVisible() and experiment is None and self.current is not None and self.theme == theme:
            self.home_page.hide()
            self.page.show()
            self.nav[THEMES.index(theme)].setChecked(True)
            return
        self.home_page.hide()
        self.screen_update.stop()
        self.scan_timer.stop()
        self.dismiss_lesson()
        self.theme = theme
        self.current = experiment or self.last.get(theme.key, theme.experiments[0])
        self.last[theme.key] = self.current
        self.params = self.values.setdefault(self.current.key, self.current.defaults())
        self.nav[THEMES.index(theme)].setChecked(True)
        if self.page is not None:
            self.desk.removeWidget(self.page)
            self.page.hide()
            self.page.deleteLater()
        self.page = QWidget()
        col = layout(self.page, spacing=9)
        self.desk.addWidget(self.page)
        col.addWidget(label("实验工作区   /   " + theme.name, "crumb"))
        header = QHBoxLayout()
        header.addWidget(label(self.current.name, "title"))
        header.addStretch()
        header.addWidget(label(theme.chapters, "accent"))
        col.addLayout(header)
        col.addWidget(label(self.current.description, "description", True))
        tabs = QHBoxLayout()
        tabs.setSpacing(7)
        for exp in theme.experiments:
            b = button(exp.name, "tab", lambda checked, e=exp: self.select(theme, e))
            b.setCheckable(True)
            b.setChecked(exp == self.current)
            tabs.addWidget(b)
        tabs.addStretch()
        col.addLayout(tabs)
        row = QHBoxLayout()
        row.setSpacing(12)
        col.addLayout(row, 1)
        observations, obs = card(pad=14)
        row.addWidget(observations, 3)
        screen_header = QHBoxLayout()
        self.view_group = QButtonGroup(self.page)
        self.view_buttons = {}
        self.has_camera = self.current.key in IMAGE_PLANES
        for key, title in (
            ("bench", "三维光学台"),
            ("camera", "观测相机"),
            ("analysis", "定量分析"),
        ):
            if key == "camera" and not self.has_camera:
                continue
            switch = button(
                title, "viewTab", lambda checked, mode=key: self.change_view(mode)
            )
            switch.setCheckable(True)
            self.view_group.addButton(switch)
            self.view_buttons[key] = switch
            screen_header.addWidget(switch)
        screen_header.addStretch()
        obs.addLayout(screen_header)
        self.view_stack = ViewStack()
        obs.addWidget(self.view_stack, 1)
        self.bench = BenchView()
        self.bench.setAccessibleName("三维光学台，拖动旋转，滚轮缩放")
        self.view_stack.addWidget(self.bench)
        if self.has_camera:
            self.camera = CameraView()
            self.view_stack.addWidget(self.camera)
        self.analysis = QScrollArea()
        self.analysis.setFrameShape(QFrame.NoFrame)
        self.analysis.setWidgetResizable(True)
        charts = QWidget()
        analysis_layout = layout(charts, spacing=4)
        self.field = FieldView()
        analysis_layout.addWidget(self.field, 5)
        self.graph_title = label("", "section")
        analysis_layout.addWidget(self.graph_title)
        self.graph = CurveView()
        analysis_layout.addWidget(self.graph, 3)
        self.analysis.setWidget(charts)
        self.view_stack.addWidget(self.analysis)
        self.bench_tools = QWidget()
        tools = layout(self.bench_tools, False)
        self.play_button = button("", "tool", self.toggle_path)
        tools.addWidget(self.play_button)
        tools.addWidget(button("复位视角", "tool", self.bench.reset_camera))
        tools.addStretch()
        tools.addWidget(label("拖动旋转  ·  滚轮缩放", "scale"))
        obs.addWidget(self.bench_tools)
        if self.has_camera:
            self.camera_tools = QWidget()
            camera_controls = layout(self.camera_tools, False)
            camera_controls.addWidget(label("曝光补偿", "muted"))
            self.exposure = QDoubleSpinBox()
            self.exposure.setRange(-4, 4)
            self.exposure.setSingleStep(0.5)
            self.exposure.setDecimals(1)
            self.exposure.setSuffix(" EV")
            self.exposure.setValue(self.ev)
            self.exposure.setAccessibleName("相对曝光补偿")
            self.exposure.valueChanged.connect(self.change_exposure)
            camera_controls.addWidget(self.exposure)
            self.noise_button = button("传感器噪声", "tool", self.toggle_noise)
            self.noise_button.setCheckable(True)
            self.noise_button.setChecked(self.sensor_noise)
            camera_controls.addWidget(self.noise_button)
            camera_controls.addStretch()
            self.clipping = label("", "status")
            camera_controls.addWidget(self.clipping)
            obs.addWidget(self.camera_tools)
        self.scale = label("", "scale", True)
        obs.addWidget(self.scale)
        obs.addWidget(rule())
        metrics = QHBoxLayout()
        self.metrics = []
        for i in range(3):
            m = QWidget()
            l = layout(m, pad=0, spacing=0)
            value = label("", "metricValue")
            name = label("", "metricLabel")
            l.addWidget(value)
            l.addWidget(name)
            metrics.addWidget(m, 1)
            self.metrics.append((m, value, name))
        obs.addLayout(metrics)
        aside, side = card(pad=13)
        aside.setMinimumWidth(242)
        aside.setMaximumWidth(326)
        row.addWidget(aside, 1)
        side.addWidget(label("实验参数", "section"))
        side.addWidget(rule())
        scroller = QScrollArea()
        scroller.setWidgetResizable(True)
        scroller.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        inner.setObjectName("parameterArea")
        controls = layout(inner, pad=2, spacing=9)
        self.controls = {}
        advanced = []
        for i, k in enumerate(self.current.knobs):
            if i == 4:
                more = button("", "more", lambda: self.toggle_advanced(advanced, more))
                controls.addWidget(more)
                self.more_button = more
            ctrl = Parameter(
                k, self.params[k.key], lambda value, key=k.key: self.adjust(key, value)
            )
            self.controls[k.key] = ctrl
            controls.addWidget(ctrl)
            if i >= 4:
                advanced.append(ctrl)
        if advanced:
            self.show_advanced(advanced, more)
        self.scan_knob = self.choose_scan()
        self.scan_button = button("", "tool", self.toggle_scan)
        self.scan_button.setAccessibleName("自动扫描" + self.scan_knob.label)
        self.scan_button.setText("扫描" + self.scan_knob.label)
        controls.addWidget(self.scan_button)
        controls.addStretch()
        scroller.setWidget(inner)
        side.addWidget(scroller, 1)
        self.lesson_button = button("现象讲解", "primary", self.open_lesson)
        side.addWidget(self.lesson_button)
        col.addWidget(label(self.current.source, "source", True))
        self.mode = "bench"
        self.result = None
        self.change_view("bench")
        self.render()

    def choose_scan(self):
        return next(
            (k for k in self.current.knobs if k.key == SCAN_KEYS.get(self.current.key)),
            next(k for k in self.current.knobs if not k.choices),
        )

    def toggle_scan(self):
        if self.scan_timer.isActive():
            self.stop_scan()
            return
        k = self.scan_knob
        self.scan_start = (self.params[k.key] - k.low) / (k.high - k.low)
        self.scan_clock.start()
        self.scan_timer.start()
        self.scan_button.setText("暂停扫描")

    def stop_scan(self):
        self.scan_timer.stop()
        self.scan_button.setText("扫描" + self.scan_knob.label)

    def advance_scan(self):
        k = self.scan_knob
        phase = (self.scan_start + self.scan_clock.elapsed() / 20000) % 2
        position = (1 - abs(1 - phase)) * (k.high - k.low)
        value = k.low + round(position / k.step) * k.step
        self.scan_updating = True
        try:
            self.controls[k.key].input.setValue(value)
        finally:
            self.scan_updating = False

    def change_view(self, mode):
        self.mode = mode
        self.view_buttons[mode].setChecked(True)
        widget = (
            self.bench
            if mode == "bench"
            else self.analysis if mode == "analysis" else self.camera
        )
        self.view_stack.setCurrentWidget(widget)
        self.view_stack.updateGeometry()
        self.bench_tools.setVisible(mode == "bench")
        if self.has_camera:
            self.camera_tools.setVisible(mode == "camera")
        self.update_path()
        if self.result is not None:
            self.update_view()

    def update_path(self):
        self.bench.set_playing(self.play_path and self.mode == "bench")
        self.play_button.setText("暂停光路动画" if self.play_path else "播放光路动画")

    def toggle_path(self):
        self.play_path = not self.play_path
        self.update_path()

    def change_exposure(self, value):
        self.ev = value
        self.update_view()

    def toggle_noise(self, enabled):
        self.sensor_noise = enabled
        self.update_view()

    def show_advanced(self, widgets, btn):
        state = self.current.key in self.expanded
        btn.setText("▾  收起更多参数" if state else "▸  更多参数")
        for w in widgets:
            w.setVisible(state)

    def toggle_advanced(self, widgets, btn):
        key = self.current.key
        if key in self.expanded:
            self.expanded.remove(key)
        else:
            self.expanded.add(key)
        self.show_advanced(widgets, btn)

    def adjust(self, key, value):
        if (
            self.scan_timer.isActive()
            and key == self.scan_knob.key
            and not getattr(self, "scan_updating", False)
        ):
            self.stop_scan()
        self.params[key] = value
        self.screen_update.start(15)

    def render(self):
        self.result = self.current.solve(self.params)
        self.bench_dirty = True
        self.update_view()
        res = self.result
        for i, (w, val, lbl) in enumerate(self.metrics):
            w.setVisible(i < len(res.readings))
            if i < len(res.readings):
                name, value = res.readings[i]
                lbl.setText(name)
                val.setText(value)

    def update_view(self):
        if self.mode == "analysis":
            self.field.update_data(self.result.panels)
            self.graph.update_data(self.result.trace)
            self.graph_title.setText(self.result.trace.title)
            self.scale.setText(self.result.scale)
            return
        if self.mode == "bench":
            if self.bench_dirty:
                self.bench.set_experiment(
                    self.current.key, dict(self.params), self.result
                )
                self.bench_dirty = False
            self.scale.setText(self.bench.scene.get("caption", ""))
            return
        panel = self.result.panels[IMAGE_PLANES[self.current.key]]
        # A monochrome sensor measures charge independently of display tint.
        # Use the same wavelength colour as the 3D source.
        hue = wavelength_colour(self.params.get("w"))
        clipped = self.camera.capture(panel, self.ev, self.sensor_noise, hue)
        self.clipping.setText(f"饱和像素 {clipped:.1f}%")
        rel = (
            "以当前图样峰值为参考"
            if self.current.key in ("fresnel", "abbe")
            else "以模型参考光强为基准"
        )
        tint = "使用示意色" if "w" not in self.params else "按光源颜色显示"
        self.scale.setText(f"模拟单色相机 · {rel}，{tint}。噪声开启时计入光子计数和读出起伏。")

    def open_lesson(self):
        if self.lesson_page is not None:
            return
        self.stop_scan()
        if self.screen_update.isActive():
            self.screen_update.stop()
            self.render()
        self.lesson_page = LessonPage(self.current, self.result.readings, self.back_to_experiment)
        self.page.hide()
        self.desk.addWidget(self.lesson_page)
        self.lesson_page.back.setFocus()

    def dismiss_lesson(self):
        if self.lesson_page is not None:
            self.desk.removeWidget(self.lesson_page)
            self.lesson_page.hide()
            self.lesson_page.deleteLater()
            self.lesson_page = None

    def back_to_experiment(self):
        self.dismiss_lesson()
        self.page.show()
        self.lesson_button.setFocus()

    def notes_path(self):
        path = Path(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation))
        return path / "observations.json"

    def read_notes(self):
        path = self.notes_path()
        if not path.exists():
            return []
        entries = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(entries, list) or not all(
            isinstance(n, dict)
            and isinstance(n.get("params"), dict)
            and all(isinstance(n.get(k), str) for k in ("id", "date", "name", "text"))
            for n in entries
        ):
            raise ValueError("记录格式无法识别")
        return entries

    def notebook(self):
        try:
            notes = self.read_notes()
        except (OSError, ValueError) as error:
            QMessageBox.warning(self, "无法读取实验记录", str(error))
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("实验记录")
        dialog.resize(590, 430)
        col = layout(dialog, pad=17)
        col.addWidget(label("实验记录", "section"))
        if not notes:
            col.addWidget(
                label(
                    "这台设备还没有保存过实验记录。",
                    "muted",
                    True,
                )
            )
            col.addStretch()
            col.addWidget(button("返回实验", "plain", dialog.accept))
        else:
            notes = notes[::-1]
            listing = QListWidget()
            col.addWidget(listing, 2)
            view = QPlainTextEdit()
            view.setReadOnly(True)
            col.addWidget(view, 1)
            for n in notes:
                listing.addItem(n["date"] + "   ·   " + n["name"])

            def lookup(n):
                return next(
                    ((t, e) for t in THEMES for e in t.experiments if e.key == n["id"]),
                    (None, None),
                )

            def detail(i):
                if i < 0:
                    return
                n = notes[i]
                _, e = lookup(n)
                parts = []
                for k in e.knobs if e else ():
                    val = n["params"].get(k.key, k.initial)
                    if isinstance(val, (float, int)) and k.low <= val <= k.high:
                        parts.append(
                            k.label
                            + " "
                            + (
                                k.choices[int(val)]
                                if k.choices
                                else f"{val:g} {k.unit}"
                            )
                        )
                view.setPlainText(
                    (n["text"] or "已保存参数。") + "\n\n" + "   ·   ".join(parts)
                )

            def restore():
                n = notes[listing.currentRow()]
                t, e = lookup(n)
                if e:
                    vals = e.defaults()
                    for k in e.knobs:
                        value = n["params"].get(k.key)
                        if isinstance(value, (float, int)) and k.low <= value <= k.high:
                            vals[k.key] = int(value) if k.choices else value
                    self.values[e.key] = vals
                    self.select(t, e)
                    dialog.accept()

            listing.currentRowChanged.connect(detail)
            listing.setCurrentRow(0)
            col.addWidget(button("使用这组参数继续实验", "primary", restore))
        dialog.exec_()


def make_app():
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    app.setApplicationName("OpticsLab")
    app.setApplicationVersion(VERSION)
    app.setStyle("Fusion")
    apply_palette(app)
    app.setStyleSheet(STYLE)
    return app


def main():
    app = make_app()
    window = Window()
    screen = app.primaryScreen().availableGeometry()
    window.resize(
        min(window.width(), screen.width()), min(window.height(), screen.height() - 40)
    )
    window.show()
    sys.exit(app.exec_())
