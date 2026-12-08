"""Native interactive two-dimensional geometrical optics workbench."""
from dataclasses import replace
from pathlib import Path

from PyQt5.QtCore import QIODevice, QRect, QSaveFile, QSignalBlocker, Qt
from PyQt5.QtGui import QColor, QKeySequence, QPainter, QPen
from PyQt5.QtWidgets import (
    QAbstractSpinBox, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog,
    QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit, QMenu, QMessageBox,
    QPushButton, QScrollArea, QShortcut, QSizePolicy, QSpinBox, QVBoxLayout, QWidget,
)

from ..ray_model import (EXAMPLES, KINDS, MAX_FILE_BYTES, PARAMETERS, Scene,
                         element, example, validate)
from ..ray_trace import trace
from .ray_canvas import RayCanvas
from .workbench_chrome import BenchSplit, inspector_width, shell_styles


TIPS = {
    "ray": "单条有向光线，方向角从 +X 轴逆时针计量。",
    "point": "光线从同一点发出。可调发散全角和采样光线数。",
    "beam": "在指定束宽内均匀发出相互平行的光线。",
    "mirror": "两面均反射。方向角指定镜面的法线。",
    "lens": "理想近轴薄透镜。正焦距会聚，负焦距发散，方向角指定光轴。",
    "slab": "两面平行的均匀玻璃。方向角指定厚度方向，环境为空气。",
    "prism": "等腰三角形玻璃。方向角从底边指向顶点，环境为空气。",
    "screen": "吸收到达屏面的光线，沿屏面读出相对中心的位置。",
}


class ScreenFootprint(QWidget):
    """Actual geometric intersections along one screen, not wave intensity."""

    def __init__(self):
        super().__init__()
        self.screen = None
        self.hits = ()
        self.setFixedHeight(72)
        self.setAccessibleName('接收屏落点分布')

    def display(self, screen, hits):
        self.screen, self.hits = screen, hits
        self.setVisible(screen is not None)
        self.update()

    def paintEvent(self, event):
        if self.screen is None:
            return
        p = QPainter(self)
        p.fillRect(self.rect(), QColor('#111014'))
        p.setPen(QColor('#f0edf4'))
        p.drawText(12, 18, self.screen.name + ' · 光线落点')
        p.drawText(QRect(0, 1, self.width()-12, 22), Qt.AlignRight | Qt.AlignVCenter, f'接收 {len(self.hits)} 条')
        left, right, y = 30, self.width()-30, 40
        half = self.screen.size / 2
        p.setPen(QColor('#67616b'));p.drawLine(left,y,right,y)
        for fraction, title in ((0, f'−{half:g}'), (.5, '0 mm'), (1, f'+{half:g}')):
            x = round(left + fraction*(right-left));p.drawLine(x,y-3,x,y+3)
            p.drawText(QRect(x-30,y+5,60,20), Qt.AlignCenter, title)
        p.setPen(QPen(QColor('#e6c985'), 2))
        for hit in self.hits:
            x = round(left + (hit/self.screen.size+.5)*(right-left));p.drawLine(x,y-10,x,y+2)
COMPACT_NAMES = {"select": "选择", "ray": "单光线", "point": "点光源", "beam": "平行束",
                 "mirror": "平面镜", "lens": "薄透镜", "slab": "玻璃板",
                 "prism": "三棱镜", "screen": "接收屏"}
STYLE = """
QWidget#rayWorkbench, QWidget#rayHeader, QWidget#rayTools {background:#101014;}
QWidget#rayInspector, QWidget#rayForm, QScrollArea#rayScroll {background:#18171d; border:0;}
QComboBox#rayPicker, QLineEdit#rayName, QDoubleSpinBox[rayParam="true"], QSpinBox[rayParam="true"] {
    background:#100f14; color:#f4eff8; border:1px solid #45414b; border-radius:3px;
    font-size:12px; padding:2px 4px; min-height:20px;}
QLabel#rayHead {font-size:14px; font-weight:600; color:#f4eef9;}
QLabel#rayDim, QLabel#rayHint {font-size:11px; color:#b5acbd;}
QLabel#rayCaption {font-size:11px; color:#d4c8df;}
QLabel#rayData {font-size:12px; color:#ffe2a1;}
QCheckBox#rayExtensions {color:#d5c6e2; font-size:12px; spacing:4px;}
QFrame#rayRule {background:#37313d; border:none; max-height:1px;}
"""


def label(text="", name="rayDim"):
    widget = QLabel(text)
    widget.setObjectName(name)
    widget.setTextFormat(Qt.PlainText)
    return widget


def button(text, slot=None, tip=None):
    widget = QPushButton(text)
    widget.setCursor(Qt.PointingHandCursor)
    if slot:
        widget.clicked.connect(lambda _=False: slot())
    if tip:
        widget.setToolTip(tip)
    return widget


def horizontal(name, margins):
    row = QWidget()
    row.setObjectName(name)
    layout = QHBoxLayout(row)
    layout.setContentsMargins(*margins)
    layout.setSpacing(5)
    return row, layout


class RayWorkbench(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("rayWorkbench")
        self.setStyleSheet(shell_styles("rayWorkbench") + STYLE)
        self.scene = example("lens")
        self.saved = self.scene
        self.path = None
        self.selected_id = self.scene.elements[1].id
        self._past, self._future = [], []
        self._drag_start = None
        self._form_kind = None
        self.params = {}
        self.shortcuts = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        header, top = horizontal("rayHeader", (9, 5, 9, 2))
        self.scene_menu = button("")
        self.scene_menu.setStyleSheet('QPushButton {font-size:16px;font-weight:600;background:transparent;border:none;padding:2px 20px 2px 3px;}')
        self.scene_menu.setMaximumWidth(210)
        self.scene_menu.setAccessibleName("示例光路")
        self.scene_menu.setToolTip("切换可编辑的示例光路")
        menu = QMenu(self.scene_menu)
        for key, title in EXAMPLES.items():
            if key != "empty":
                menu.addAction(title, lambda _=False, k=key: self.load_example(k))
        self.scene_menu.setMenu(menu)
        top.addWidget(self.scene_menu)
        file_button = button("文件  ")
        file_menu = QMenu(file_button)
        for name, callback in (("新建空白光路", lambda: self.load_example("empty")),
                               ("打开光路…", self.open_file), ("保存光路", self.save),
                               ("光路另存为…", self.save_as)):
            file_menu.addAction(name, callback)
        file_button.setMenu(file_menu)
        top.addWidget(file_button)
        self.undo_button = button("撤销", self.undo, "撤销上一步（Ctrl+Z）")
        self.redo_button = button("重做", self.redo, "重做（Ctrl+Y）")
        top.addWidget(self.undo_button)
        top.addWidget(self.redo_button)
        self.extension_box = QCheckBox("反向延长线")
        self.extension_box.setObjectName("rayExtensions")
        self.extension_box.setToolTip("用虚线反向延长最后一次偏转后的光线")
        self.extension_box.toggled.connect(self._extensions)
        layout.addWidget(header)
        header.setAccessibleName("几何光学台工具")
        self.tool_picker = QComboBox()
        self.tool_picker.setAccessibleName("绘图工具")
        for key, name in COMPACT_NAMES.items():
            self.tool_picker.addItem(name, key)
            self.tool_picker.setItemData(self.tool_picker.count()-1, TIPS.get(key, "选择或移动元件"), Qt.ToolTipRole)
        self.tool_picker.currentIndexChanged.connect(lambda i: self.set_tool(self.tool_picker.itemData(i)))
        top.addStretch()
        top.addWidget(button("适应画布", lambda: self.canvas.fit(), "显示全部元件（Home）"))
        body = BenchSplit(Qt.Horizontal, inspector_width, '左右拖动，调整属性栏宽度')
        layout.addWidget(body, 1)
        self.canvas = RayCanvas()
        self.canvas.selected.connect(self.select)
        self.canvas.placed.connect(self.place)
        self.canvas.moved.connect(self._drag_update)
        self.canvas.edit_started.connect(self._begin_drag)
        self.canvas.edit_finished.connect(self._finish_drag)
        self.canvas.removed.connect(self.remove)
        self.canvas.cancelled.connect(lambda: self.set_tool("select"))
        stage = QWidget(); stack = QVBoxLayout(stage)
        stack.setContentsMargins(0,0,0,0);stack.setSpacing(0)
        stack.addWidget(self.canvas, 1)
        self.footprint = ScreenFootprint();stack.addWidget(self.footprint)
        body.addWidget(stage)
        body.addWidget(self._make_inspector())
        footer, status = horizontal("rayHeader", (9, 3, 9, 4))
        self.hint = label("", "rayHint")
        self.stats = label("", "rayData")
        status.addWidget(self.hint, 1)
        status.addWidget(self.stats)
        layout.addWidget(footer)
        for keys, action in (("Ctrl+Z", self.undo), ("Ctrl+Y", self.redo),
                             ("Ctrl+Shift+Z", self.redo), ("Ctrl+S", self.save),
                             ("Ctrl+O", self.open_file), ("Ctrl+N", lambda: self.load_example("empty")),
                             ("Escape", lambda: self.set_tool("select"))):
            shortcut = QShortcut(QKeySequence(keys), self)
            shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            shortcut.activated.connect(action)
            self.shortcuts.append(shortcut)
        self.set_tool("select")
        self._refresh()

    def _make_inspector(self):
        pane = QWidget()
        pane.setObjectName("rayInspector")
        pane.setMinimumWidth(215)
        lay = QVBoxLayout(pane)
        lay.setContentsMargins(10, 9, 9, 7)
        lay.setSpacing(5)
        tools = QHBoxLayout()
        tools.addWidget(label('绘图工具', 'rayCaption'))
        tools.addWidget(self.tool_picker, 1)
        lay.addLayout(tools)
        lay.addWidget(self.extension_box)
        heading = QHBoxLayout()
        heading.addWidget(label("元件属性", "rayHead"), 1)
        self.delete_button = button("删除", self.remove, "删除当前元件")
        heading.addWidget(self.delete_button)
        lay.addLayout(heading)
        self.picker = QComboBox()
        self.picker.setObjectName("rayPicker")
        self.picker.setAccessibleName("选择元件")
        self.picker.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.picker.currentIndexChanged.connect(lambda i: self.select(self.picker.itemData(i)))
        lay.addWidget(self.picker)
        self.scroll = QScrollArea()
        self.scroll.setObjectName("rayScroll")
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        lay.addWidget(self.scroll, 1)
        return pane

    def _build_fields(self, e):
        form = QWidget()
        form.setObjectName("rayForm")
        outer = QVBoxLayout(form)
        outer.setContentsMargins(0, 2, 3, 3)
        outer.setSpacing(7)
        self.params = {}
        self.name_field = self.screen_reading = None
        if e:
            fields = QFormLayout()
            fields.setContentsMargins(0, 0, 0, 0)
            fields.setHorizontalSpacing(4)
            fields.setVerticalSpacing(4)
            fields.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
            self.name_field = QLineEdit()
            self.name_field.setObjectName("rayName")
            self.name_field.setAccessibleName("元件名称")
            self.name_field.setMaxLength(48)
            self.name_field.editingFinished.connect(self._rename)
            fields.addRow(label("名称", "rayCaption"), self.name_field)
            for key in e.keys:
                spec = PARAMETERS[key]
                spin = QSpinBox() if key == "count" else QDoubleSpinBox()
                spin.setProperty("rayParam", True)
                if key != "count":
                    spin.setDecimals(3 if key == "index" else 2)
                spin.setRange(spec.minimum, spec.maximum)
                spin.setSingleStep(spec.step)
                spin.setSuffix(spec.unit)
                spin.setKeyboardTracking(False)
                spin.setButtonSymbols(QAbstractSpinBox.PlusMinus)
                spin.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
                spin.setAccessibleName(spec.label)
                spin.valueChanged.connect(lambda value, k=key: self._parameter(k, value))
                self.params[key] = spin
                title = spec.label
                if key == "size":
                    title = {"beam": "束宽", "prism": "底边长度", "slab": "板宽",
                             "mirror": "镜面长度", "screen": "屏长"}.get(e.kind, title)
                elif key == "thickness" and e.kind == "prism":
                    title = "三角形高"
                fields.addRow(label(title, "rayCaption"), spin)
            outer.addLayout(fields)
            if e.kind == "screen":
                self.screen_reading = label("", "rayData")
                self.screen_reading.setWordWrap(True)
                outer.addWidget(self.screen_reading)
        tip = label(TIPS[e.kind] if e else "点击画布上的元件，或从上方列表选择。")
        tip.setWordWrap(True)
        outer.addWidget(tip)
        outer.addStretch()
        self.scroll.setWidget(form)
        self._form_kind = e.kind if e else ""

    def _sync_inspector(self):
        e = self.scene.get(self.selected_id)
        with QSignalBlocker(self.picker):
            self.picker.clear()
            self.picker.addItem("选择元件…", None)
            for item in self.scene.elements:
                self.picker.addItem(item.name, item.id)
            self.picker.setCurrentIndex(max(0, self.picker.findData(self.selected_id)))
        self.delete_button.setEnabled(e is not None)
        if self._form_kind != (e.kind if e else ""):
            self._build_fields(e)
        if e:
            if self.name_field.text() != e.name:
                self.name_field.setText(e.name)
            for key, field in self.params.items():
                with QSignalBlocker(field):
                    field.setValue(getattr(e, key))
            if self.screen_reading is not None:
                hits = self.tracing.screen_hits[e.id]
                text = f"接收 {len(hits)} 条光线"
                if hits:
                    text += (f"\n中心偏移 {sum(hits) / len(hits):.2f} mm"
                             f"\n光斑跨度 {max(hits) - min(hits):.2f} mm")
                self.screen_reading.setText(text)

    def _refresh(self, retrace=True):
        if retrace:
            self.tracing = trace(self.scene)
        self.canvas.scene, self.canvas.tracing = self.scene, self.tracing
        self.canvas.selection = self.selected_id
        self.canvas.update()
        with QSignalBlocker(self.extension_box):
            self.extension_box.setChecked(self.scene.extensions)
        self.scene_menu.setText(self.scene.title[:20] + (" *  " if self.dirty else "  "))
        self.scene_menu.setToolTip(f"{self.scene.title} · 切换示例")
        self.undo_button.setEnabled(bool(self._past))
        self.redo_button.setEnabled(bool(self._future))
        hits = sum(len(v) for v in self.tracing.screen_hits.values())
        screens = [e for e in self.scene.elements if e.kind == 'screen']
        screen = next((e for e in screens if e.id == self.selected_id), next(iter(screens), None))
        self.footprint.display(screen, self.tracing.screen_hits.get(screen.id, ()) if screen else ())
        parts = [f"发射 {self.tracing.emitted}", f"接收 {hits}"]
        if self.tracing.tir:
            parts.append(f"全反射 {self.tracing.tir} 次")
        if self.tracing.truncated:
            parts.append(f"{self.tracing.truncated} 条达到追迹上限")
        self.stats.setText("  ·  ".join(parts))
        self._sync_inspector()

    def set_tool(self, kind):
        self.canvas.tool = None if kind == "select" else kind
        with QSignalBlocker(self.tool_picker):
            self.tool_picker.setCurrentIndex(self.tool_picker.findData(kind))
        self.canvas.setCursor(Qt.CrossCursor if self.canvas.tool else Qt.ArrowCursor)
        self.hint.setText(f"点击画布放置{KINDS[kind]}    Esc 取消" if self.canvas.tool else
                          "拖动元件移动  ·  拖圆柄旋转  ·  滚轮缩放")
        self.canvas.update()

    def select(self, ident):
        self.selected_id = ident if self.scene.get(ident) else None
        self._refresh(retrace=False)

    def place(self, kind, point):
        if not (-1000 <= point.real <= 1000 and -1000 <= point.imag <= 1000):
            self.hint.setText("可放置范围为 X、Y 各 ±1000 mm。")
            return
        names = {e.name for e in self.scene.elements}
        base = KINDS[kind]
        suffix = 2
        name = base
        while name in names:
            name = f"{base} {suffix}"
            suffix += 1
        added = element(kind, round(point.real, 2), round(point.imag, 2), name=name)
        if self._commit(replace(self.scene, elements=(*self.scene.elements, added)), added.id):
            self.set_tool("select")

    def remove(self):
        if self.scene.get(self.selected_id):
            items = tuple(e for e in self.scene.elements if e.id != self.selected_id)
            self._commit(replace(self.scene, elements=items), None)

    def _rename(self):
        e = self.scene.get(self.selected_id)
        if e and self.name_field is not None:
            name = self.name_field.text().strip()
            self._commit(self.scene.changed(replace(e, name=name)), e.id)

    def _parameter(self, key, value):
        e = self.scene.get(self.selected_id)
        if e and getattr(e, key) != value:
            if key == "focal" and abs(value) < .5:
                # A single step through zero switches the sign of a lens.
                value = -.5 if e.focal > 0 else .5
            self._commit(self.scene.changed(replace(e, **{key: value})), e.id)

    def _extensions(self, checked):
        self._commit(replace(self.scene, extensions=checked), self.selected_id)

    def _commit(self, next_scene, selection):
        try:
            validate(next_scene)
        except ValueError as exc:
            self.hint.setText(str(exc))
            self._refresh(retrace=False)
            return False
        if next_scene != self.scene:
            self._remember((self.scene, self.selected_id))
            self.scene, self.selected_id = next_scene, selection
            self._refresh()
        return True

    def _remember(self, state):
        self._past.append(state)
        self._past = self._past[-80:]
        self._future.clear()

    def _begin_drag(self):
        self._drag_start = (self.scene, self.selected_id)

    def _drag_update(self, e):
        if e != self.scene.get(e.id):
            self.scene = self.scene.changed(e)
            self._refresh()

    def _finish_drag(self):
        if self._drag_start and self._drag_start[0] != self.scene:
            self._remember(self._drag_start)
            self._refresh(retrace=False)
        self._drag_start = None

    def undo(self):
        if self._past:
            self._future.append((self.scene, self.selected_id))
            self.scene, self.selected_id = self._past.pop()
            self._refresh()

    def redo(self):
        if self._future:
            self._past.append((self.scene, self.selected_id))
            self.scene, self.selected_id = self._future.pop()
            self._refresh()

    @property
    def dirty(self):
        return self.scene != self.saved

    def may_close(self):
        if not self.dirty:
            return True
        box = QMessageBox(self)
        box.setWindowTitle("几何光路")
        box.setText("当前几何光路有未保存的修改。")
        save = box.addButton("保存", QMessageBox.AcceptRole)
        discard = box.addButton("放弃修改", QMessageBox.DestructiveRole)
        cancel = box.addButton("取消", QMessageBox.RejectRole)
        box.setDefaultButton(save)
        box.setEscapeButton(cancel)
        box.exec_()
        return self.save() if box.clickedButton() == save else box.clickedButton() == discard

    def _install(self, scene, path=None):
        self.scene = self.saved = scene
        self.path = Path(path) if path else None
        first = next((e for e in scene.elements if e.kind in ("lens", "slab", "prism", "mirror")),
                     scene.elements[0] if scene.elements else None)
        self.selected_id = first.id if first else None
        self._past.clear()
        self._future.clear()
        self._drag_start = self.canvas.drag = None
        self.set_tool("select")
        self._refresh()
        self.canvas.fit()

    def load_example(self, key):
        scene = example(key)
        if self.may_close():
            self._install(scene)
            return True
        return False

    def open_file(self):
        name, _ = QFileDialog.getOpenFileName(self, "打开几何光路", "", "几何光路 (*.json)")
        if name:
            self.open_path(name)

    def open_path(self, path):
        try:
            with Path(path).open("rb") as handle:
                data = handle.read(MAX_FILE_BYTES + 1)
            if len(data) > MAX_FILE_BYTES:
                raise ValueError("光路文件过大。")
            scene = Scene.from_json(data.decode("utf-8-sig"))
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "无法打开光路", str(exc))
            return False
        if self.may_close():
            self._install(scene, path)
            return True
        return False

    def save(self):
        return self.save_path(self.path) if self.path else self.save_as()

    def save_as(self):
        name, _ = QFileDialog.getSaveFileName(self, "保存几何光路", str(self.path or "几何光路.json"),
                                               "几何光路 (*.json)")
        if not name:
            return False
        return self.save_path(name if name.lower().endswith(".json") else name + ".json")

    def save_path(self, path):
        try:
            data = self.scene.to_json().encode("utf-8")
            out = QSaveFile(str(path))
            if not out.open(QIODevice.WriteOnly) or out.write(data) != len(data) or not out.commit():
                raise OSError(out.errorString())
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "无法保存光路", str(exc))
            return False
        self.saved, self.path = self.scene, Path(path)
        self._refresh(retrace=False)
        return True
