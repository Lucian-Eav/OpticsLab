import json
import sys
from pathlib import Path

from PyQt5.QtCore import (
    QEvent,
    QElapsedTimer,
    QSize,
    QStandardPaths,
    Qt,
    QTimer,
)
from PyQt5.QtGui import QFontMetrics, QPainter, QPalette
from PyQt5.QtWidgets import (
    QApplication,
    QAbstractSpinBox,
    QButtonGroup,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSlider,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from . import VERSION
from .experiments import THEMES
from .wave_catalog import WAVE_GROUPS, WAVE_PRESETS
from .interface_catalog import INTERFACE_GROUPS, INTERFACE_PRESETS, INTERFACE_SCAN, INTERFACE_VIEWS, INTERFACE_ENABLED
from . import interference_catalog, diffraction_catalog, polar_catalog, guide_catalog
from .experiments.surface_workshop import record_ring, acquire_whitescan
from .views.bench import BenchView
from .views.bench_scenes import wavelength_colour
from .views.camera import IMAGE_PLANES, CameraView, expose
from .views.mask_editor import MaskEditor
from .views.icons import icon
from .views.home import HomePage
from .views.axis_editor import AxisEditor
from .views.space_editor import SpaceEditor
from .views.axis_backends_dialog import show_backends
from .views.lesson import LessonPage
from .views.plots import CurveView, FieldView
from .views.topography import TopographyView
from .views.vector_light_view import VectorScope
from .views.cavity_volume import CavityVolume
from .views.style import STYLE, apply_palette

SCAN_KEYS = {
    **polar_catalog.SCAN_KEYS,
    **INTERFACE_SCAN,
    **interference_catalog.SCAN_KEYS,
    **diffraction_catalog.SCAN_KEYS,
    "wave": "phase", "material": "freq", "rayleigh": "w",
    "interface": "angle", "film": "d", "double": "d", "michelson": "move",
    "newton": "gap", "fp": "gap", "fresnel": "z", "grating": "count",
    "airy": "s", "abbe": "cut", "waveplate": "axis", "crystal": "theta",
    **guide_catalog.SCAN_KEYS,
    "beats": "time", "pulse": "time", "fdtd": "time", "standing": "time",
    "sphere": "time", "oscillator": "time", "dipole": "axis",
}
GROUPS = {"wave": WAVE_GROUPS, "interface": INTERFACE_GROUPS, "interference": interference_catalog.GROUPS,
          "diffraction": diffraction_catalog.GROUPS, "polarization": polar_catalog.GROUPS, "guide": guide_catalog.GROUPS}
PRESETS = WAVE_PRESETS | INTERFACE_PRESETS | interference_catalog.PRESETS | diffraction_catalog.PRESETS | polar_catalog.PRESETS | guide_catalog.PRESETS
DEFAULT_VIEWS = ({"fdtd": "analysis", "pulse": "analysis", "beats": "analysis"}
                 | INTERFACE_VIEWS | interference_catalog.VIEWS | diffraction_catalog.VIEWS | polar_catalog.VIEWS | guide_catalog.VIEWS)
ENABLED = INTERFACE_ENABLED | interference_catalog.ENABLED | diffraction_catalog.ENABLED | polar_catalog.ENABLED | guide_catalog.ENABLED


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


class MetricValue(QLabel):
    """Keep the full numerical reading visible when a measurement cell narrows."""

    def __init__(self):
        super().__init__()
        self.setObjectName("metricValue")
        self.setTextFormat(Qt.PlainText)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)

    def paintEvent(self, event):
        font = self.font()
        metrics = QFontMetrics(font)
        rect = self.contentsRect()
        if metrics.horizontalAdvance(self.text()) <= rect.width():
            return super().paintEvent(event)
        while metrics.horizontalAdvance(self.text()) > rect.width():
            size = font.pixelSize() if font.pixelSize() > 0 else metrics.height()
            if size <= 8:
                break
            font.setPixelSize(size - 1)
            metrics = QFontMetrics(font)
        painter = QPainter(self)
        painter.setFont(font)
        painter.setPen(self.palette().color(QPalette.WindowText))
        painter.drawText(rect, Qt.AlignLeft | Qt.AlignVCenter, self.text())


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


class ParameterScroll(QScrollArea):
    """Keep wheel gestures over parameter editors scrolling the instrument list."""

    def setWidget(self, widget):
        super().setWidget(widget)
        for kind in (QComboBox, QAbstractSpinBox, QSlider):
            for editor in widget.findChildren(kind):
                editor.setFocusPolicy(Qt.StrongFocus)
                editor.installEventFilter(self)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Wheel and isinstance(watched, (QComboBox, QAbstractSpinBox, QSlider)):
            QApplication.sendEvent(self.viewport(), event)
            return True
        return super().eventFilter(watched, event)


class Parameter(QWidget):
    def __init__(self, knob, value, changed, smooth_time=False):
        super().__init__()
        col = layout(self, spacing=4)
        row = QHBoxLayout()
        row.addWidget(label(knob.label, "param", wrap=True), 1)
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
        spin.setDecimals(max(2, knob.decimals) if smooth_time else knob.decimals)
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
        self.setWindowTitle("OpticsLab · 物理光学实验室")
        self.setWindowIcon(icon("brand", size=48))
        self.resize(1320, 850)
        self.setMinimumSize(890, 570)
        self.values = {}
        self.last = {}
        self.last_in_group = {}
        self.play_path = True
        self.ev = 0
        self.camera_exposures = {}
        self.sensor_noise = True
        self.ring_records = ()
        self.white_scan = None
        self.holograms = {}
        self.painted_mask = None
        self.polar_records = {}
        self.scan_timer = QTimer(self)
        self.scan_timer.setTimerType(Qt.PreciseTimer)
        self.scan_timer.setInterval(33)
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
        self.rail = rail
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
        sidebar.addSpacing(21)
        sidebar.addWidget(rule("railLine"))
        sidebar.addSpacing(13)
        self.nav_group = QButtonGroup(self)
        self.home_button = button("   返回自由光学台", "nav", self.show_home)
        self.home_button.setIcon(icon("home"))
        self.home_button.setIconSize(QSize(22, 22))
        self.home_button.setCheckable(True)
        self.home_button.setFixedHeight(42)
        self.nav_group.addButton(self.home_button)
        sidebar.addWidget(self.home_button)
        sidebar.addSpacing(8)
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
        self.active_workbench = "space"
        self.home_page = HomePage(self.select, self.show_home)
        self.desk.addWidget(self.home_page)
        self.axis_editor = AxisEditor(self.show_library, self.open_axis_backends, self.show_space)
        presets = self.axis_editor.preset_button.menu()
        presets.addSeparator()
        chapters = presets.addMenu("专题实验")
        for theme in THEMES:
            chapter = chapters.addMenu(theme.name)
            for experiment in theme.experiments:
                chapter.addAction(experiment.name, lambda checked=False, t=theme, e=experiment: self.select(t, e))
        self.desk.addWidget(self.axis_editor)
        self.space_editor = SpaceEditor(self.show_axis, self.show_library, self.select)
        self.desk.addWidget(self.space_editor)
        self.show_home()

    def open_axis_backends(self):
        show_backends(self, self.axis_editor.bench, self.axis_editor.camera_id)

    def closeEvent(self, event):
        if self.space_editor.may_close() and self.axis_editor._may_replace():
            super().closeEvent(event)
        else:
            event.ignore()

    def leave_experiment(self):
        self.dismiss_lesson()
        if self.page is not None:
            self.stop_scan()
            if self.screen_update.isActive():
                self.screen_update.stop()
                self.render()
            self.page.hide()
        self.home_button.setChecked(True)
        self.rail.hide()

    def show_home(self):
        self.leave_experiment()
        self.home_page.hide()
        self.axis_editor.setVisible(self.active_workbench == "axis")
        self.space_editor.setVisible(self.active_workbench == "space")

    def show_space(self):
        self.active_workbench = "space"
        self.show_home()

    def show_axis(self):
        self.active_workbench = "axis"
        self.show_home()

    def show_library(self):
        self.leave_experiment()
        self.space_editor.hide()
        self.axis_editor.hide()
        self.home_page.show()
        self.home_page.tiles[0].setFocus(Qt.OtherFocusReason)

    def select(self, theme, experiment=None):
        self.space_editor.hide()
        self.axis_editor.hide()
        self.rail.show()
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
        self.ev = self.camera_exposures.get(self.current.key, 2.0 if self.current.key == "window" else 0.0)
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
        tabs = QHBoxLayout()
        tabs.setSpacing(7)
        if theme.key in GROUPS:
            self.group_navigation(tabs, theme)
        else:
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
            ("volume", "三维腔模"),
            ("scope", "场演化"),
            ("bench", "三维光学台"),
            ("camera", "观测相机"),
            ("analysis", "定量分析"),
            ("surface", "重建表面"),
        ):
            if key == "volume" and self.current.key != "rect_cavity":
                continue
            if key == "bench" and self.current.key == "rect_cavity":
                continue
            if key == "scope" and self.current.key != "vectorlight":
                continue
            if key == "camera" and not self.has_camera:
                continue
            if key == "surface" and self.current.key != "whitescan":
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
        self.bench.parameterDragged.connect(self.drag_parameter)
        self.bench.setAccessibleName("三维光学台，拖动旋转，滚轮缩放")
        self.view_stack.addWidget(self.bench)
        if self.current.key == "rect_cavity":
            self.volume = CavityVolume()
            self.volume.sliceChanged.connect(lambda val: self.drag_parameter("slice", val))
            self.view_stack.addWidget(self.volume)
        if self.current.key == "vectorlight":
            self.scope = VectorScope()
            self.scope.parameterDragged.connect(self.drag_parameter)
            self.view_stack.addWidget(self.scope)
        if self.has_camera:
            self.camera = CameraView()
            self.camera.parameterPicked.connect(self.drag_parameter)
            self.camera.pointPicked.connect(self.pick_point)
            self.view_stack.addWidget(self.camera)
        self.analysis = QScrollArea()
        self.analysis.setFrameShape(QFrame.NoFrame)
        self.analysis.setWidgetResizable(True)
        charts = QWidget()
        analysis_layout = layout(charts, spacing=4)
        self.field = FieldView()
        self.field.parameterPicked.connect(self.drag_parameter)
        self.field.pointPicked.connect(self.pick_point)
        analysis_layout.addWidget(self.field, 5)
        self.graph_title = label("", "section")
        analysis_layout.addWidget(self.graph_title)
        self.graph = CurveView()
        self.graph.parameterPicked.connect(self.drag_parameter)
        analysis_layout.addWidget(self.graph, 3)
        self.analysis.setWidget(charts)
        self.view_stack.addWidget(self.analysis)
        if self.current.key == "whitescan":
            self.surface = TopographyView()
            self.view_stack.addWidget(self.surface)
        self.bench_tools = QWidget()
        tools = layout(self.bench_tools, False)
        self.play_button = button("", "tool", self.toggle_path)
        tools.addWidget(self.play_button)
        tools.addWidget(button("复位视角", "tool", self.bench.reset_camera))
        tools.addStretch()
        self.bench_hint = label("", "scale", True)
        tools.addWidget(self.bench_hint)
        obs.addWidget(self.bench_tools)
        if self.current.key == "vectorlight":
            self.clock_tools = QWidget()
            clock_row = layout(self.clock_tools, False)
            self.clock_button = button("播放时间演化", "tool", self.toggle_scan)
            self.step_button = button("前进 ¼ 周期", "tool", self.step_vector_time)
            clock_row.addWidget(self.clock_button)
            clock_row.addWidget(self.step_button)
            clock_row.addStretch()
            obs.addWidget(self.clock_tools)
        if self.has_camera:
            self.clipping = label("", "status")
            obs.addWidget(self.clipping)
        self.scale = label("", "scale", True)
        obs.addWidget(self.scale)
        obs.addWidget(rule())
        metrics = QGridLayout()
        metrics.setVerticalSpacing(4)
        metrics.setHorizontalSpacing(9)
        self.metrics = []
        self.metric_layout = metrics
        self.metric_shape = None
        obs.addLayout(metrics)
        aside, side = card(pad=13)
        aside.setMinimumWidth(242)
        aside.setMaximumWidth(326)
        row.addWidget(aside, 1)
        side.addWidget(label("实验参数", "section"))
        scroller = ParameterScroll()
        scroller.setAccessibleName("实验参数")
        scroller.setWidgetResizable(True)
        scroller.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        inner.setObjectName("parameterArea")
        controls = layout(inner, pad=2, spacing=9)
        self.controls = {}
        self.polar_action_hint = None
        action_lab = polar_catalog.ACTION_LABS.get(self.current.key)
        if action_lab:
            for title, action_id in action_lab.ACTIONS[self.current.key]:
                controls.addWidget(button(title, "tool", lambda _, a=action_id: self.record_polar_action(a)))
            self.polar_action_hint = label("", "status", True)
            controls.addWidget(self.polar_action_hint)
        if self.current.key == "hologram":
            self.record_hologram_button = button("记录当前底片", "tool", self.record_hologram)
            controls.addWidget(self.record_hologram_button)
        if self.current.key == "aperturefield":
            controls.addWidget(button("绘制孔径…", "tool", self.edit_aperture))
        if self.current.key == "whitescan":
            self.acquire_button = button("采集轴向序列并重建", "tool", self.acquire_surface)
            controls.addWidget(self.acquire_button)
        if self.current.key in PRESETS:
            preset = QComboBox()
            preset.setAccessibleName("实验配置")
            preset.addItem("选择一组实验条件…")
            for title, _ in PRESETS[self.current.key]:
                preset.addItem(title)
            preset.activated[int].connect(self.load_preset)
            controls.addWidget(preset)
        if self.current.key == "cavity_decay":
            controls.addWidget(button("关断光源", "tool", lambda: self.start_cavity_run("cavity_decay")))
        if self.current.key == "dual_cavity":
            controls.addWidget(button("向腔 1 注入短脉冲", "tool", lambda: self.start_cavity_run("dual_cavity")))
        if self.current.key == "wedge":
            self.record_button = button("记录此级暗环", "tool", self.record_diameter)
            self.clear_button = button("清除环径记录", "tool", self.clear_diameters)
            self.record_hint = label("", "status", True)
            for w in (self.record_button, self.clear_button, self.record_hint):
                controls.addWidget(w)
        for k in self.current.knobs:
            ctrl = Parameter(
                k, self.params[k.key], lambda value, key=k.key: self.adjust(key, value),
                smooth_time=k.key == "time" and self.current.key != "fdtd",
            )
            self.controls[k.key] = ctrl
            controls.addWidget(ctrl)
        if self.has_camera:
            self.camera_tools = QWidget()
            camera_controls = layout(self.camera_tools, spacing=5)
            camera_controls.addWidget(rule())
            exposure_row = QHBoxLayout()
            exposure_row.addWidget(label("曝光补偿", "param"), 1)
            self.exposure = QDoubleSpinBox()
            self.exposure.setRange(-4, 4)
            self.exposure.setSingleStep(0.5)
            self.exposure.setDecimals(1)
            self.exposure.setSuffix(" EV")
            self.exposure.setValue(self.ev)
            self.exposure.setAccessibleName("相对曝光补偿")
            self.exposure.valueChanged.connect(self.change_exposure)
            exposure_row.addWidget(self.exposure)
            camera_controls.addLayout(exposure_row)
            self.noise_button = button("传感器噪声", "tool", self.toggle_noise)
            self.noise_button.setCheckable(True)
            self.noise_button.setChecked(self.sensor_noise)
            camera_controls.addWidget(self.noise_button)
            controls.addWidget(self.camera_tools)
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
        self.result = None
        self.change_view(DEFAULT_VIEWS.get(self.current.key, "bench"))
        self.sync_controls()
        self.render()

    def group_navigation(self, tabs, theme):
        by_key = {e.key: e for e in theme.experiments}
        for name, keys in GROUPS[theme.key]:
            group = (theme.key, name)
            active = self.current.key in keys
            if active:
                self.last_in_group[group] = self.current.key
                current_keys = keys
            switch = button(name, "tab", lambda _, g=group, first=keys[0]:
                            self.select(theme, by_key[self.last_in_group.get(g, first)]))
            switch.setCheckable(True)
            switch.setChecked(active)
            tabs.addWidget(switch)
        picker = QComboBox()
        picker.setAccessibleName("选择本组实验")
        for key in current_keys:
            picker.addItem(by_key[key].name, key)
        picker.setCurrentIndex(current_keys.index(self.current.key))
        picker.activated[int].connect(lambda i: self.select(theme, by_key[picker.itemData(i)]))
        tabs.addWidget(picker)

    def load_preset(self, index):
        if index < 1:
            return
        _, changes = PRESETS[self.current.key][index - 1]
        self.stop_scan()
        for knob in self.current.knobs:
            value = changes.get(knob.key, knob.initial)
            control = self.controls[knob.key].input
            if knob.choices:
                control.setCurrentIndex(int(value))
            else:
                control.setValue(value)
        self.screen_update.stop()
        self.render()

    def choose_scan(self):
        key = SCAN_KEYS.get(self.current.key)
        if callable(key):
            key = key(self.params)
        if self.current.key == "ftir":
            key = "gap" if self.params["mode"] else "probe"
        return next(
            (k for k in self.current.knobs if k.key == key),
            next(k for k in self.current.knobs if not k.choices),
        )

    def start_cavity_run(self, key):
        if self.current.key != key:
            return
        self.stop_scan()
        self.controls["mode"].input.setCurrentIndex(1)
        self.controls["time"].input.setValue(0)
        self.screen_update.stop()
        self.render()
        self.toggle_scan()

    def toggle_scan(self):
        if self.scan_timer.isActive():
            self.stop_scan()
            return
        k = self.scan_knob
        self.scan_start = (self.params[k.key] - k.low) / (k.high - k.low)
        if k.key == "time" and self.scan_start >= 1:
            self.scan_start = 0
        self.scan_clock.start()
        self.scan_timer.start()
        self.scan_button.setText("暂停扫描")
        self.update_path()

    def stop_scan(self):
        self.scan_timer.stop()
        self.scan_button.setText("扫描" + self.scan_knob.label)
        self.update_path()

    def advance_scan(self):
        k = self.scan_knob
        interval = 4500 if self.current.key == "vectorlight" else 20000
        elapsed = self.scan_start + self.scan_clock.elapsed() / interval
        if k.key == "time":
            # Play physical time forwards. A finite wave-packet run ends at its last sample.
            if self.current.key in ("fdtd", "cavity_decay", "dual_cavity") and elapsed >= 1:
                self.stop_scan()
                position = k.high - k.low
            else:
                position = (elapsed % 1) * (k.high - k.low)
        else:
            position = (1 - abs(1 - elapsed % 2)) * (k.high - k.low)
        if k.key == "time" and self.current.key != "fdtd":
            value = k.low + position
        else:
            value = k.low + round(position / k.step) * k.step
        self.scan_updating = True
        try:
            self.controls[k.key].input.setValue(value)
        finally:
            self.scan_updating = False

    def change_view(self, mode):
        self.mode = mode
        self.view_buttons[mode].setChecked(True)
        widget = getattr(self, mode)
        self.view_stack.setCurrentWidget(widget)
        self.view_stack.updateGeometry()
        self.bench_tools.setVisible(mode == "bench")
        if self.current.key == "vectorlight":
            self.clock_tools.setVisible(mode == "scope")
        self.scan_button.setVisible(mode not in ("scope","surface") and (mode != "bench" or self.scan_knob.key != "time"))
        if self.has_camera:
            self.camera_tools.setVisible(mode == "camera")
            self.clipping.setVisible(mode == "camera")
        self.update_path()
        if self.result is not None:
            self.update_view()

    def update_path(self):
        physical_time = self.scan_knob.key == "time"
        self.bench.set_playing(self.play_path and self.mode == "bench" and not physical_time)
        if physical_time:
            self.play_button.setText("暂停时间演化" if self.scan_timer.isActive() else "播放时间演化")
            if self.current.key == "vectorlight":
                self.clock_button.setText(self.play_button.text())
        else:
            self.play_button.setText("暂停光路动画" if self.play_path else "播放光路动画")

    def toggle_path(self):
        if self.scan_knob.key == "time":
            self.toggle_scan()
            return
        self.play_path = not self.play_path
        self.update_path()

    def change_exposure(self, value):
        self.ev = value
        self.camera_exposures[self.current.key] = value
        self.update_view()

    def toggle_noise(self, enabled):
        self.sensor_noise = enabled
        self.update_view()

    def adjust(self, key, value):
        if (
            self.scan_timer.isActive()
            and key == self.scan_knob.key
            and not getattr(self, "scan_updating", False)
        ):
            self.stop_scan()
        if self.current.key == "wedge" and key in ("mode", "sample", "w") and self.params[key] != value:
            self.ring_records = ()
            self.record_hint.clear()
        if self.current.key == "whitescan" and key in ("sample", "band") and self.params[key] != value:
            self.white_scan = None
            if self.mode == "surface":
                self.change_view("camera")
        lab = polar_catalog.ACTION_LABS.get(self.current.key)
        if lab and key in lab.RESET_KEYS[self.current.key] and self.params[key] != value:
            self.polar_records.pop(self.current.key, None)
        self.params[key] = value
        self.sync_controls()
        if self.current.key == "hologram" and key == "stage":
            # Avoid briefly displaying a frame from the previous observation mode.
            self.result = None
            self.change_view("analysis" if int(value) == 1 else "camera")
        if not self.screen_update.isActive():
            self.screen_update.start(0 if getattr(self, "scan_updating", False) else 12)

    def sync_controls(self):
        key, v = self.current.key, self.params
        if self.polar_action_hint is not None:
            state = self.polar_records.get(key) or {}
            feedback = state.get("note") or state.get("message") or ""
            self.polar_action_hint.setText(feedback)
            self.polar_action_hint.setVisible(bool(feedback))
        new_scan_knob = self.choose_scan()
        if self.scan_knob != new_scan_knob:
            self.scan_knob = new_scan_knob
            self.stop_scan()
            self.scan_button.setAccessibleName("自动扫描" + new_scan_knob.label)
        active = ENABLED[key](v) if key in ENABLED else {}
        if key == "hologram":
            self.record_hologram_button.setVisible(v["stage"] == 0)
            name = ("A", "B")[int(v["slot"])]
            self.record_hologram_button.setText(
                ("重新曝光底片 " if int(v["slot"]) in self.holograms else "记录到底片 ") + name)
        if key == "whitescan":
            self.view_buttons["surface"].setEnabled(self.white_scan is not None)
        if key == "wedge":
            self.record_button.setVisible(int(v["mode"]) == 2)
            self.clear_button.setVisible(int(v["mode"]) == 2 and bool(self.ring_records))
            self.record_hint.setVisible(int(v["mode"]) == 2 and bool(self.record_hint.text()))
        if key == "pulse":
            active = {"gvd": v["medium"] == 1}
        elif key == "fdtd":
            active = {k: v["layers"] > 0 for k in ("layer_x", "material", "n1", "d1")}
            active.update({k: v["layers"] == 2 for k in ("n2", "d2")})
        elif key == "dipole":
            active = {"axis": v["mode"] == 0}
        for param, enabled in active.items():
            self.controls[param].setEnabled(enabled)
        scan_enabled = self.controls[self.scan_knob.key].isEnabled()
        if not scan_enabled and self.scan_timer.isActive():
            self.stop_scan()
        self.scan_button.setEnabled(scan_enabled)

    def drag_parameter(self, key, raw):
        if self.current.key == "rect_cavity" and key == "rect_peak":
            self.controls["mode"].input.setCurrentIndex(guide_catalog.peak_mode(self.params, raw))
            return
        knob = next(k for k in self.current.knobs if k.key == key)
        value = knob.low + round((raw - knob.low) / knob.step) * knob.step
        self.controls[key].input.setValue(min(knob.high, max(knob.low, value)))

    def pick_point(self, xkey, x, ykey, y):
        # Both updates happen in the same event; the single-shot timer solves once.
        self.drag_parameter(xkey, x)
        self.drag_parameter(ykey, y)

    def record_diameter(self):
        try:
            self.ring_records = record_ring(self.params, self.ring_records)
            self.record_hint.setText(f"已记录 {len(self.ring_records)} 个级次")
        except ValueError as error:
            self.record_hint.setText(str(error))
        self.sync_controls()
        self.screen_update.stop()
        self.render()

    def clear_diameters(self):
        self.ring_records = ()
        self.record_hint.clear()
        self.sync_controls()
        self.render()

    def acquire_surface(self):
        self.stop_scan()
        self.screen_update.stop()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.white_scan = acquire_whitescan(self.params)
        finally:
            QApplication.restoreOverrideCursor()
        self.sync_controls()
        self.render()
        self.change_view("surface")

    def edit_aperture(self):
        from .experiments.propagation_studio import default_paint_mask

        self.stop_scan()
        original = default_paint_mask() if self.painted_mask is None else self.painted_mask
        editor = MaskEditor(original, self)
        if editor.exec_() == QDialog.Accepted:
            self.painted_mask = editor.canvas.mask.copy()
            shape = self.controls["shape"].input
            shape.setCurrentIndex(shape.findText("自由绘制"))
            self.screen_update.stop()
            self.render()
        editor.deleteLater()

    def record_hologram(self):
        from .experiments import holography

        self.stop_scan()
        self.screen_update.stop()
        pixels = expose(holography.live(self.params), self.ev, self.sensor_noise)
        self.holograms[int(self.params["slot"])] = holography.record(self.params, pixels)
        self.sync_controls()
        self.render()

    def step_vector_time(self):
        self.stop_scan()
        self.controls["time"].input.setValue((self.params["time"] + .25) % 1.)
        self.screen_update.stop()
        self.render()

    def record_polar_action(self, action):
        self.stop_scan()
        self.screen_update.stop()
        key = self.current.key
        lab = polar_catalog.ACTION_LABS[key]
        self.polar_records[key] = lab.act(key, action, self.params, self.polar_records.get(key))
        self.sync_controls()
        self.render()

    def render(self):
        inputs = self.params
        if self.current.key in polar_catalog.ACTION_LABS:
            inputs = self.params | {"_state":self.polar_records.get(self.current.key)}
        elif self.current.key == "wedge":
            inputs = self.params | {"_rings": self.ring_records}
        elif self.current.key == "whitescan":
            inputs = self.params | {"_white_scan": self.white_scan}
        elif self.current.key == "hologram":
            inputs = self.params | {"_shot": self.holograms.get(int(self.params["slot"]))}
        elif self.current.key == "aperturefield" and self.painted_mask is not None:
            inputs = self.params | {"_mask": self.painted_mask}
        self.result = self.current.solve(inputs)
        self.bench_dirty = True
        self.update_view()
        res = self.result
        count = len(res.readings)
        while len(self.metrics) < count:
            item = QWidget()
            stack = layout(item, spacing=0)
            value = MetricValue()
            name = label("", "metricLabel", True)
            stack.addWidget(value)
            stack.addWidget(name)
            self.metrics.append((item, value, name))
        cols = 2 if count > 3 else min(3, count)
        if self.metric_shape != (count, cols):
            for i, (item, _, _) in enumerate(self.metrics):
                self.metric_layout.removeWidget(item)
                if i < count:
                    self.metric_layout.addWidget(item, i // cols, i % cols)
            for col in range(max(cols, self.metric_layout.columnCount())):
                self.metric_layout.setColumnStretch(col, int(col < cols))
            self.metric_shape = count, cols
        for i, (w, val, lbl) in enumerate(self.metrics):
            w.setVisible(i < len(res.readings))
            if i < len(res.readings):
                name, value = res.readings[i]
                lbl.setText(name)
                val.setText(value)

    def update_view(self):
        if self.mode == "volume":
            self.volume.set_mode(self.params)
            self.scale.setText("拖动腔体旋转 · 滚轮缩放 · 拖动底部标尺移动剖面 · 双击复位")
            return
        if self.mode == "scope":
            self.scope.set_fields(self.params)
            self.scale.setText("拖动上图探针选位置　·　下图显示该截面的端点轨迹")
            return
        if self.mode == "surface":
            self.surface.set_panel(next((p for p in self.result.panels if p.palette == "height"), None))
            self.scale.setText("拖动旋转 · 双击复位　｜　到观测相机移动 A、B，比较两点高度。")
            return
        if self.mode == "analysis":
            panels = self.result.panels
            if self.current.key == "vectorlight":
                panels = panels[1:]
            if self.current.key == "hologram" and self.params["stage"] == 1 and len(panels) == 3:
                panels = panels[1:]
            self.field.update_data(panels)
            self.graph.update_data(self.result.trace)
            self.graph_title.setText(self.result.trace.title)
            can_sample = self.result.trace.pick_x or any(p.pick_x for p in self.result.panels)
            self.scale.setText(("点击图中取样　·　" if can_sample else "") + self.result.scale)
            return
        if self.mode == "bench":
            if self.bench_dirty:
                setup = dict(self.params)
                if self.current.key in polar_catalog.ACTION_LABS:
                    setup["_state"] = self.polar_records.get(self.current.key)
                if self.current.key == "hologram" and setup["stage"]:
                    shot = self.holograms.get(int(setup["slot"]))
                    setup["_empty"] = shot is None
                    if shot is not None:
                        setup.update(w=shot.wavelength, angle=shot.angle,
                                     shutter=shot.shutter, sample=shot.sample)
                self.bench.set_experiment(self.current.key, setup, self.result)
                self.bench_dirty = False
            self.scale.setText(self.bench.scene.get("caption", ""))
            self.bench_hint.setText("拖动部件调节 · 拖动空处旋转" if self.bench.scene.get("handles")
                                    else "拖动旋转  ·  滚轮缩放")
            return
        panel = self.result.panels[IMAGE_PLANES[self.current.key]]
        # A monochrome sensor measures charge independently of display tint.
        # Use the same wavelength colour as the 3D source.
        wavelength = self.params.get("w", polar_catalog.FIXED_NM.get(self.current.key))
        if self.current.key == "michelsonlab" and self.params["source"] == 2:
            wavelength = 589.3
        stored = False
        if self.current.key == "hologram" and self.params["stage"]:
            shot = self.holograms.get(int(self.params["slot"]))
            stored = shot is None or self.params["stage"] == 1
            if shot:
                wavelength = shot.wavelength
        hue = wavelength_colour(wavelength)
        self.camera_tools.setVisible(not stored)
        self.clipping.setVisible(not stored)
        clipped = self.camera.capture(panel, self.ev, self.sensor_noise, hue, stored)
        self.clipping.setText(f"饱和像素 {clipped:.1f}%")
        if self.current.key == "slab":
            self.scale.setText("端面相机 · 横向强度 |E|² · 平板沿另一方向均匀")
            return
        if self.current.key == "hologram":
            self.scale.setText("底片保留曝光时的像素读数。"
                               if self.params["stage"] == 1 and shot is not None else self.result.scale)
            return
        if panel.palette == "rgb":
            self.scale.setText(("点击图像取样　·　" if panel.pick_x else "") + "彩色相机  ·  相对曝光")
            return
        rel = (
            "以当前图样峰值为参考"
            if self.current.key in ("fresnel", "abbe")
            else "以模型参考光强为基准"
        )
        tint = "示意色" if "w" not in self.params else "光源色"
        if panel.pick_y and self.current.key == "whitescan":
            self.scale.setText("点击相机画面放置探针 " + ("B" if self.params["active"] else "A"))
        else:
            self.scale.setText(("点击图像取样　·　" if panel.pick_x else "") + f"{rel}  ·  {tint}")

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
                    guide_catalog.restore_legacy_settings(e.key, n["params"], vals)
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
