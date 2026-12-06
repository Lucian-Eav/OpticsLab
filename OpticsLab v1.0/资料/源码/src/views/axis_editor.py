"""Editable, single-axis optical workbench. All UI positions are in millimeters."""

from dataclasses import replace
from pathlib import Path

from PyQt5.QtCore import QIODevice, QObject, QRunnable, QSaveFile, QThreadPool, QTimer, Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QComboBox, QDoubleSpinBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel,
    QListWidget, QListWidgetItem, QMenu, QMessageBox, QPushButton, QScrollArea,
    QSizePolicy, QVBoxLayout, QWidget,
)

from ..axis_backends import focus_image
from ..axis_model import Bench, LABELS, MAX_JSON_CHARS, PRESETS, SPECS, Z_MAX_MM, Z_MIN_MM, new_element, validate
from ..axis_wave import solve_wave
from .axis_canvas import AxisRail, CameraField


SHORT_NAMES = {
    "source": "光源", "object": "物面", "lens": "薄透镜", "aperture": "圆孔",
    "slit": "单缝", "double_slit": "双缝", "grating": "光栅", "polarizer": "偏振片",
    "waveplate": "波片", "camera": "相机",
}

STYLE = """
QWidget#axisEditor { background: #09090b; }
QFrame#axisCard { background: #131215; border: 1px solid #353038; border-radius: 7px; }
QLabel#axisTitle { font-size: 23px; font-weight: 600; }
QLabel#axisHeading { font-size: 15px; font-weight: 600; }
QLabel#axisCaption { color: #b9b1c1; font-size: 12px; }
QLabel#axisStatus { color: #c8b3de; font-size: 12px; }
QWidget#axisEditor QPushButton { padding: 4px 8px; min-height: 19px; font-size: 13px; }
QPushButton#axisTile { background: #25202c; border-color: #48394e; text-align: left; }
QPushButton#axisTile:hover { background: #3c2a4b; border-color: #a77ac4; }
QPushButton#axisTile:disabled { color: #9b92a1; background: #1a181d; border-color: #342d38; }
QWidget#axisEditor QListWidget { border: none; background: #101013; padding: 1px; }
QWidget#axisEditor QListWidget::item { padding: 5px 3px; font-size: 12px; }
QWidget#axisEditor QListWidget::item:selected { background: #392b46; }
QWidget#axisEditor QComboBox, QWidget#axisEditor QDoubleSpinBox {
    min-height: 19px; padding: 3px 6px; font-size: 13px;
}
QWidget#axisParams { background: #131215; }
"""


def _label(text, role="axisCaption", wrap=False):
    label = QLabel(text)
    label.setTextFormat(Qt.PlainText)
    label.setObjectName(role)
    label.setWordWrap(wrap)
    return label


def _button(text, action=None):
    button = QPushButton(text)
    button.setCursor(Qt.PointingHandCursor)
    if action:
        button.clicked.connect(lambda checked=False: action())
    return button


def _card():
    frame = QFrame()
    frame.setObjectName("axisCard")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(10, 9, 10, 10)
    layout.setSpacing(7)
    return frame, layout


class _Signals(QObject):
    finished = pyqtSignal(int, object, object, str)


class _Calculation(QRunnable):
    def __init__(self, revision, bench, camera_id):
        super().__init__()
        self.revision = revision
        self.bench = bench
        self.camera_id = camera_id
        self.signals = _Signals()

    def run(self):
        result, focus, error = None, None, ""
        try:
            result = solve_wave(self.bench, self.camera_id)
            focus = focus_image(self.bench, self.camera_id)
        except Exception as exc:
            error = str(exc) or type(exc).__name__
        self.signals.finished.emit(self.revision, result, focus, error)


class AxisEditor(QWidget):
    def __init__(self, open_library, open_backends=None, open_space=None):
        super().__init__()
        self.setObjectName("axisEditor")
        self.setStyleSheet(STYLE)
        self.bench = Bench()
        self.selected_id = self.camera_id = None
        self._path = None
        self._name = "未命名光路"
        self._dirty = False
        self._revision = 0
        self._running = False
        self._focus = None
        self._last_wave = None
        self.controls = {}
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(65)
        self._timer.timeout.connect(self._calculate)

        root = QVBoxLayout(self)
        root.setContentsMargins(12, 9, 12, 7)
        root.setSpacing(8)
        header = QHBoxLayout()
        header.addWidget(_label("同轴光学台", "axisTitle"))
        header.addSpacing(4)
        for title, handler in (("新建", self.new_file), ("打开", self.open_file), ("保存", self.save_file)):
            header.addWidget(_button(title, handler))
        self.preset_button = _button("预设")
        menu = QMenu(self.preset_button)
        for name in PRESETS:
            menu.addAction(name, lambda checked=False, name=name: self.load_preset(name))
        self.preset_button.setMenu(menu)
        header.addWidget(self.preset_button)
        header.addStretch()
        if open_space:
            header.addWidget(_button("三维自由搭建", open_space))
        if open_backends:
            header.addWidget(_button("应用光学 / Zemax", open_backends))
        header.addWidget(_button("实验库", open_library))
        root.addLayout(header)
        columns = QHBoxLayout()
        columns.setSpacing(8)
        root.addLayout(columns, 1)

        palette, palette_box = _card()
        palette.setFixedWidth(167)
        columns.addWidget(palette)
        palette_box.addWidget(_label("添加器件", "axisHeading"))
        tiles = QGridLayout()
        tiles.setSpacing(4)
        self.tiles = {}
        for i, kind in enumerate(SPECS):
            tile = _button(SHORT_NAMES.get(kind, LABELS[kind]), lambda kind=kind: self.add_element(kind))
            tile.setObjectName("axisTile")
            tile.setToolTip(f"添加{LABELS[kind]}")
            tile.setAccessibleName(f"添加{LABELS[kind]}")
            tiles.addWidget(tile, i // 2, i % 2)
            self.tiles[kind] = tile
        palette_box.addLayout(tiles)
        palette_box.addSpacing(5)
        palette_box.addWidget(_label("光路器件", "axisHeading"))
        self.element_list = QListWidget()
        self.element_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.element_list.setAccessibleName("按光轴位置排列的器件")
        self.element_list.currentItemChanged.connect(self._list_selected)
        palette_box.addWidget(self.element_list, 1)
        palette_box.addWidget(_label("列表编号对应光轴标记", wrap=True))

        center = QVBoxLayout()
        center.setSpacing(8)
        columns.addLayout(center, 1)
        rail_card, rail_box = _card()
        rail_head = QHBoxLayout()
        rail_head.addWidget(_label("光轴", "axisHeading"))
        self.doc_label = _label("")
        self.doc_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        rail_head.addWidget(self.doc_label, 1)
        rail_head.addWidget(_label("z / mm  →"))
        rail_box.addLayout(rail_head)
        self.rail = AxisRail()
        self.rail.selected.connect(self.select_element)
        self.rail.moved.connect(self.move_element)
        rail_box.addWidget(self.rail, 1)
        center.addWidget(rail_card, 2)

        field_card, field_box = _card()
        field_head = QHBoxLayout()
        field_head.addWidget(_label("CMOS 光强", "axisHeading"))
        field_head.addStretch()
        self.cameras = QComboBox()
        self.cameras.setAccessibleName("选择探测面")
        self.cameras.setMinimumWidth(155)
        self.cameras.currentIndexChanged.connect(self._choose_camera)
        field_head.addWidget(self.cameras)
        field_box.addLayout(field_head)
        self.field = CameraField()
        field_box.addWidget(self.field, 1)
        self.reading = _label("", wrap=True)
        field_box.addWidget(self.reading)
        center.addWidget(field_card, 3)

        inspector, inspector_box = _card()
        inspector.setFixedWidth(195)
        columns.addWidget(inspector)
        inspector_box.addWidget(_label("器件参数", "axisHeading"))
        self.selected_label = _label("未选择器件")
        inspector_box.addWidget(self.selected_label)
        self.param_scroll = QScrollArea()
        self.param_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.param_scroll.setWidgetResizable(True)
        inspector_box.addWidget(self.param_scroll, 1)
        inspector_box.addWidget(_label("相机灰度"))
        self.exposure = QComboBox()
        self.exposure.addItems(("固定曝光 · 入射峰值", "自动曝光 · 当前峰值"))
        self.exposure.setAccessibleName("相机灰度标度")
        self.exposure.currentIndexChanged.connect(self._render_wave)
        inspector_box.addWidget(self.exposure)
        self.focus_label = _label("", wrap=True)
        self.focus_label.setMinimumHeight(self.focus_label.fontMetrics().lineSpacing() * 2 + 6)
        inspector_box.addWidget(self.focus_label)
        self.focus_button = _button("将 CMOS 移到像面", self.align_camera)
        self.focus_button.setToolTip("把当前探测面移到近轴几何光学的实像位置。")
        inspector_box.addWidget(self.focus_button)
        self.remove_button = _button("移除所选器件", self.remove_selected)
        inspector_box.addWidget(self.remove_button)

        self.status = _label("", "axisStatus")
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        self.set_bench(Bench())

    def _element(self, element_id):
        return next((e for e in self.bench.elements if e.id == element_id), None)

    def _ordered(self):
        return self.bench.ordered()

    def set_bench(self, bench, name="未命名光路", path=None):
        """Install a whole validated document, as used by Open/New/Preset."""
        validate(bench)
        self.bench = bench
        ordered = self._ordered()
        self.camera_id = next((e.id for e in reversed(ordered) if e.kind == "camera"), None)
        self.selected_id = self.camera_id or (ordered[0].id if ordered else None)
        self._path = Path(path) if path else None
        self._name = name
        self._dirty = False
        self._last_wave = None
        self.status.setText("拖动器件，或在右侧输入精确位置。" if ordered else "点击器件开始搭建，或从预设打开一条光路。")
        self._sync_bench(True)

    def _caption(self):
        self.doc_label.setText(self._name + (" *" if self._dirty else ""))
        self.doc_label.setToolTip(str(self._path or self._name))

    def _sync_bench(self, rebuild_params=False):
        self._caption()
        ordered = self._ordered()
        kinds = {e.kind for e in ordered}
        for kind in ("source", "object"):
            self.tiles[kind].setEnabled(kind not in kinds)
        self.rail.set_state(ordered, self.selected_id)
        self.element_list.blockSignals(True)
        self.cameras.blockSignals(True)
        self.element_list.clear()
        self.cameras.clear()
        for index, e in enumerate(ordered, 1):
            title = f"{index:02d}  {SHORT_NAMES.get(e.kind, LABELS[e.kind])}  {e.z_mm:g}"
            item = QListWidgetItem(title)
            item.setData(Qt.UserRole, e.id)
            item.setToolTip(f"{LABELS[e.kind]}  ·  z = {e.z_mm:g} mm")
            self.element_list.addItem(item)
            if e.id == self.selected_id:
                self.element_list.setCurrentItem(item)
            if e.kind == "camera":
                self.cameras.addItem(f"{index:02d} · {e.z_mm:g} mm", e.id)
        if self.cameras.count():
            choice = self.cameras.findData(self.camera_id)
            self.cameras.setCurrentIndex(choice if choice >= 0 else self.cameras.count() - 1)
            self.camera_id = self.cameras.currentData()
        else:
            self.camera_id = None
            self.cameras.addItem("无探测面", None)
        self.cameras.setEnabled(self.camera_id is not None)
        self.exposure.setEnabled(self.camera_id is not None)
        self.element_list.blockSignals(False)
        self.cameras.blockSignals(False)
        if rebuild_params:
            self._build_parameters()
        else:
            self._sync_controls()
        self.remove_button.setEnabled(self.selected_id is not None)
        self._request_calculation()

    def _change(self, elements, selection=None):
        bench = Bench(tuple(elements))
        try:
            validate(bench)
        except ValueError as exc:
            self.status.setText(str(exc))
            self._sync_controls()
            return
        self.bench = bench
        changed_selection = selection != self.selected_id
        self.selected_id = selection
        self._dirty = True
        self._sync_bench(changed_selection)

    def add_element(self, kind):
        ordered = self._ordered()
        active = self._element(self.selected_id)
        if not ordered or kind == "source":
            z = min(0.0, ordered[0].z_mm) if ordered else 0.0
        elif active and active.kind == "camera" and kind != "camera":
            previous = [e.z_mm for e in ordered if e.z_mm < active.z_mm]
            z = ((previous[-1] if previous else active.z_mm - 50) + active.z_mm) / 2
        elif active:
            following = [e.z_mm for e in ordered if e.z_mm > active.z_mm]
            z = (following[0] + active.z_mm) / 2 if following else active.z_mm + 50
        else:
            z = ordered[-1].z_mm + 50
        element = new_element(kind, round(max(Z_MIN_MM, min(Z_MAX_MM, z)), 2))
        self._change((*self.bench.elements, element), element.id)
        if kind == "camera" and self.selected_id == element.id:
            self.cameras.setCurrentIndex(self.cameras.findData(element.id))

    def remove_selected(self):
        if self.selected_id is None:
            return
        kept = tuple(e for e in self.bench.elements if e.id != self.selected_id)
        selection = kept[-1].id if kept else None
        self._change(kept, selection)

    def _list_selected(self, item, previous):
        if item is not None:
            self.select_element(item.data(Qt.UserRole))

    def select_element(self, element_id):
        element = self._element(element_id)
        if element is None or element.id == self.selected_id:
            return
        self.selected_id = element_id
        if element.kind == "camera" and self.camera_id != element_id:
            self.cameras.setCurrentIndex(self.cameras.findData(element_id))
        self.rail.set_state(self._ordered(), element_id)
        self.element_list.blockSignals(True)
        for row in range(self.element_list.count()):
            if self.element_list.item(row).data(Qt.UserRole) == element_id:
                self.element_list.setCurrentRow(row)
                break
        self.element_list.blockSignals(False)
        self._build_parameters()

    def _choose_camera(self, index):
        self.camera_id = self.cameras.itemData(index)
        self.select_element(self.camera_id)
        self._request_calculation()

    def _build_parameters(self):
        self.controls.clear()
        body = QWidget()
        body.setObjectName("axisParams")
        box = QVBoxLayout(body)
        box.setSpacing(5)
        box.setContentsMargins(0, 0, 4, 0)
        e = self._element(self.selected_id)
        self.selected_label.setText(LABELS[e.kind] if e else "未选择器件")
        if e:
            box.addWidget(_label("光轴位置 z / mm"))
            z = self._spin(Z_MIN_MM, Z_MAX_MM, 1, 2, e.z_mm)
            box.addWidget(z)
            self.controls["z_mm"] = z
            z.valueChanged.connect(lambda value, eid=e.id: self.move_element(eid, value))
            for spec in SPECS[e.kind]:
                title = spec.label + (f" / {spec.unit}" if spec.unit else "")
                box.addWidget(_label(title, wrap=True))
                if spec.choices:
                    control = QComboBox()
                    control.addItems(spec.choices)
                    control.setMinimumWidth(0)
                    control.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
                    control.setCurrentIndex(int(e.params[spec.key]))
                    signal = control.currentIndexChanged
                else:
                    control = self._spin(spec.low, spec.high, spec.step, spec.decimals, e.params[spec.key])
                    signal = control.valueChanged
                control.setAccessibleName(title)
                box.addWidget(control)
                self.controls[spec.key] = control
                signal.connect(lambda value, key=spec.key, eid=e.id: self._edit_param(eid, key, value))
            z.setAccessibleName("光轴位置 z / mm")
        else:
            box.addWidget(_label("从左侧添加器件，或选择光轴上的器件。", wrap=True))
        box.addStretch()
        self.param_scroll.setWidget(body)

    @staticmethod
    def _spin(low, high, step, decimals, value):
        spin = QDoubleSpinBox()
        spin.setDecimals(decimals)
        spin.setRange(low, high)
        spin.setSingleStep(step)
        spin.setKeyboardTracking(False)
        spin.setValue(value)
        return spin

    def _sync_controls(self):
        e = self._element(self.selected_id)
        if e is None:
            return
        for key, control in self.controls.items():
            value = e.z_mm if key == "z_mm" else e.params[key]
            control.blockSignals(True)
            if isinstance(control, QComboBox):
                control.setCurrentIndex(int(value))
            else:
                control.setValue(value)
            control.blockSignals(False)

    def _replace_element(self, e):
        self._change((e if old.id == e.id else old for old in self.bench.elements), self.selected_id)

    def move_element(self, element_id, z_mm):
        e = self._element(element_id)
        z_mm = max(Z_MIN_MM, min(Z_MAX_MM, z_mm))
        if e is not None and e.z_mm != z_mm:
            self._replace_element(replace(e, z_mm=z_mm))

    def _edit_param(self, element_id, key, value):
        e = self._element(element_id)
        if e is not None and e.params[key] != value:
            self._replace_element(replace(e, params={**e.params, key: value}))

    def _request_calculation(self):
        self._revision += 1
        self._focus = None
        self.focus_button.setEnabled(False)
        self.focus_label.setText("")
        if self.camera_id is None:
            self._timer.stop()
            self._last_wave = None
            self.field.clear("添加 CMOS 探测面后查看光强分布。")
            self.reading.setText("光强图与中心行剖面")
        else:
            if self._last_wave is None or self._last_wave.camera_id != self.camera_id:
                self._last_wave = None
                self.field.clear("正在计算当前探测面…")
            self.reading.setText("正在更新光场…")
            if not self._running and not self._timer.isActive():
                self._timer.start(65)

    def _calculate(self):
        if self._running or self.camera_id is None:
            return
        self._running = True
        job = _Calculation(self._revision, self.bench, self.camera_id)
        job.signals.finished.connect(self._calculated, Qt.QueuedConnection)
        QThreadPool.globalInstance().start(job)

    def _calculated(self, revision, result, focus, error):
        self._running = False
        if revision != self._revision:
            # During a long drag show completed frames from this detector while
            # the worker advances to the latest position. Never reuse old focus.
            if result is not None and result.intensity is not None and result.camera_id == self.camera_id:
                self._last_wave = result
                self._render_wave()
                self.reading.setText("正在更新光场…")
            if self.camera_id and not self._timer.isActive():
                self._timer.start(1)
            return
        if error:
            self.field.clear("无法计算当前光路")
            self.reading.setText(error)
            return
        self._last_wave = result
        self._render_wave()
        self._focus = focus
        if focus is not None:
            z, magnification = focus
            camera_z = self._element(self.camera_id).z_mm
            last_lens = max(e.z_mm for e in self.bench.elements if e.kind == "lens" and e.z_mm <= camera_z)
            real = z >= last_lens
            title = "近轴像面" if real else "近轴虚像"
            self.focus_label.setText(f"{title} z = {z:.2f} mm\n横向放大率 {magnification:+.3g}")
            self.focus_button.setEnabled(real and Z_MIN_MM <= z <= Z_MAX_MM)
        elif any(e.kind == "object" for e in self.bench.elements):
            self.focus_label.setText("当前光路没有可对齐的实像面。")

    def _render_wave(self):
        result = self._last_wave
        if result is None:
            return
        autoscale = self.exposure.currentIndex() == 1
        self.field.set_result(result, autoscale)
        if result.intensity is None:
            self.reading.setText("检查光源和探测面的位置。")
        else:
            reference = "Imax" if autoscale else "I₀"
            metrics = (
                f"探测功率 / 入射功率 {result.transmission:.2%}   ·   峰值 I / I₀ {self.field.peak:.3g}"
                f"   ·   灰度 √(I / {reference})"
            )
            self.reading.setText(metrics + ("\n" + result.message if result.message else ""))
            self.reading.setToolTip("I₀ 为光源中心入射光强。超过曝光上限的像素显示为白色。")

    def align_camera(self):
        if self._focus is not None and self.camera_id and self.focus_button.isEnabled():
            z = self._focus[0]
            self.select_element(self.camera_id)
            self.move_element(self.camera_id, round(z, 2))

    def _may_replace(self):
        if not self._dirty:
            return True
        response = QMessageBox.question(
            self, "保存光路", "是否保存当前光路的修改？",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Cancel,
        )
        return response == QMessageBox.Discard or (response == QMessageBox.Save and self.save_file())

    def new_file(self):
        if self._may_replace():
            self.set_bench(Bench())

    def load_preset(self, name):
        if self._may_replace():
            self.set_bench(PRESETS[name](), name)

    def open_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "打开光路", "", "光路文件 (*.json);;所有文件 (*)")
        if path:
            try:
                with Path(path).open(encoding="utf-8-sig") as stream:
                    bench = Bench.from_json(stream.read(MAX_JSON_CHARS + 1))
                if self._may_replace():
                    self.set_bench(bench, Path(path).stem, path)
            except (ValueError, OSError) as exc:
                QMessageBox.warning(self, "无法打开光路", str(exc))

    def save_file(self):
        path = self._path
        if path is None:
            name, _ = QFileDialog.getSaveFileName(self, "保存光路", self._name + ".json", "光路文件 (*.json)")
            if not name:
                return False
            path = Path(name)
            if not path.suffix:
                path = path.with_suffix(".json")
        target = QSaveFile(str(path))
        data = self.bench.to_json().encode("utf-8")
        if not target.open(QIODevice.WriteOnly) or target.write(data) != len(data) or not target.commit():
            QMessageBox.warning(self, "无法保存光路", target.errorString())
            return False
        self._path, self._name, self._dirty = path, path.stem, False
        self._caption()
        self.status.setText(f"已保存到 {path}")
        return True
