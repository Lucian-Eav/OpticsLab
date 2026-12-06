"""Native scene editor for the three-dimensional optical table. Lengths are mm."""

from dataclasses import replace
from decimal import Decimal
from math import atan2, degrees, hypot
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from PyQt5.QtCore import QIODevice, QMimeData, QObject, QRunnable, QSaveFile, Qt, QThreadPool, QTimer, pyqtSignal
from PyQt5.QtGui import QDrag
from PyQt5.QtWidgets import (
    QApplication, QComboBox, QDoubleSpinBox, QFileDialog, QFrame, QGridLayout, QDialog,
    QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMenu, QMessageBox, QPushButton,
    QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from ..space_model import LABELS, MAX_JSON_CHARS, PRESETS, SPECS, Scene, frame, new_element, validate
from ..space_solver import trace
from .axis_canvas import CameraField
from .space_canvas import SpaceCanvas


STYLE = """
QWidget#spaceEditor { background:#0b0a0d; color:#f5f2fa; }
QFrame#spaceCard { background:#151318; border:1px solid #37303d; border-radius:7px; }
QWidget#spaceInspector { background:#151318; }
QWidget#spaceEditor QLabel { color:#f0edf4; }
QLabel#spaceTitle { font-size:23px; font-weight:600; }
QLabel#spaceHeading { font-size:15px; font-weight:600; }
QLabel#spaceNote { color:#bfb6c8; font-size:12px; }
QLabel#spaceSection { color:#d6b8ef; font-size:12px; font-weight:600; }
QWidget#spaceEditor QPushButton { min-height:20px; padding:3px 8px; font-size:13px; }
QPushButton#spaceTile { text-align:left; background:#28232d; border:1px solid #473a51; border-radius:4px; }
QPushButton#spaceTile:hover { background:#382940; border-color:#aa81bf; }
QPushButton#spaceTile:disabled { color:#938a9e; background:#1b181d; border-color:#332d36; }
QWidget#spaceEditor QListWidget { background:#110f13; border:0; border-radius:4px; padding:1px; }
QWidget#spaceEditor QListWidget::item { color:#dfd8e6; padding:6px 4px; font-size:12px; }
QWidget#spaceEditor QListWidget::item:selected { color:#fff; background:#493451; }
QWidget#spaceEditor QComboBox,QWidget#spaceEditor QDoubleSpinBox { min-height:19px; padding:2px 5px; font-size:12px; }
QWidget#spaceEditor QScrollArea { background:transparent; border:none; }
"""

SHORT = {"source": "光源", "mirror": "反射镜", "splitter": "分束镜", "camera": "相机",
         "aperture": "圆孔", "lens": "薄透镜", "phase_plate": "相位片",
         "slit": "单缝", "double_slit": "双缝", "object": "物面"}
COORDS = ("x_mm", "y_mm", "z_mm")
ANGLES = ("yaw_deg", "pitch_deg", "roll_deg")
POSE_HELP = ("X、Y 位于台面，Z 是台面以上的高度。位置可输入至 0.000001 mm（1 nm）。\n"
             "偏航从 +X 向 +Y 计，俯仰从水平面向 +Z 计，滚转绕元件法线。"
             "光源沿法线出射，镜面和相机表面垂直于法线。")
GESTURES = ("拖动空白处旋转视角，滚轮缩放。拖动元件在 XY 平面移动，Shift + 拖动元件改变高度。"
            "中键平移，双击空白处适配视野。")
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


def _card():
    widget = QFrame()
    widget.setObjectName("spaceCard")
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(11, 9, 11, 10)
    layout.setSpacing(7)
    return widget, layout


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
    def __init__(self, open_axis, open_library, open_experiment=None):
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
        root.setContentsMargins(12, 9, 12, 7)
        root.setSpacing(8)
        header = QHBoxLayout()
        header.addWidget(_label("三维自由光学台", "spaceTitle"))
        header.addSpacing(6)
        for title, action in (("新建", self.new_file), ("打开", self.open_file), ("保存", self.save_file)):
            header.addWidget(_button(title, action))
        self.preset_button = QPushButton("示例光路")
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
        header.addWidget(self.preset_button)
        header.addStretch()
        self.axis_button = _button("二维同轴台", open_axis)
        self.library_button = _button("经典实验库", open_library)
        header.addWidget(self.axis_button)
        header.addWidget(self.library_button)
        root.addLayout(header)

        columns = QHBoxLayout()
        columns.setSpacing(8)
        root.addLayout(columns, 1)
        palette, box = _card()
        box.addWidget(_label("器件库", "spaceHeading"))
        tray = QScrollArea()
        tray.setWidgetResizable(True)
        tray.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        tray.setFrameShape(QFrame.NoFrame)
        tray.setMinimumHeight(145)
        tray.setMaximumHeight(325)
        tray_body = QWidget()
        tray_body.setObjectName("spaceInspector")
        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 1, 0)
        grid.setSpacing(4)
        for i, kind in enumerate(SPECS):
            tile = _Tile(kind)
            tile.clicked.connect(lambda checked=False, kind=kind: self.add_element(kind))
            grid.addWidget(tile, i // 2, i % 2)
            self.tiles[kind] = tile
        tray_body.setLayout(grid)
        tray.setWidget(tray_body)
        for tile in self.tiles.values():
            tile.ensurePolished()
        margins = box.contentsMargins()
        palette.setFixedWidth(grid.minimumSize().width() + margins.left() + margins.right()
                              + tray.verticalScrollBar().sizeHint().width() + 6)
        box.addWidget(tray, 2)
        box.addWidget(_label("单击添加，或拖到台面。", wrap=True))
        box.addSpacing(5)
        self.list_label = _label("场景器件", "spaceHeading")
        box.addWidget(self.list_label)
        self.element_list = QListWidget()
        self.element_list.setAccessibleName("场景器件列表")
        self.element_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.element_list.currentItemChanged.connect(self._list_selected)
        box.addWidget(self.element_list, 1)
        self.remove_button = _button("移除所选器件", self.remove_selected)
        box.addWidget(self.remove_button)
        columns.addWidget(palette)

        center = QVBoxLayout()
        center.setSpacing(8)
        columns.addLayout(center, 1)
        viewport, box = _card()
        bar = QHBoxLayout()
        self.doc_label = _label("", "spaceHeading")
        self.doc_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        bar.addWidget(self.doc_label, 1)
        self.canvas = SpaceCanvas()
        for label, action in (("俯视", self.canvas.top_view), ("适配视野", self.canvas.fit_scene)):
            bar.addWidget(_button(label, action))
        box.addLayout(bar)
        self.canvas.selected.connect(self.select_element)
        self.canvas.moved.connect(self.move_element)
        self.canvas.placed.connect(self.add_element)
        self.canvas.setToolTip(GESTURES)
        box.addWidget(self.canvas, 1)
        center.addWidget(viewport, 3)

        detector, box = _card()
        bar = QHBoxLayout()
        bar.addWidget(_label("相机光强", "spaceHeading"))
        bar.addStretch()
        self.cameras = QComboBox()
        self.cameras.setAccessibleName("观测相机")
        self.cameras.currentIndexChanged.connect(self._choose_camera)
        bar.addWidget(self.cameras)
        self.exposure = QComboBox()
        self.exposure.addItems(("固定曝光 1×", "曝光 10×", "曝光 0.1×"))
        self.exposure.setAccessibleName("相机曝光倍率")
        self.exposure.setToolTip("灰度 = √(光强 × 曝光倍率)，超过白点的像素显示为白色。\n"
                                  "1× 白点为 1 单位光源功率/mm²。中心剖面按当前图像峰值归一。")
        self.exposure.currentIndexChanged.connect(self._render_detector)
        box.addLayout(bar)
        self.field = CameraField()
        self.field.setAccessibleName("探测面二维光强和中心行剖面")
        box.addWidget(self.field, 1)
        self.reading = _label("", wrap=True)
        box.addWidget(self.reading)
        center.addWidget(detector, 2)

        inspector, box = _card()
        inspector.setFixedWidth(214)
        columns.addWidget(inspector)
        self.selected_label = _label("器件属性", "spaceHeading")
        box.addWidget(self.selected_label)
        self.param_scroll = QScrollArea()
        self.param_scroll.setWidgetResizable(True)
        self.param_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        box.addWidget(self.param_scroll, 1)
        box.addWidget(_label("相机曝光", "spaceSection"))
        box.addWidget(self.exposure)
        self.help_button = _button("坐标与模型说明", self._help)
        self.help_button.setToolTip(POSE_HELP + "\n" + GESTURES)
        box.addWidget(self.help_button)
        self.status = _label("", wrap=True)
        root.addWidget(self.status)
        self.set_scene(Scene())

    def _help(self):
        QMessageBox.information(self, "三维自由光学台",
                                POSE_HELP + "\n\n" + GESTURES + "\n\n" +
                                "同一光源的分束在相机上相干叠加。探测功率按光源功率归一。"
                                "相机会截断光路，透射观察面可测量其后继续传播的光。"
                                "物面与光栅使用近轴衍射，波片和偏振片使用 Jones 矢量。"
                                "带通滤光片按功率半高全宽定义，中性密度片透射率为 10⁻ᴼᴰ。"
                                "薄膜叠层显示近正入射透射端，反射气膜使用展开的反射端口。"
                                "适用于教学观察；有限表面、采样视场和传播限制会影响结果。")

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
        self.status.setText(GESTURES)
        self._sync(True)
        self.canvas.fit_scene()

    def _caption(self):
        self.doc_label.setText(self._name + (" *" if self._dirty else ""))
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
        self.list_label.setText(f"场景器件 · {len(self.scene.elements)}")
        self.tiles["source"].setEnabled(not any(e.kind == "source" for e in self.scene.elements))
        self.element_list.blockSignals(True)
        self.cameras.blockSignals(True)
        self.element_list.clear()
        self.cameras.clear()
        current_camera = self.camera_id
        for i, e in enumerate(self.scene.elements, 1):
            text = f"{i:02d}   {SHORT.get(e.kind, LABELS[e.kind])}"
            item = QListWidgetItem(text)
            item.setData(Qt.UserRole, e.id)
            item.setToolTip(self._position_tip(e))
            self.element_list.addItem(item)
            if e.id == self.selected_id:
                self.element_list.setCurrentItem(item)
            if e.kind in ("camera", "probe"):
                self.cameras.addItem(text, e.id)
        if self.cameras.count():
            self.cameras.setCurrentIndex(max(0, self.cameras.findData(current_camera)))
        else:
            self.cameras.addItem("无相机", None)
        self.camera_id = self.cameras.currentData()
        self.cameras.setEnabled(self.camera_id is not None)
        self.exposure.setEnabled(self.camera_id is not None)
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
        self.status.setText(GESTURES)
        if structural:
            self._invalidate_frame()
            selection = self._element(selected_id)
            if selection and selection.kind in ("camera", "probe"):
                self.camera_id = selection.id
            self._sync(previous != selected_id)
        else:
            self._caption()
            self._sync_controls()
            row = self.element_list.currentRow()
            if row >= 0:
                self.element_list.item(row).setToolTip(self._position_tip(self.scene.elements[row]))
            self._request_trace()

    def _suggest(self, kind):
        active = self._element(self.selected_id)
        direction = np.array([1., 0., 0.])
        if active is None:
            return (-90. if kind == "source" else 0., 0., 42.), direction
        origin = np.asarray(active.position, dtype=float)
        previous = self.scene.elements[:self.scene.elements.index(active)]
        normal = np.asarray(frame(active)[2])
        if active.kind == "source":
            direction = normal
        elif previous:
            delta = origin - np.asarray(previous[-1].position)
            length = np.linalg.norm(delta)
            direction = delta / length if length > 1e-10 else direction
        else:
            direction = normal
        if kind == "source" or (active.kind == "camera" and kind != "camera"):
            # Add the source upstream, or insert an optic before an existing camera.
            distance = -80. if kind == "source" or not previous else -min(80., length / 2)
        else:
            distance = 80.
            if active.kind == "mirror":
                direction = direction - 2 * np.dot(direction, normal) * normal
        suggested = np.clip(origin + distance * direction, (-2000, -2000, 0), (2000, 2000, 2000))
        return tuple(float(v) for v in suggested), direction

    def add_element(self, kind, position=None):
        suggested, direction = self._suggest(kind)
        e = new_element(kind, tuple(position) if position is not None else suggested)
        if position is None:
            # New planar optics face the beam. Mirrors turn the beam 90° sideways.
            yaw = degrees(atan2(direction[1], direction[0]))
            if kind in ("mirror", "splitter"):
                tangent = np.array([-np.sin(np.deg2rad(yaw)), np.cos(np.deg2rad(yaw)), 0.])
                direction = (direction - tangent) / np.sqrt(2.)
                yaw = degrees(atan2(direction[1], direction[0]))
            pitch = degrees(atan2(direction[2], hypot(*direction[:2])))
            e = replace(e, yaw_deg=yaw, pitch_deg=pitch)
        self._change((*self.scene.elements, e), e.id)
        if position is None and self.selected_id == e.id:
            self.canvas.fit_scene()

    def remove_selected(self):
        if self.selected_id is None:
            return
        row = self.element_list.currentRow()
        kept = [e for e in self.scene.elements if e.id != self.selected_id]
        selected = kept[min(max(row, 0), len(kept) - 1)].id if kept else None
        self._change(kept, selected)

    def _list_selected(self, current, previous):
        if current:
            self.select_element(current.data(Qt.UserRole))

    def select_element(self, eid):
        e = self._element(eid)
        if e is None or self.selected_id == eid:
            return
        self.selected_id = eid
        self.element_list.blockSignals(True)
        self.element_list.setCurrentRow(self.scene.elements.index(e))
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
        self.selected_label.setText(f"{LABELS[e.kind]} · 属性" if e else "器件属性")
        if e is None:
            box.addWidget(_label("选中台面或列表中的器件，即可编辑位置、朝向和光学参数。", wrap=True))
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
            self.reading.setText("从左侧添加光源，或打开示例光路。")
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
        self.reading.setText("   ·   ".join(measurements) + (f"\n{result.message}" if result.message else ""))
        self.reading.setToolTip("光程为各段传播距离乘以介质折射率之和，光程差显示最长与最短之差。"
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
