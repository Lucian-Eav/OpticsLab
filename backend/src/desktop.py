import json
import sys
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import QShortcut, QLineEdit, QListWidgetItem
from .catalog_index import search_experiments
from .param_hints import hint_for
from pathlib import Path

from PyQt5.QtCore import (
    QEvent,
    QElapsedTimer,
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
    QMenu,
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
from .desktop_shortcut import create_desktop_shortcut, offer_shortcut
from PyQt5.QtCore import QSettings
from .views.brand import BrandMark, app_icon, identity_preview
from .experiments import THEMES
from .wave_catalog import WAVE_GROUPS, WAVE_PRESETS
from .interface_catalog import INTERFACE_GROUPS, INTERFACE_PRESETS, INTERFACE_SCAN, INTERFACE_VIEWS, INTERFACE_ENABLED
from . import interference_catalog, diffraction_catalog, polar_catalog, guide_catalog
from .experiment_session import ExperimentSession
from .views.webgl_bench import create_bench_view
from .views.bench_scenes import wavelength_colour
from .views.camera import IMAGE_PLANES, CameraView, expose
from .views.mask_editor import MaskEditor
from .views.icons import icon
from .views.home import HomePage
from .views.transitions import fade_in, stop_fade
from .views.axis_editor import AxisEditor
from .views.space_editor import SpaceEditor
from .views.applied_optics import AppliedOpticsPage
from .views.workbench_chrome import BenchSplit, inspector_width, shell_styles, tool_row
from .views.lesson import LessonPage
from .views.plots import CurveView, FieldView
from .views.topography import TopographyView
from .views.vector_light_view import VectorScope
from .views.readout_strip import ReadoutStrip
from .views.workbench_navigator import WorkbenchNavigator
from .catalog_index import CATALOG
from .views.cavity_volume import CavityVolume
from .views.style import STYLE, apply_palette
from .views.style import TOKENS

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


class QuickSearchDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle('快速查找'); self.resize(510, 400)
        box = QVBoxLayout(self); self.search = QLineEdit(); self.search.setPlaceholderText('输入现象、题名或领域')
        self.results = QListWidget(); box.addWidget(self.search); box.addWidget(self.results)
        self.empty = QLabel('没有匹配的实验'); box.addWidget(self.empty)
        self.search.textChanged.connect(self.filter); self.results.itemActivated.connect(self.open_result)
        self.results.itemClicked.connect(self.open_result)
        self.search.returnPressed.connect(lambda: self.open_result(self.results.currentItem()))
        self.filter('')

    def filter(self, query):
        self.results.clear()
        for ti, ei, _, exp, _ in search_experiments(THEMES, query):
            item = QListWidgetItem(exp.name, self.results); item.setData(Qt.UserRole, (ti, ei)); item.setData(Qt.UserRole+1, exp.key)
        self.empty.setVisible(bool(query.strip()) and not self.results.count()); self.results.setCurrentRow(0)

    def open_result(self, item):
        if item and self.isVisible():
            ti, ei = item.data(Qt.UserRole); self.accept(); self.parent().select(THEMES[ti], THEMES[ti].experiments[ei])


class Parameter(QWidget):
    def __init__(self, knob, value, changed, smooth_time=False, hint=''):
        super().__init__()
        col = layout(self, spacing=4)
        heading = QWidget(); heading.setToolTip(hint); self.setToolTip(hint)
        row = layout(heading, False); name = label(knob.label, 'paramLabel', wrap=True)
        name.setToolTip(hint); row.addWidget(name, 1); col.addWidget(heading)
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


def _session_property(name):
    @property
    def field(window):
        return getattr(window.session, name)

    @field.setter
    def field(window, value):
        setattr(window.session, name, value)

    return field


class Window(QMainWindow):
    values = _session_property('values')
    last = _session_property('last')
    ev = _session_property('ev')
    camera_exposures = _session_property('camera_exposures')
    sensor_noise = _session_property('sensor_noise')
    ring_records = _session_property('ring_records')
    white_scan = _session_property('white_scan')
    holograms = _session_property('holograms')
    painted_mask = _session_property('painted_mask')
    polar_records = _session_property('polar_records')
    theme = _session_property('theme')
    current = _session_property('current')
    params = _session_property('params')
    result = _session_property('result')

    def __init__(self):
        super().__init__()
        self.setWindowIcon(app_icon())
        self.resize(1320, 850)
        self.setMinimumSize(890, 570)
        self.session = ExperimentSession()
        self.workbench_mode = 'explore'
        self.navigator_open = True
        self.analysis_panel_open = True
        self.play_path = True
        self.scan_timer = QTimer(self)
        self.scan_timer.setTimerType(Qt.PreciseTimer)
        self.scan_timer.setInterval(16)
        self.scan_timer.timeout.connect(self.advance_scan)
        self.scan_clock = QElapsedTimer()
        self.vector_playback_rate = 1.0
        self.screen_update = QTimer(self)
        self.screen_update.setSingleShot(True)
        self.screen_update.timeout.connect(self.render)
        central = QWidget()
        central.setObjectName("desk")
        self.setCentralWidget(central)
        shell = layout(central, spacing=0)
        mast = QWidget()
        mast.setObjectName('appMast')
        sections = QHBoxLayout(mast)
        sections.setContentsMargins(10, 3, 12, 3)
        sections.setSpacing(5)
        sections.addWidget(BrandMark(40, 40)); sections.addSpacing(12)
        self.hub_group = QButtonGroup(self); self.hub_buttons = {}
        self.workspaces = ViewStack()
        self.physical_page = QWidget()
        self.workspaces.addWidget(self.physical_page)
        for title, action in [('实验中心', self.show_library), ('自由光路', self.show_free_optics), ('数据与分析', self.show_analysis_hub), ('学习与实验指南', self.show_guide_hub), ('项目与实验管理', self.show_projects_hub)]:
            entry = button(title, 'mastNav', action)
            entry.setCheckable(True)
            self.hub_group.addButton(entry); self.hub_buttons[title] = entry
            sections.addWidget(entry)
        sections.addStretch()
        self.assistant_button = button('AI 助手', 'assistantEntry', lambda: self.space_editor.open_assistant())
        self.assistant_button.setToolTip('向本地 AI 提问；搭建与调参方案应用到三维自由光学台')
        self.assistant_button.setStyleSheet(f'QPushButton#assistantEntry {{background:{TOKENS["surface_2"]};color:{TOKENS["brand_hover"]};border:1px solid {TOKENS["border_subtle"]};border-radius:6px;padding:3px 10px;}} QPushButton#assistantEntry:hover, QPushButton#assistantEntry:focus {{background:{TOKENS["brand_soft"]};border-color:{TOKENS["brand_primary"]};}}')
        sections.addWidget(self.assistant_button)
        self.updates = None
        if sys.platform == 'win32':
            from .views.updates import Updates
            app_menu = QPushButton('更多'); app_menu.setAccessibleName('应用菜单')
            menu = QMenu(app_menu)
            self.updates = Updates(self, menu)
            menu.addSeparator()
            menu.addAction('创建或更新桌面快捷方式', self.make_desktop_shortcut)
            menu.addAction('关于 OpticsLab', self.show_identity)
            app_menu.setMenu(menu); sections.addWidget(app_menu)
        shell.addWidget(mast)
        shell.addWidget(rule())
        self.subbar = QWidget(); sub = layout(self.subbar, False)
        self.subbuttons = {}
        for key, title, action in [('space','三维自由光学台',self.show_space), ('axis','二维同轴台',self.show_axis), ('ray','二维几何光学台',lambda:self.show_applied_tool('ray')), ('abcd','近轴成像分析 (ABCD)',lambda:self.show_applied_tool('abcd')), ('zemax','外部镜头分析 (ZOS)',lambda:self.show_applied_tool('zemax')), ('analysis','返回当前专题定量分析',self.resume_analysis)]:
            b = button(title, 'tab', action); b.setCheckable(True); sub.addWidget(b); self.subbuttons[key] = b
        sub.addStretch(); shell.addWidget(self.subbar)
        shell.addWidget(self.workspaces, 1)
        workspace = layout(self.physical_page, spacing=0)
        self.theme_bar, themes = tool_row()
        self.theme_bar.setObjectName("classicThemes")
        self.theme_bar.setStyleSheet(shell_styles("classicThemes"))
        self.experiment_title = QPushButton();self.experiment_title.setAccessibleName('切换经典实验')
        self.experiment_title.setObjectName('experimentTitle')
        catalogue=QMenu(self.experiment_title)
        for theme in THEMES:
            chapter=catalogue.addMenu(theme.name)
            by_key={e.key:e for e in theme.experiments}
            for name,keys in GROUPS.get(theme.key,((theme.name,tuple(by_key)),)):
                group=chapter.addMenu(name)
                for key in keys:
                    exp=by_key[key];group.addAction(exp.name,lambda checked=False,t=theme,e=exp:self.select(t,e))
        self.experiment_title.setMenu(catalogue);themes.addWidget(self.experiment_title)
        self.domain_badge = label('', 'domainBadge')
        self.domain_badge.setObjectName('domainBadge')
        themes.addWidget(self.domain_badge)
        self.nav_toggle = QPushButton('侧栏'); self.nav_toggle.setCheckable(True); self.nav_toggle.setChecked(True)
        self.nav_toggle.toggled.connect(self._toggle_navigator)
        themes.addWidget(self.nav_toggle)
        self.guided_toggle = QPushButton('引导'); self.guided_toggle.setCheckable(True)
        self.guided_toggle.toggled.connect(self._toggle_guided)
        themes.addWidget(self.guided_toggle)
        self.analysis_toggle = QPushButton('底部分析'); self.analysis_toggle.setCheckable(True); self.analysis_toggle.setChecked(True)
        self.analysis_toggle.toggled.connect(self._toggle_analysis)
        themes.addWidget(self.analysis_toggle)
        themes.addStretch()
        self.classic_tools = themes
        self.view_tabs = None
        if self.notes_path().exists():
            themes.addWidget(button("历史实验记录", "tab", self.notebook))
        workspace.addWidget(self.theme_bar)
        self.desk = layout(None, spacing=0)
        workspace.addLayout(self.desk, 1)
        self.page = None
        self.lesson_page = None
        self.active_workbench = "space"
        def open_current_lesson():
            if self.current is None:
                return False
            self.home_page.hide()
            self.page.show()
            self.theme_bar.show()
            self.open_lesson()
            return True

        self.home_page = HomePage(self.select, routes={
            'open_space': self.show_space,
            'open_axis': self.show_axis,
            'open_ray': lambda: self.show_applied_tool('ray'),
            'open_abcd': lambda: self.show_applied_tool('abcd'),
            'open_external_lens': lambda: self.show_applied_tool('zemax'),
            'open_history': self.notebook,
            'has_history': lambda: self.notes_path().exists(),
            'open_current_lesson': open_current_lesson,
        })
        self.desk.addWidget(self.home_page)
        self.axis_editor = AxisEditor(self.show_library, open_space=self.show_space)
        presets = self.axis_editor.preset_button.menu()
        presets.addSeparator()
        chapters = presets.addMenu("专题实验")
        for theme in THEMES:
            chapter = chapters.addMenu(theme.name)
            for experiment in theme.experiments:
                chapter.addAction(experiment.name, lambda checked=False, t=theme, e=experiment: self.select(t, e))
        self.desk.addWidget(self.axis_editor)
        self.space_editor = SpaceEditor(open_experiment=self.select, assistant_host=self)
        self.desk.addWidget(self.space_editor)
        self.applied_tools = QWidget(self); self.applied_tools.hide()
        self.applied_page = AppliedOpticsPage(self.axis_editor.snapshot, self.applied_tools)
        self.workspaces.addWidget(self.applied_page)
        self.analysis_tool = 'abcd'
        self.quick_search = QuickSearchDialog(self)
        self.search_shortcut = QShortcut(QKeySequence('Ctrl+K'), self)
        self.search_shortcut.activated.connect(self.open_quick_search)
        self.show_library()

    def show_identity(self):
        dialog = QDialog(self)
        dialog.setWindowTitle('关于 OpticsLab')
        box = QVBoxLayout(dialog)
        box.addWidget(identity_preview())
        dialog.exec_()

    def first_launch_shortcut(self):
        def ask():
            dialog = QMessageBox(self)
            dialog.setWindowTitle('欢迎使用 OpticsLab')
            dialog.setText('在桌面创建 OpticsLab 快捷方式？')
            dialog.setInformativeText('以后也可以在「更多」中创建或更新。')
            dialog.setIconPixmap(app_icon().pixmap(62, 50))
            create = dialog.addButton('创建快捷方式', QMessageBox.AcceptRole)
            skip = dialog.addButton('跳过', QMessageBox.RejectRole)
            dialog.setDefaultButton(skip)
            dialog.setEscapeButton(skip)
            dialog.exec_()
            return dialog.clickedButton() is create
        try:
            offer_shortcut(QSettings('OpticsLab', 'FirstRun'), ask, create_desktop_shortcut)
        except OSError as exc:
            QMessageBox.warning(self, '桌面快捷方式未创建', str(exc))

    def make_desktop_shortcut(self):
        try:
            link = create_desktop_shortcut()
        except OSError as exc:
            QMessageBox.warning(self, '桌面快捷方式', str(exc))
        else:
            QMessageBox.information(self, '桌面快捷方式', f'桌面快捷方式已就绪：\n{link}')

    def open_quick_search(self):
        self.quick_search.search.clear(); self.quick_search.open(); self.quick_search.search.setFocus()
        return self.quick_search

    def _navigate(self, hub, tool=None, applied=False):
        self.active_hub = hub; self.hub_buttons[hub].setChecked(True)
        self.setWindowTitle('OpticsLab · ' + hub)
        self.workspaces.setCurrentIndex(int(applied)); self.subbar.setVisible(tool is not None)
        keys = ('space','axis','ray') if hub == '自由光路' else ('abcd','zemax','analysis')
        for key, b in self.subbuttons.items():
            b.setVisible(key in keys and (key != 'analysis' or self.current is not None)); b.setChecked(key == tool)
        if applied and self.space_editor.assistant_dialog: self.space_editor.assistant_dialog.hide()

    def show_free_optics(self):
        if self.active_workbench == 'ray': self.show_applied_tool('ray')
        else: self.show_home()

    def show_analysis_hub(self):
        self.show_applied_tool(self.analysis_tool)

    def _resume_classic(self):
        self.space_editor.hide(); self.axis_editor.hide(); self.home_page.hide(); self.theme_bar.show()
        if self.lesson_page is None: self.page.show(); self.view_tabs.show()

    def resume_analysis(self):
        self.dismiss_lesson(); self._navigate('数据与分析', 'analysis'); self._resume_classic(); self.change_view('analysis')

    def show_guide_hub(self):
        if self.current is None:
            self.show_library(); QMessageBox.information(self,'学习与实验指南','请先在实验中心选择一个专题。'); return
        self._navigate('学习与实验指南'); self._resume_classic(); self.open_lesson()

    def show_projects_hub(self):
        dialog = QDialog(self); dialog.setWindowTitle('项目与实验管理'); box = QVBoxLayout(dialog)
        def go(action):
            dialog.accept(); action()
        box.addWidget(button('历史实验记录 · observations.json', 'tab', lambda:go(self.notebook)))
        for key, editor, dirty, action in [('space', self.space_editor, self.space_editor._dirty, self.show_space), ('axis', self.axis_editor, self.axis_editor._dirty, self.show_axis), ('ray', self.applied_page.ray_bench, self.applied_page.ray_bench.dirty, lambda:self.show_applied_tool('ray'))]:
            title = self.subbuttons[key].text() + (' · 有未保存更改' if dirty else ' · 无未保存更改')
            box.addWidget(button(title, 'tab', lambda _, fn=action:go(fn)))
        dialog.exec_(); self.hub_buttons[self.active_hub].setChecked(True)

    def closeEvent(self, event):
        if ((not self.updates or self.updates.can_close()) and self.space_editor.may_close() and self.axis_editor._may_replace()
                and self.applied_page.ray_bench.may_close() and (not self.updates or self.updates.on_accepted_close())):
            for w in (self.home_page, self.home_page.domains_panel, self.home_page.experiments_panel,
                      self.space_editor, self.axis_editor, self.page, self.lesson_page,
                      self.applied_page.pages.currentWidget()):
                stop_fade(w)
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
        self.theme_bar.hide()

    def show_home(self):
        self.leave_experiment()
        self._navigate('自由光路', self.active_workbench)
        self.home_page.hide()
        self.axis_editor.setVisible(self.active_workbench == "axis")
        self.space_editor.setVisible(self.active_workbench == "space")
        fade_in(self.space_editor if self.active_workbench == 'space' else self.axis_editor, 210)

    def show_space(self):
        self.active_workbench = "space"
        self.show_home()

    def show_axis(self):
        self.active_workbench = "axis"
        self.show_home()

    def show_applied_tool(self, tool_key):
        index = self.applied_page.tools.findData(tool_key)
        if index < 0:
            return False
        if self.scan_timer.isActive(): self.stop_scan()
        if tool_key == 'ray': self.active_workbench = tool_key
        else: self.analysis_tool = tool_key
        self._navigate('自由光路' if tool_key == 'ray' else '数据与分析', tool_key, True)
        self.applied_page.tools.setCurrentIndex(index)
        fade_in(self.applied_page.pages.currentWidget(), 210)
        return True

    def show_library(self):
        self.leave_experiment()
        self._navigate('实验中心'); self.home_page.show_domains()
        self.space_editor.hide()
        self.axis_editor.hide()
        self.home_page.show()
        self.home_page.domain_buttons[next(iter(self.home_page.domain_buttons))].setFocus(Qt.OtherFocusReason)
        fade_in(self.home_page, 210)

    def select(self, theme, experiment=None):
        self.space_editor.hide()
        self.axis_editor.hide()
        self._navigate('实验中心')
        self.theme_bar.show()
        if self.home_page.isVisible() and experiment is None and self.current is not None and self.theme == theme:
            self.home_page.hide()
            self.page.show()
            self.view_tabs.show()
            fade_in(self.page, 210)
            return
        self.home_page.hide()
        self.screen_update.stop()
        self.scan_timer.stop()
        self.dismiss_lesson()
        self.session.select(theme, experiment)
        self.experiment_title.setText(self.current.name)
        domain = CATALOG[self.current.key].domain
        self.domain_badge.setText(domain)
        self.domain_badge.setToolTip(domain)
        self.experiment_title.setToolTip(f'{theme.name} · 切换实验')
        if self.page is not None:
            stop_fade(self.page)
            self.desk.removeWidget(self.page)
            self.page.hide()
            self.page.deleteLater()
        self.page = QWidget()
        self.page.setObjectName("classicBench")
        self.page.setStyleSheet(shell_styles("classicBench"))
        col = layout(self.page, spacing=0)
        self.desk.addWidget(self.page)
        body_row = QHBoxLayout()
        body_row.setContentsMargins(0, 0, 0, 0)
        body_row.setSpacing(0)
        col.addLayout(body_row, 1)
        self.navigator = WorkbenchNavigator(
            on_select=self.select, on_back_center=self.show_library,
            on_open_lesson=self.open_lesson, on_mode_changed=self._on_workbench_mode_changed,
        )
        self.navigator.set_experiment(theme, self.current, self.workbench_mode)
        body_row.addWidget(self.navigator)
        self.navigator.setVisible(self.navigator_open)
        row = BenchSplit(Qt.Horizontal, inspector_width, '左右拖动，调整参数栏宽度')
        body_row.addWidget(row, 1)
        self.guided_toggle.blockSignals(True)
        self.guided_toggle.setChecked(self.workbench_mode == 'guided')
        self.guided_toggle.blockSignals(False)
        observations, obs = card("classicCanvas", pad=3)
        obs.setSpacing(2)
        row.addWidget(observations)
        if self.view_tabs is not None:
            self.classic_tools.removeWidget(self.view_tabs)
            self.view_tabs.hide()
            self.view_tabs.deleteLater()
        self.view_tabs = QWidget()
        self.classic_tools.addWidget(self.view_tabs)
        screen_header = layout(self.view_tabs, False, spacing=4)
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
            switch.setStyleSheet(f'QPushButton {{background:transparent;border:1px solid {TOKENS["brand_border"]};padding:2px 7px;}} QPushButton:checked {{background:{TOKENS["brand_soft"]};border-color:{TOKENS["brand_primary"]};}} QPushButton:hover {{border-color:{TOKENS["brand_hover"]};}}')
            self.view_group.addButton(switch)
            self.view_buttons[key] = switch
            screen_header.addWidget(switch)
        self.view_stack = ViewStack()
        self.stage_split = BenchSplit(Qt.Vertical, lambda span: .33*span, '上下拖动，调整结果图高度')
        obs.addWidget(self.stage_split, 1)
        self.stage_split.addWidget(self.view_stack)
        self.result_plots = QWidget()
        preview = layout(self.result_plots, False, spacing=4)
        self.preview_field = FieldView(); self.preview_field.setMinimumHeight(128)
        self.preview_graph = CurveView(); self.preview_graph.setMinimumHeight(128)
        for plot in (self.preview_field, self.preview_graph):
            plot.setAttribute(Qt.WA_TransparentForMouseEvents)
            preview.addWidget(plot, 1)
        self.stage_split.addWidget(self.result_plots)
        self.bench = create_bench_view()
        self.bench.parameterDragged.connect(self.drag_parameter)
        self.bench.setAccessibleName("三维光学台，拖动旋转，滚轮缩放")
        self.view_stack.addWidget(self.bench)
        if self.current.key == "rect_cavity":
            self.volume = CavityVolume(external_slice=True)
            self.volume.sliceChanged.connect(lambda val: self.drag_parameter("slice", val))
            self.view_stack.addWidget(self.volume)
        if self.current.key == "vectorlight":
            self.scope = VectorScope(external_probe=True)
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
        self.bench_hint = label("", "scale", True)
        self.bench_hint.setParent(self.bench_tools);self.bench_hint.hide()
        if self.current.key == "vectorlight":
            self.clock_tools = QWidget()
            transport = layout(self.clock_tools, spacing=4)
            clock_row = QHBoxLayout();transport.addLayout(clock_row)
            self.clock_button = button("播放", "tool", self.toggle_scan)
            self.step_button = button("¼ 周期", "tool", self.step_vector_time)
            self.step_button.setToolTip('前进 ¼ 周期');self.step_button.setAccessibleName('前进 ¼ 周期')
            clock_row.addWidget(self.clock_button)
            clock_row.addWidget(self.step_button)
            self.playback_speed = QComboBox()
            self.playback_speed.setAccessibleName("偏振动画播放速度")
            self.playback_speed.setToolTip("改变动画播放速度；时间读数仍以光学周期 T 计。")
            for rate in (0.25, 0.5, 1.0, 2.0):
                self.playback_speed.addItem(f"{rate:g}×", rate)
            self.playback_speed.setCurrentIndex(self.playback_speed.findData(self.vector_playback_rate))
            self.playback_speed.currentIndexChanged.connect(self.set_vector_speed)
            clock_row.addWidget(self.playback_speed)
            clock_row = QHBoxLayout();transport.addLayout(clock_row)
            clock_row.addWidget(label('探针 z/λ','scale'))
            self.probe_slider=QSlider(Qt.Horizontal);self.probe_slider.setRange(0,200)
            self.probe_slider.setAccessibleName('光场探针位置');clock_row.addWidget(self.probe_slider,1)
            self.probe_slider.valueChanged.connect(lambda tick:self.drag_parameter('probe',tick/100))
            self.sample_time=label('','scale');clock_row.addWidget(self.sample_time)
        if self.has_camera:
            self.clipping = label("", "status")
            obs.addWidget(self.clipping)
        self.scale = label("", "scale", True)
        if self.current.key == "vectorlight":
            self.scope.hintChanged.connect(self.refresh_scope_hint)
        self.scale.setParent(self.page);self.scale.hide()
        self.readouts=ReadoutStrip();obs.addWidget(self.readouts)
        aside, side = card("classicInspector", pad=10)
        aside.setMinimumWidth(235)
        row.addWidget(aside)
        side.addWidget(label("实验参数", "section"))
        scroller = ParameterScroll()
        scroller.setAccessibleName("实验参数")
        scroller.setWidgetResizable(True)
        scroller.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        inner.setObjectName("parameterArea")
        controls = layout(inner, pad=2, spacing=9)
        controls.addWidget(self.bench_tools)
        if self.current.key == 'vectorlight':
            controls.addWidget(self.scope.toolbar)
            controls.addWidget(self.scope.view)
            controls.addWidget(self.clock_tools)
        self.controls = {}
        self.polar_action_hint = None
        acquisition_keys = set(polar_catalog.ACTION_LABS) | {
            'hologram', 'aperturefield', 'whitescan', 'wedge', 'cavity_decay', 'dual_cavity',
        }
        self.acquisition_section = None
        self.inspector_acquisition_card = None
        if self.current.key in acquisition_keys:
            self.acquisition_section = QWidget()
            action_controls = layout(self.acquisition_section, spacing=6)
            action_controls.addWidget(label('采集与标定', 'inspectorGroup'))
            self.inspector_acquisition_card = QFrame()
            self.inspector_acquisition_card.setObjectName("acquisitionCard")
            card_layout = QVBoxLayout(self.inspector_acquisition_card)
            card_layout.setContentsMargins(8, 6, 8, 6)
            card_layout.setSpacing(2)
            self.inspector_acquisition_title = QLabel()
            self.inspector_acquisition_title.setObjectName("acquisitionTitle")
            self.inspector_acquisition_detail = QLabel()
            self.inspector_acquisition_detail.setObjectName("acquisitionDetail")
            self.inspector_acquisition_detail.setWordWrap(True)
            card_layout.addWidget(self.inspector_acquisition_title)
            card_layout.addWidget(self.inspector_acquisition_detail)
            action_controls.addWidget(self.inspector_acquisition_card)
            controls.addWidget(self.acquisition_section)
        action_lab = polar_catalog.ACTION_LABS.get(self.current.key)
        if action_lab:
            for title, action_id in action_lab.ACTIONS[self.current.key]:
                action_controls.addWidget(button(title, "tool", lambda _, a=action_id: self.record_polar_action(a)))
            self.polar_action_hint = label("", "status", True)
            action_controls.addWidget(self.polar_action_hint)
        if self.current.key == "hologram":
            self.record_hologram_button = button("记录当前底片", "tool", self.record_hologram)
            action_controls.addWidget(self.record_hologram_button)
        if self.current.key == "aperturefield":
            action_controls.addWidget(button("绘制孔径…", "tool", self.edit_aperture))
        if self.current.key == "whitescan":
            self.acquire_button = button("采集轴向序列并重建", "tool", self.acquire_surface)
            action_controls.addWidget(self.acquire_button)
        if self.current.key in PRESETS:
            controls.addWidget(label('实验预设', 'inspectorGroup'))
            preset = QComboBox()
            preset.setAccessibleName("实验配置")
            preset.addItem("选择一组实验条件…")
            for title, _ in PRESETS[self.current.key]:
                preset.addItem(title)
            preset.activated[int].connect(self.load_preset)
            controls.addWidget(preset)
        if self.current.key == "cavity_decay":
            action_controls.addWidget(button("关断光源", "tool", lambda: self.start_cavity_run("cavity_decay")))
        if self.current.key == "dual_cavity":
            action_controls.addWidget(button("向腔 1 注入短脉冲", "tool", lambda: self.start_cavity_run("dual_cavity")))
        if self.current.key == "wedge":
            self.record_button = button("记录此级暗环", "tool", self.record_diameter)
            self.clear_button = button("清除环径记录", "tool", self.clear_diameters)
            self.record_hint = label("", "status", True)
            for w in (self.record_button, self.clear_button, self.record_hint):
                action_controls.addWidget(w)
        controls.addWidget(label('物理参数', 'inspectorGroup'))
        for k in self.current.knobs:
            ctrl = Parameter(
                k, self.params[k.key], lambda value, key=k.key: self.adjust(key, value),
                smooth_time=k.key == "time" and self.current.key != "fdtd",
                hint=hint_for(self.current.key, k),
            )
            self.controls[k.key] = ctrl
            controls.addWidget(ctrl)
        self.camera_scan_heading = label('相机与扫描', 'inspectorGroup')
        controls.addWidget(self.camera_scan_heading)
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
        self.change_view({'vectorlight':'scope', 'rect_cavity':'volume'}.get(self.current.key, 'bench'))
        self.sync_controls()
        self.render()
        fade_in(self.page, 210)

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
        return self.session.choose_scan_knob(SCAN_KEYS)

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

    def set_vector_speed(self, index):
        if self.scan_timer.isActive():
            self.scan_start = self.params["time"]
            self.scan_clock.restart()
        self.vector_playback_rate = self.playback_speed.itemData(index)

    def advance_scan(self):
        k = self.scan_knob
        interval = 4500 / self.vector_playback_rate if self.current.key == "vectorlight" else 20000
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
        visible_analysis = self.analysis_panel_open and mode in ('bench', 'scope', 'volume', 'surface')
        self.result_plots.setVisible(visible_analysis)
        self.analysis_toggle.setEnabled(mode in ('bench', 'scope', 'volume', 'surface'))
        self.analysis_toggle.setToolTip('当前视图没有底部分析面板' if not self.analysis_toggle.isEnabled() else '')
        self.stage_split.rebalance()
        if self.current.key == "vectorlight":
            self.scope.toolbar.setVisible(mode == 'scope');self.scope.view.setVisible(mode == 'scope')
            self.clock_tools.setVisible(mode == "scope")
        self.scan_button.setVisible(mode not in ("scope","surface") and (mode != "bench" or self.scan_knob.key != "time"))
        if self.has_camera:
            self.camera_tools.setVisible(mode == "camera")
            self.clipping.setVisible(mode == "camera")
        self._sync_camera_scan_heading()
        self.update_path()
        if self.result is not None:
            self.update_view()

    def update_path(self):
        physical_time = self.scan_knob.key == "time"
        self.bench.set_playing(self.play_path and self.mode == "bench" and not physical_time)
        if physical_time:
            self.play_button.setText("暂停时间演化" if self.scan_timer.isActive() else "播放时间演化")
            if self.current.key == "vectorlight":
                self.clock_button.setText('暂停' if self.scan_timer.isActive() else '播放')
                self.clock_button.setAccessibleName(self.play_button.text())
        else:
            self.play_button.setText("暂停光路动画" if self.play_path else "播放光路动画")

    def toggle_path(self):
        if self.scan_knob.key == "time":
            self.toggle_scan()
            return
        self.play_path = not self.play_path
        self.update_path()

    def change_exposure(self, value):
        self.session.set_exposure(value)
        self.update_view()

    def toggle_noise(self, enabled):
        self.session.set_noise(enabled)
        self.update_view()

    def adjust(self, key, value):
        if (
            self.scan_timer.isActive()
            and key == self.scan_knob.key
            and not getattr(self, "scan_updating", False)
        ):
            self.stop_scan()
        outcome = self.session.adjust(key, value)
        if 'rings' in outcome.invalidated:
            self.record_hint.clear()
        if 'white_scan' in outcome.invalidated and self.mode == 'surface':
            self.change_view('camera')
        self.sync_controls()
        if outcome.next_view is not None:
            self.change_view(outcome.next_view)
        if not self.screen_update.isActive():
            self.screen_update.start(0 if getattr(self, "scan_updating", False) else 12)

    def sync_controls(self):
        key, v = self.current.key, self.params
        if self.polar_action_hint is not None:
            feedback = self.session.polar_feedback()
            self.polar_action_hint.setText(feedback)
            self.polar_action_hint.setVisible(bool(feedback))
        new_scan_knob = self.choose_scan()
        if self.scan_knob != new_scan_knob:
            self.scan_knob = new_scan_knob
            self.stop_scan()
            self.scan_button.setAccessibleName("自动扫描" + new_scan_knob.label)
        if key == "hologram":
            self.record_hologram_button.setVisible(v["stage"] == 0)
            name = ("A", "B")[int(v["slot"])]
            self.record_hologram_button.setText(
                ("重新曝光底片 " if int(v["slot"]) in self.holograms else "记录到底片 ") + name)
        if key == "whitescan":
            self.view_buttons["surface"].setEnabled(self.white_scan is not None)
        if key == "wedge":
            self.acquisition_section.setVisible(int(v['mode']) == 2)
            self.record_button.setVisible(int(v["mode"]) == 2)
            self.clear_button.setVisible(int(v["mode"]) == 2 and bool(self.ring_records))
            self.record_hint.setVisible(int(v["mode"]) == 2 and bool(self.record_hint.text()))
        elif key == 'compensator':
            self.acquisition_section.setVisible(bool(v['mode']))
        for param, enabled in self.session.enabled_controls(ENABLED).items():
            self.controls[param].setEnabled(enabled)
        scan_enabled = self.controls[self.scan_knob.key].isEnabled()
        if not scan_enabled and self.scan_timer.isActive():
            self.stop_scan()
        self.scan_button.setEnabled(scan_enabled)
        self._sync_acquisition_status()

    def _sync_camera_scan_heading(self):
        camera_visible = self.has_camera and not self.camera_tools.isHidden()
        self.camera_scan_heading.setVisible(camera_visible or not self.scan_button.isHidden())

    def _sync_acquisition_status(self):
        status = self.session.acquisition_status()
        card = getattr(self, 'inspector_acquisition_card', None)
        if card is not None:
            if status is None:
                card.hide()
            else:
                self.inspector_acquisition_title.setText(status[0])
                self.inspector_acquisition_detail.setText(status[1])
                card.show()
        navigator = getattr(self, 'navigator', None)
        if navigator is not None:
            navigator.update_acquisition(status)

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
            records = self.session.record_ring()
            self.record_hint.setText(f"已记录 {len(records)} 个级次")
        except ValueError as error:
            self.record_hint.setText(str(error))
        self.sync_controls()
        self.screen_update.stop()
        self.render()

    def clear_diameters(self):
        self.session.clear_rings()
        self.record_hint.clear()
        self.sync_controls()
        self.render()

    def acquire_surface(self):
        self.stop_scan()
        self.screen_update.stop()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.session.acquire_white_scan()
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
            self.session.set_painted_mask(editor.canvas.mask)
            shape = self.controls["shape"].input
            shape.setCurrentIndex(shape.findText("自由绘制"))
            self.sync_controls()
            self.screen_update.stop()
            self.render()
        editor.deleteLater()

    def record_hologram(self):
        self.stop_scan()
        self.screen_update.stop()
        self.session.record_hologram(expose)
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
        self.session.record_polar_action(action)
        self.sync_controls()
        self.render()

    def render(self):
        self.session.solve()
        self.bench_dirty = True
        self.update_view()

    def refresh_scope_hint(self, hint):
        self.scale.setText(hint)
        self.scope.setToolTip(hint)
        self.readouts.set_readings(self.readouts.rows, hint)

    def update_view(self):
        self.render_view()
        if not self.result_plots.isHidden():
            panels = self.result.panels
            index = 1 if self.current.key == 'vectorlight' else IMAGE_PLANES.get(self.current.key, 0)
            self.preview_field.update_data(panels[index:index+1])
            self.preview_field.setMinimumWidth(0)
            self.preview_graph.update_data(self.result.trace)
            self.preview_graph.setToolTip(self.result.trace.title)
        readings = self.result.readings
        if self.current.key == "vectorlight":
            values = dict(readings)
            primary = ('合成偏振态','瞬时能流','探针距原点')
            readings = [(f"合成偏振态 · δ = {self.params['delta']:g}°", values[primary[0]]),
                        (primary[1],values[primary[1]]),(primary[2],values[primary[2]])] + [
                            (k,v) for k,v in readings if k not in primary]
        self.readouts.set_readings(readings,self.scale.text())
        if getattr(self, 'navigator', None) is not None:
            self.navigator.update_readings(readings)
        self.view_stack.currentWidget().setToolTip(self.scale.text())

    def _on_workbench_mode_changed(self, mode):
        self.workbench_mode = mode
        self.guided_toggle.blockSignals(True)
        self.guided_toggle.setChecked(mode == 'guided')
        self.guided_toggle.blockSignals(False)

    def _toggle_guided(self, enabled):
        self.workbench_mode = 'guided' if enabled else 'explore'
        if getattr(self, 'navigator', None) is not None:
            if enabled and not self.navigator_open:
                self.nav_toggle.setChecked(True)
            self.navigator.set_mode(self.workbench_mode)

    def _toggle_navigator(self, opened):
        self.navigator_open = opened
        if getattr(self, 'navigator', None) is not None:
            self.navigator.setVisible(opened)

    def _toggle_analysis(self, opened):
        self.analysis_panel_open = opened
        if getattr(self, 'result_plots', None) is not None:
            mode = getattr(self, 'mode', '')
            self.result_plots.setVisible(opened and mode in ('bench', 'scope', 'volume', 'surface'))
            if getattr(self, 'stage_split', None) is not None:
                self.stage_split.rebalance()

    def render_view(self):
        if self.mode == "volume":
            self.volume.set_mode(self.params)
            self.scale.setText("拖动腔体旋转 · 滚轮缩放 · 在右侧移动剖面 · 双击复位")
            return
        if self.mode == "scope":
            self.scope.set_fields(self.params)
            self.probe_slider.blockSignals(True);self.probe_slider.setValue(round(100*self.params['probe']));self.probe_slider.blockSignals(False)
            self.sample_time.setText(f"{self.params['probe']:.2f}    t/T  {self.params['time']:.3f}")
            self.scale.setText(self.scope.hint)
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
                self.bench.set_experiment(self.current.key, self.session.bench_setup(), self.result)
                self.bench_dirty = False
            self.scale.setText(self.bench.scene.get("caption", ""))
            self.bench_hint.setText("拖动部件调节 · 拖动空处旋转" if self.bench.scene.get("handles")
                                    else "拖动旋转  ·  滚轮缩放")
            return
        panel = self.result.panels[IMAGE_PLANES[self.current.key]]
        # A monochrome sensor measures charge independently of display tint.
        # Use the same wavelength colour as the 3D source.
        stored, wavelength = self.session.camera_context()
        hue = wavelength_colour(wavelength)
        self.camera_tools.setVisible(not stored)
        self._sync_camera_scan_heading()
        self.clipping.setVisible(not stored)
        clipped = self.camera.capture(panel, self.ev, self.sensor_noise, hue, stored)
        self.clipping.setText(f"饱和像素 {clipped:.1f}%")
        if self.current.key == "slab":
            self.scale.setText("端面相机 · 横向强度 |E|² · 平板沿另一方向均匀")
            return
        if self.current.key == "hologram":
            self.scale.setText("底片保留曝光时的像素读数。"
                               if self.params["stage"] == 1 and int(self.params['slot']) in self.holograms
                               else self.result.scale)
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
        self.view_tabs.hide()
        self.page.hide()
        self.desk.addWidget(self.lesson_page)
        self.lesson_page.back.setFocus()
        fade_in(self.lesson_page, 200)

    def dismiss_lesson(self):
        if self.lesson_page is not None:
            stop_fade(self.lesson_page)
            self.desk.removeWidget(self.lesson_page)
            self.lesson_page.hide()
            self.lesson_page.deleteLater()
            self.lesson_page = None

    def back_to_experiment(self):
        self.dismiss_lesson()
        self.view_tabs.show()
        self.page.show()
        self.lesson_button.setFocus()
        fade_in(self.page, 200)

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

            def detail(i):
                if i < 0:
                    return
                n = notes[i]
                _, e = self.session.lookup_note(n, THEMES)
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
                t, e = self.session.restore_note(n, THEMES)
                if e:
                    self.select(t, e)
                    dialog.accept()

            listing.currentRowChanged.connect(detail)
            listing.setCurrentRow(0)
            col.addWidget(button("使用这组参数继续实验", "primary", restore))
        dialog.exec_()


def make_app():
    QApplication.setAttribute(Qt.AA_ShareOpenGLContexts, True)
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    app.setApplicationName("OpticsLab")
    app.setApplicationVersion(VERSION)
    app.setWindowIcon(app_icon())
    app.setStyle("Fusion")
    apply_palette(app)
    app.setStyleSheet(STYLE)
    return app


def main():
    app = make_app()
    if sys.argv[1:] == ['--create-desktop-shortcut']:
        try:
            create_desktop_shortcut()
        except OSError as exc:
            # This non-interactive entry point is also used by deployment tools.
            # Windowed PyInstaller builds set sys.stderr to None; a caller can
            # still supply a native Windows stderr pipe to collect diagnostics.
            import ctypes
            k32 = ctypes.windll.kernel32
            k32.GetStdHandle.restype = ctypes.c_void_p
            message = (str(exc) + '\n').encode('utf-8')
            k32.WriteFile(ctypes.c_void_p(k32.GetStdHandle(-12)), message, len(message), ctypes.byref(ctypes.c_ulong()), None)
            report = Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))
            report.mkdir(parents=True, exist_ok=True)
            (report/'shortcut-error.log').write_text(str(exc), encoding='utf-8')
            sys.exit(1)
        return
    window = Window()
    screen = app.primaryScreen().availableGeometry()
    window.resize(
        min(window.width(), screen.width()), min(window.height(), screen.height() - 40)
    )
    window.show()
    if sys.argv[1:] == ['--after-update']:
        from .views.updates import acknowledge
        QTimer.singleShot(0, lambda: acknowledge(window))
    elif sys.platform == 'win32' and getattr(sys, 'frozen', False):
        QTimer.singleShot(0, window.first_launch_shortcut)
    sys.exit(app.exec_())
