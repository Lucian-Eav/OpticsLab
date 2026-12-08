"""Native scene editor for the three-dimensional optical table. Lengths are mm."""

from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from PyQt5.QtCore import QIODevice, QMimeData, QObject, QRunnable, QSaveFile, Qt, QThreadPool, QTimer, pyqtSignal
from PyQt5.QtGui import QDrag
from PyQt5.QtWidgets import (
    QApplication, QComboBox, QDoubleSpinBox, QFileDialog, QFrame, QGridLayout,
    QHBoxLayout, QLabel, QMenu, QMessageBox, QPushButton, QScrollArea, QSizePolicy,
    QVBoxLayout, QWidget,
)

from ..space_model import LABELS, MAX_JSON_CHARS, PRESETS, SPECS, Scene, placed_element, validate
from ..space_solver import trace
from .axis_canvas import CameraField
from .space_canvas import SpaceCanvas
from .workbench_chrome import BenchSplit, inspector_width, file_button, shell_styles, tool_row


STYLE = shell_styles("spaceEditor") + """
QWidget#spaceInspector, QScrollArea#spaceParameters { background:#18171d; border:0; }
QWidget#spaceDetector { background:#101013; }
QWidget#spaceEditor QLabel { color:#f0edf4; }
QWidget#spaceEditor QLabel#spaceHeading { font-size:14px; font-weight:600; }
QWidget#spaceEditor QLabel#spaceNote { color:#b5acbd; font-size:11px; }
QWidget#spaceEditor QLabel#spaceSection { color:#d5c3e4; font-size:12px; font-weight:600; }
QWidget#spaceEditor QSplitter::handle { background:#37333c; }
QWidget#spaceEditor QSplitter::handle:hover { background:#806990; }
QWidget#spaceInspector QLabel#spaceNote { font-size:13px; color:#dedbe1; }
QWidget#spaceInspector QLabel#spaceSection { font-size:14px; }
QWidget#spaceInspector QComboBox, QWidget#spaceInspector QDoubleSpinBox {
    font-size:14px; min-height:25px; }
"""

SHORT = {"source": "光源", "mirror": "反射镜", "splitter": "分束镜", "camera": "相机",
         "aperture": "圆孔", "lens": "薄透镜", "phase_plate": "相位片",
         "slit": "单缝", "double_slit": "双缝", "object": "物面"}
COORDS = ("x_mm", "y_mm", "z_mm")
ANGLES = ("yaw_deg", "pitch_deg", "roll_deg")
SHELVES = {
    "常用器件": ("source", "mirror", "splitter", "lens", "phase_plate", "camera", "probe"),
    "孔径与衍射": ("aperture", "object", "slit", "double_slit", "grating", "zone_plate", "disk_stop"),
    "光谱与偏振": ("bandpass", "nd_filter", "polarizer", "waveplate", "rotator"),
    "薄膜与芯片": ("film_stack", "air_gap", "interface", "directional_coupler", "ring_chip"),
}
POSE_HELP = ("X、Y 位于台面，Z 是台面以上的高度。位置可输入至 0.000001 mm（1 nm）。\n"
             "偏航从 +X 向 +Y 计，俯仰从水平面向 +Z 计，滚转绕元件法线。"
             "光源沿法线出射，镜面和相机表面垂直于法线。")
GESTURES = ("拖动空白处旋转视角，滚轮缩放。拖动元件在 XY 平面移动，Shift + 拖动元件改变高度。"
            "中键平移，双击空白处适配视野。")
CANVAS_HINT = "拖动空白处旋转  ·  拖动器件移动  ·  Shift 拖动升降  ·  滚轮缩放"
EXPOSURES = (1., 10., .1)


def _label(text="", role="spaceNote", wrap=False):
    widget = QLabel(text)
    widget.setTextFormat(Qt.PlainText)
    widget.setObjectName(role)
    widget.setWordWrap(wrap)
    return widget


def _button(text, action):
    button = QPushButton(text)
    button.setCursor(Qt.PointingHandCursor)
    button.clicked.connect(lambda: action())
    return button


class _ElementPicker(QComboBox):
    # Older integrations select scene elements by row on the former list.
    def setCurrentRow(self, row):
        self.setCurrentIndex(row)


class _Tile(QPushButton):
    """A click places the next optic on the beam; a drag chooses the position."""

    def __init__(self, kind):
        super().__init__(SHORT.get(kind, LABELS[kind]))
        self.kind, self._start = kind, None
        self.setObjectName("spaceTile")
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("添加" + LABELS[kind])
        self.setToolTip(f"单击添加{LABELS[kind]}，或拖到台面的指定位置。")

    def mousePressEvent(self, event):
        self._start = event.pos() if event.button() == Qt.LeftButton else None
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (self._start is not None and event.buttons() & Qt.LeftButton and
                (event.pos() - self._start).manhattanLength() >= QApplication.startDragDistance()):
            self._start = None
            mime = QMimeData()
            mime.setData("application/x-opticslab-space-element", self.kind.encode("utf-8"))
            drag = QDrag(self)
            drag.setMimeData(mime)
            drag.setPixmap(self.grab())
            self.setDown(False)
            drag.exec_(Qt.CopyAction)
            return
        super().mouseMoveEvent(event)


class _Signals(QObject):
    finished = pyqtSignal(int, object, str)


class _TraceJob(QRunnable):
    def __init__(self, revision, scene, camera):
        super().__init__()
        self.revision, self.scene, self.camera = revision, scene, camera
        self.signals = _Signals()

    def run(self):
        try:
            result = trace(self.scene, self.camera)
        except Exception as exc:
            self.signals.finished.emit(self.revision, None, str(exc) or type(exc).__name__)
        else:
            self.signals.finished.emit(self.revision, result, "")


class SpaceEditor(QWidget):
    def __init__(self, open_axis=None, open_library=None, open_experiment=None, *, assistant_host=None):
        super().__init__()
        self.open_experiment = open_experiment
        self.setObjectName("spaceEditor")
        self.setStyleSheet(STYLE)
        self.scene = Scene()
        self.selected_id = self.camera_id = None
        self._path = self._result = None
        self.controls, self.tiles = {}, {}
        self._revision, self._running = 0, False
        self._epoch, self._result_revision = 0, -1
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(60)
        self._timer.timeout.connect(self._calculate)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        bar_widget, header = tool_row()
        root.addWidget(bar_widget)
        self.preset_button = QPushButton("示例光路")
        self.preset_button.setStyleSheet('QPushButton {font-size:16px;font-weight:600;background:transparent;border:none;padding:2px 20px 2px 3px;}')
        menu = QMenu(self.preset_button)
        menu.addAction("按专题查找搭建光路…", self._coverage_dialog)
        menu.addSeparator()
        from ..axis_model import PRESETS as axis_examples
        from ..space_recipes import RECIPES
        groups = (("空间光路", [p for p in PRESETS if p not in RECIPES]),
                  ("同轴光路", list(axis_examples)),
                  ("现象与测量", [p for p in RECIPES if p not in axis_examples]))
        for title, names in groups:
            group = menu.addMenu(title)
            for name in names:
                group.addAction(name, lambda checked=False, name=name: self.load_preset(name))
        self.preset_button.setMenu(menu)
        self.preset_button.setAccessibleName("示例光路")
        header.addWidget(self.preset_button)
        self.file_menu = file_button(self, self.new_file, self.open_file, self.save_file)
        header.addWidget(self.file_menu)
        self.assistant_dialog = None
        self.assistant_host = assistant_host
        if assistant_host is None:
            header.addWidget(_button('AI 助手', self.open_assistant))
        # Standalone hosts can still supply their own navigation destinations.
        if open_axis is not None:
            self.axis_button = _button("二维同轴台", open_axis)
            header.addWidget(self.axis_button)
        if open_library is not None:
            self.library_button = _button("经典实验库", open_library)
            header.addWidget(self.library_button)
        self.doc_label = _label()
        self.doc_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.canvas = SpaceCanvas()
        bar_widget.setAccessibleName("自由光学台工具")
        self.category = QComboBox()
        self.category.setAccessibleName("器件分类")
        self.category.setToolTip("按类别选择可点击或拖到台面的器件")
        self.category.addItems(SHELVES)
        self.shelf, shelf_row = tool_row()
        root.addWidget(self.shelf)
        self.add_button=QPushButton('＋ 添加元件');self.add_button.setCheckable(True)
        self.add_button.toggled.connect(self.shelf.setVisible);header.addStretch();header.addWidget(self.add_button)
        shelf_row.addWidget(self.category)
        for kind in SPECS:
            tile = _Tile(kind)
            tile.clicked.connect(lambda checked=False, kind=kind: self.add_element(kind))
            self.tiles[kind] = tile
        for kinds in SHELVES.values():
            for kind in kinds:
                shelf_row.addWidget(self.tiles[kind])
        shelf_row.addStretch();self.shelf.hide()
        self.doc_label.setParent(self);self.doc_label.hide()
        view = QPushButton("视图")
        view.setCursor(Qt.PointingHandCursor)
        menu = QMenu(view)
        menu.addAction("适应画布", self.canvas.fit_scene)
        menu.addAction("俯视", self.canvas.top_view)
        menu.addSeparator()
        menu.addAction("操作说明", self._help)
        view.setMenu(menu)
        header.addWidget(view)
        self.category.currentTextChanged.connect(self._show_shelf)
        self._show_shelf(self.category.currentText())

        self.columns = BenchSplit(Qt.Horizontal, inspector_width,
                                   '左右拖动，调整器件属性栏宽度')
        root.addWidget(self.columns, 1)
        self.center = BenchSplit(Qt.Vertical, lambda h: .43*h, '上下拖动，调整相机观测区高度')
        self.columns.addWidget(self.center)
        self.canvas.selected.connect(self.select_element)
        self.canvas.moved.connect(self.move_element)
        self.canvas.placed.connect(self.add_element)
        self.canvas.setToolTip(GESTURES)
        self.center.addWidget(self.canvas)
        detector = QWidget()
        detector.setObjectName("spaceDetector")
        box = QVBoxLayout(detector)
        box.setSpacing(0)
        box.setContentsMargins(0, 0, 0, 0)
        bar_widget, bar = tool_row()
        bar.addWidget(_label("相机光强", "spaceHeading"))
        self.cameras = QComboBox()
        self.cameras.setAccessibleName("观测相机")
        self.cameras.currentIndexChanged.connect(self._choose_camera)
        self.exposure = QComboBox()
        self.exposure.addItems(("固定曝光 1×", "曝光 10×", "曝光 0.1×"))
        self.exposure.setAccessibleName("相机曝光倍率")
        self.exposure.setToolTip("灰度 = √(光强 × 曝光倍率)，超过白点的像素显示为白色。\n"
                                  "1× 白点为 1 单位光源功率/mm²。中心剖面按当前图像峰值归一。")
        self.exposure.currentIndexChanged.connect(self._render_detector)
        bar.addStretch()
        self.camera_focus = QPushButton('放大观测')
        self.camera_focus.setCheckable(True)
        self.camera_focus.setToolTip('用整个画布观察相机，右侧仍可调参')
        self.camera_focus.toggled.connect(self._focus_camera)
        bar.addWidget(self.camera_focus)
        self.detector_toggle = _button("收起", self._toggle_detector)
        self.detector_toggle.setToolTip("展开或收起强度图与中心剖面")
        bar.addWidget(self.detector_toggle)
        box.addWidget(bar_widget)
        self.field = CameraField()
        self.field.setMinimumHeight(122)
        self.field.setAccessibleName("探测面二维光强和中心行剖面")
        box.addWidget(self.field, 1)
        self.reading = _label("", wrap=True)
        self.reading.setContentsMargins(9, 1, 8, 3)
        box.addWidget(self.reading)
        self.center.addWidget(detector)
        self._camera_collapsed = False
        inspector = QWidget()
        inspector.setObjectName("spaceInspector")
        inspector.setMinimumWidth(215)
        box = QVBoxLayout(inspector)
        box.setContentsMargins(14, 10, 12, 8)
        box.setSpacing(7)
        self.columns.addWidget(inspector)
        inspector_header = QHBoxLayout()
        self.list_label = _label("", "spaceHeading")
        inspector_header.addWidget(self.list_label, 1)
        self.remove_button = _button("删除", self.remove_selected)
        self.remove_button.setToolTip("移除所选器件")
        inspector_header.addWidget(self.remove_button)
        box.addLayout(inspector_header)
        self.element_list = _ElementPicker()
        self.element_list.setAccessibleName("场景器件列表")
        self.element_list.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.element_list.currentIndexChanged.connect(lambda i: self.select_element(self.element_list.itemData(i)))
        box.addWidget(self.element_list)
        self.param_scroll = QScrollArea()
        self.param_scroll.setObjectName("spaceParameters")
        self.param_scroll.setFrameShape(QFrame.NoFrame)
        self.param_scroll.setWidgetResizable(True)
        self.param_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        box.addWidget(self.param_scroll, 1)
        camera_settings = QGridLayout()
        camera_settings.addWidget(_label('观测相机', 'spaceSection'), 0, 0)
        camera_settings.addWidget(self.cameras, 0, 1)
        camera_settings.addWidget(_label('曝光倍率'), 1, 0)
        camera_settings.addWidget(self.exposure, 1, 1)
        camera_settings.setColumnStretch(1, 1)
        box.addLayout(camera_settings)
        self.status = _label()
        self.status.setContentsMargins(9, 3, 9, 4)
        self.status.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.status.setToolTip(GESTURES)
        root.addWidget(self.status)
        self.set_scene(Scene())

    def _show_shelf(self, name):
        for kind, tile in self.tiles.items():
            tile.setVisible(kind in SHELVES[name])

    def _toggle_detector(self):
        self._camera_collapsed = not self._camera_collapsed
        self._sync_detector_panel()

    def _focus_camera(self, focused):
        self.canvas.setVisible(not focused)
        self.camera_focus.setText('返回光学台' if focused else '放大观测')
        if not focused:
            self.center.rebalance()

    def _sync_detector_panel(self):
        expanded = self.camera_id is not None and not self._camera_collapsed
        panel = self.center.widget(1)
        old_expanded = not self.field.isHidden()
        if not expanded:
            self.camera_focus.setChecked(False)
        self.camera_focus.setVisible(expanded)
        self.field.setVisible(expanded)
        self.detector_toggle.setText("收起" if expanded else "展开")
        self.detector_toggle.setEnabled(self.camera_id is not None)
        panel.setMaximumHeight(16777215 if expanded else panel.minimumSizeHint().height())
        if expanded and not old_expanded:
            self.center.rebalance()
        elif not expanded:
            self.center.setSizes([self.center.height(), panel.minimumSizeHint().height()])

    def _help(self):
        QMessageBox.information(self, "三维自由光学台",
                                POSE_HELP + "\n\n" + GESTURES + "\n\n" +
                                "同一光源的分束在相机上相干叠加。探测功率按光源功率归一。"
                                "相机会截断光路，透射观察面可测量其后继续传播的光。"
                                "物面与光栅使用近轴衍射，波片和偏振片使用 Jones 矢量。"
                                "带通滤光片按功率半高全宽定义，中性密度片透射率为 10⁻ᴼᴰ。"
                                "薄膜叠层显示近正入射透射端，反射气膜使用展开的反射端口。"
                                "适用于教学观察；有限表面、采样视场和传播限制会影响结果。")

    def hideEvent(self, event):
        if self.assistant_host is None and self.assistant_dialog is not None:
            self.assistant_dialog.hide()
        super().hideEvent(event)

    def open_assistant(self):
        if self.assistant_dialog is None:
            from .assistant import AssistantDialog
            self.assistant_dialog = AssistantDialog(self, parent=self.assistant_host)
        self.assistant_dialog.show()
        self.assistant_dialog.raise_()
        self.assistant_dialog.activateWindow()
        self.assistant_dialog.input.setFocus()

    def _coverage_dialog(self):
        from .space_catalog import choose_experiment
        choice = choose_experiment(self, self.open_experiment is not None)
        if choice:
            mode, selected = choice
            if mode == "build":
                self.load_preset(selected)
            else:
                self.open_experiment(*selected)

    def _element(self, eid):
        return next((e for e in self.scene.elements if e.id == eid), None)

    def set_scene(self, scene, name="未命名光路", path=None):
        validate(scene)
        self.scene = scene
        camera = next((e for e in scene.elements if e.kind in ("camera", "probe")), None)
        self.camera_id = camera.id if camera else None
        self.selected_id = self.camera_id or (scene.elements[0].id if scene.elements else None)
        self._name, self._path = name, Path(path) if path else None
        self._dirty = False
        self._invalidate_frame()
        self.field.clear("正在计算…" if camera else "添加相机，观测探测面的光强。")
        self.status.setText(CANVAS_HINT)
        self._sync(True)
        self.canvas.fit_scene()

    def _caption(self):
        self.doc_label.setText(self._name + (" *" if self._dirty else ""))
        self.preset_button.setText(self.doc_label.text()[:20])
        self.preset_button.setToolTip(self.doc_label.text()+' · 切换示例光路')
        self.doc_label.setToolTip(str(self._path or self._name))

    def _invalidate_frame(self):
        # A frame from a deleted branch, another detector or a previous file
        # must never be used as a preview of the current scene.
        self._epoch += 1
        self._result = None

    @staticmethod
    def _position_tip(e):
        return "（" + "，".join(f"{v:.6f}".rstrip("0").rstrip(".") for v in e.position) + "）mm"

    def _sync(self, rebuild):
        self._caption()
        self.list_label.setText(f"器件属性 · {len(self.scene.elements)}")
        self.tiles["source"].setEnabled(not any(e.kind == "source" for e in self.scene.elements))
        self.element_list.blockSignals(True)
        self.cameras.blockSignals(True)
        self.element_list.clear()
        self.cameras.clear()
        current_camera = self.camera_id
        for i, e in enumerate(self.scene.elements, 1):
            text = f"{i:02d}   {SHORT.get(e.kind, LABELS[e.kind])}"
            self.element_list.addItem(text, e.id)
            self.element_list.setItemData(i - 1, self._position_tip(e), Qt.ToolTipRole)
            if e.id == self.selected_id:
                self.element_list.setCurrentIndex(i - 1)
            if e.kind in ("camera", "probe"):
                self.cameras.addItem(text, e.id)
        if not self.scene.elements:
            self.element_list.addItem("尚无器件")
        self.element_list.setEnabled(bool(self.scene.elements))
        if self.cameras.count():
            self.cameras.setCurrentIndex(max(0, self.cameras.findData(current_camera)))
        else:
            self.cameras.addItem("无相机", None)
        self.camera_id = self.cameras.currentData()
        self.cameras.setEnabled(self.camera_id is not None)
        self.exposure.setEnabled(self.camera_id is not None)
        self._sync_detector_panel()
        self.element_list.blockSignals(False)
        self.cameras.blockSignals(False)
        self.remove_button.setEnabled(self.selected_id is not None)
        if rebuild:
            self._build_inspector()
        else:
            self._sync_controls()
        self._request_trace()

    def _change(self, elements, selected_id):
        candidate = Scene(tuple(elements))
        try:
            validate(candidate)
        except ValueError as exc:
            self.status.setText(str(exc))
            self._sync_controls()
            return
        previous = self.selected_id
        structural = tuple(e.id for e in candidate.elements) != tuple(e.id for e in self.scene.elements)
        self.scene, self.selected_id, self._dirty = candidate, selected_id, True
        self.status.setText(CANVAS_HINT)
        if structural:
            self._invalidate_frame()
            selection = self._element(selected_id)
            if selection and selection.kind in ("camera", "probe"):
                self.camera_id = selection.id
            self._sync(previous != selected_id)
        else:
            self._caption()
            self._sync_controls()
            row = self.element_list.currentIndex()
            if row >= 0:
                self.element_list.setItemData(row, self._position_tip(self.scene.elements[row]), Qt.ToolTipRole)
            self._request_trace()

    def add_element(self, kind, position=None):
        e = placed_element(self.scene.elements, self._element(self.selected_id), kind, position)
        self._change((*self.scene.elements, e), e.id)
        if position is None and self.selected_id == e.id:
            self.canvas.fit_scene()

    def remove_selected(self):
        if self.selected_id is None:
            return
        row = self.element_list.currentIndex()
        kept = [e for e in self.scene.elements if e.id != self.selected_id]
        selected = kept[min(max(row, 0), len(kept) - 1)].id if kept else None
        self._change(kept, selected)

    def select_element(self, eid):
        e = self._element(eid)
        if e is None or self.selected_id == eid:
            return
        self.selected_id = eid
        self.element_list.blockSignals(True)
        self.element_list.setCurrentIndex(self.scene.elements.index(e))
        self.element_list.blockSignals(False)
        self.canvas.set_scene(self.scene, self.selected_id, self._result)
        self._build_inspector()
        if e.kind in ("camera", "probe") and eid != self.camera_id:
            self.cameras.setCurrentIndex(self.cameras.findData(eid))

    def _choose_camera(self, index):
        self.camera_id = self.cameras.itemData(index)
        self._invalidate_frame()
        self.field.clear("正在读取相机…")
        self.select_element(self.camera_id)
        self._request_trace()

    def _build_inspector(self):
        self.controls = {}
        body = QWidget()
        body.setObjectName("spaceInspector")
        box = QVBoxLayout(body)
        box.setContentsMargins(0, 0, 3, 0)
        box.setSpacing(5)
        e = self._element(self.selected_id)
        if e is None:
            box.addWidget(_label("从上方添加器件。点击台面上的器件可编辑位置、朝向和光学参数。", wrap=True))
        else:
            for heading, descriptions, keys in (
                    ("中心位置 / mm", ("X", "Y", "Z"), COORDS),
                    ("空间朝向 / °", ("偏航", "俯仰", "滚转"), ANGLES)):
                title = _label(heading, "spaceSection")
                title.setToolTip(POSE_HELP)
                box.addWidget(title)
                grid = QGridLayout()
                grid.setContentsMargins(0, 0, 0, 2)
                grid.setVerticalSpacing(3)
                for i, (text, key) in enumerate(zip(descriptions, keys)):
                    if key in COORDS:
                        control = self._spin(0 if i == 2 else -2000, 2000, 1, 6, e.position[i])
                    else:
                        bound = 90 if key == "pitch_deg" else 180
                        control = self._spin(-bound, bound, 1, 5, getattr(e, key))
                    control.setAccessibleName(f"{heading} {text}")
                    control.setToolTip(POSE_HELP)
                    grid.addWidget(_label(text), i, 0)
                    grid.addWidget(control, i, 1)
                    self.controls[key] = control
                    control.valueChanged.connect(lambda value, key=key, eid=e.id: self._edit(eid, key, value))
                grid.setColumnStretch(1, 1)
                box.addLayout(grid)
            if SPECS[e.kind]:
                box.addWidget(_label("光学参数", "spaceSection"))
            for spec in SPECS[e.kind]:
                caption = spec.label + (f" / {spec.unit}" if spec.unit else "")
                box.addWidget(_label(caption, wrap=True))
                if spec.choices:
                    control = QComboBox()
                    control.addItems(spec.choices)
                    control.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
                    control.setCurrentIndex(int(e.params[spec.key]))
                    signal = control.currentIndexChanged
                else:
                    digits = max(0, -Decimal(str(spec.step)).normalize().as_tuple().exponent)
                    control = self._spin(spec.low, spec.high, spec.step, digits, e.params[spec.key])
                    signal = control.valueChanged
                control.setAccessibleName(caption)
                self.controls[spec.key] = control
                box.addWidget(control)
                signal.connect(lambda value, key=spec.key, eid=e.id: self._edit(eid, key, value))
        box.addStretch()
        self.param_scroll.setWidget(body)
        self.param_scroll.verticalScrollBar().setValue(0)

    @staticmethod
    def _spin(low, high, step, digits, value):
        widget = QDoubleSpinBox()
        widget.setDecimals(digits)
        widget.setRange(low, high)
        widget.setSingleStep(step)
        widget.setValue(value)
        widget.setKeyboardTracking(False)
        widget.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        return widget

    def _sync_controls(self):
        e = self._element(self.selected_id)
        if e is None:
            return
        values = {**e.params, **dict(zip(COORDS, e.position)), **{k: getattr(e, k) for k in ANGLES}}
        for key, widget in self.controls.items():
            widget.blockSignals(True)
            if isinstance(widget, QComboBox):
                widget.setCurrentIndex(int(values[key]))
            else:
                widget.setValue(values[key])
            widget.blockSignals(False)

    def _replace(self, element):
        self._change((element if old.id == element.id else old for old in self.scene.elements),
                     self.selected_id)

    def move_element(self, eid, position):
        e = self._element(eid)
        if e and tuple(position) != e.position:
            self._replace(replace(e, position=tuple(float(v) for v in position)))

    def _edit(self, eid, key, value):
        e = self._element(eid)
        if e is None:
            return
        if key in COORDS:
            position = list(e.position)
            position[COORDS.index(key)] = value
            self.move_element(eid, position)
        elif key in ANGLES:
            self._replace(replace(e, **{key: value}))
        else:
            self._replace(replace(e, params={**e.params, key: value}))

    def _request_trace(self):
        self._revision += 1
        self.canvas.set_scene(self.scene, self.selected_id, self._result)
        if not self.scene.elements:
            self._timer.stop()
            self._result = None
            self.field.clear("添加相机，观测探测面的光强。")
            self.reading.setText("从上方添加光源和相机，或打开示例光路。")
            return
        if not self.camera_id:
            self.field.clear("添加相机，观测探测面的光强。")
        elif self._result is None:
            self.field.clear("正在读取相机…")
        self.reading.setText("正在更新光路…" if self._result is None else "正在更新 · 显示上一帧")
        if not self._running and not self._timer.isActive():
            self._timer.start(60)

    def _calculate(self):
        if self._running or not self.scene.elements:
            return
        self._running = True
        self._job_epoch = self._epoch
        job = _TraceJob(self._revision, self.scene, self.camera_id)
        job.signals.finished.connect(self._calculated, Qt.QueuedConnection)
        QThreadPool.globalInstance().start(job)

    def _calculated(self, revision, result, error):
        self._running = False
        if revision != self._revision:
            if self._job_epoch == self._epoch and result is not None:
                # Progress during long drags. This is the newest complete
                # solution for this scene and camera, explicitly marked pending.
                self._result, self._result_revision = result, revision
                self.canvas.set_scene(self.scene, self.selected_id, result)
                self._render_detector()
            if self.scene.elements and not self._timer.isActive():
                self._timer.start(10)
            return
        self._result, self._result_revision = result, revision
        self.canvas.set_scene(self.scene, self.selected_id, result)
        if error:
            self.field.clear("无法计算当前光路")
            self.reading.setText(error)
            return
        self._render_detector()

    def _render_detector(self):
        result = self._result
        if result is None:
            return
        if result.intensity is None:
            self.field.clear(result.message or "添加相机，观测探测面的光强。")
            self.reading.setText(result.message or "尚无相机读数。")
            self.reading.setToolTip("")
            return
        displayed = np.asarray(result.intensity) * EXPOSURES[self.exposure.currentIndex()]
        self.field.set_result(SimpleNamespace(intensity=displayed, extent_mm=result.width_mm))
        measurements = [f"到达 {result.arrivals} 路", f"探测功率 {result.power:.4g} P₀"]
        paths = tuple(getattr(result, "optical_paths_mm", result.paths_mm))
        if len(paths) >= 2:
            delta = max(paths) - min(paths)
            # Suppress floating-point noise for equal-arm interferometers.
            if delta < 1e-9:
                measurements.append("光程差 < 0.001 nm")
            else:
                measurements.append(f"光程差 {delta * 1e6:.4g} nm" if delta < .01 else f"光程差 {delta:.6g} mm")
        elif paths:
            measurements.append(f"光程 {paths[0]:.6g} mm")
        if self._result_revision != self._revision:
            measurements.insert(0, "正在更新")
        self.reading.setText("   ·   ".join(measurements))
        self.reading.setToolTip((result.message or '')+"\n光程为各段传播距离乘以介质折射率之和，光程差显示最长与最短之差。"
                                "相位片的附加相移另行计入相干叠加。\n" +
                                "\n".join(f"光路 {i}：{length:.9f} mm" for i, length in enumerate(paths, 1)))

    def may_close(self):
        if not self._dirty:
            return True
        answer = QMessageBox.question(self, "保存三维光路", "是否保存当前光路的修改？",
                                      QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
                                      QMessageBox.Cancel)
        return answer == QMessageBox.Discard or (answer == QMessageBox.Save and self.save_file())

    def new_file(self):
        if self.may_close():
            self.set_scene(Scene())

    def load_preset(self, name):
        if self.may_close():
            self.set_scene(PRESETS[name](), name)

    def open_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "打开三维光路", "", "三维光路 (*.json);;所有文件 (*)")
        if path:
            try:
                with Path(path).open(encoding="utf-8-sig") as stream:
                    scene = Scene.from_json(stream.read(MAX_JSON_CHARS + 1))
                if self.may_close():
                    self.set_scene(scene, Path(path).stem, path)
            except (ValueError, OSError) as exc:
                QMessageBox.warning(self, "无法打开三维光路", str(exc))

    def save_file(self):
        path = self._path
        if path is None:
            selected, _ = QFileDialog.getSaveFileName(self, "保存三维光路", self._name + ".json", "三维光路 (*.json)")
            if not selected:
                return False
            path = Path(selected)
            if not path.suffix:
                path = path.with_suffix(".json")
        target = QSaveFile(str(path))
        data = self.scene.to_json().encode("utf-8")
        if not target.open(QIODevice.WriteOnly) or target.write(data) != len(data) or not target.commit():
            QMessageBox.warning(self, "无法保存三维光路", target.errorString())
            return False
        self._path, self._name, self._dirty = path, path.stem, False
        self._caption()
        self.status.setText(f"已保存到 {path}")
        return True
