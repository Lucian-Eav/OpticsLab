"""Applied optics workspace. Each calculator owns its inputs and results."""

from pathlib import Path

from PyQt5.QtCore import QObject, QRunnable, Qt, QThreadPool, pyqtSignal, pyqtSlot
from PyQt5.QtWidgets import (QComboBox, QFileDialog, QHBoxLayout, QLabel,
                             QPlainTextEdit, QPushButton, QStackedWidget, QVBoxLayout, QWidget)

from ..axis_backends import AnalysisRequest, AnalysisResult, registered_backends
from ..axis_model import Bench, imaging
from .ray_workbench import RayWorkbench


class _Signals(QObject):
    ready = pyqtSignal(object)


class _Calculation(QRunnable):
    def __init__(self, backend, request):
        super().__init__()
        self.backend = backend
        self.request = request
        self.signals = _Signals()

    def run(self):
        try:
            result = self.backend.calculate(self.request)
            if not isinstance(result, AnalysisResult):
                raise TypeError("计算器应返回 AnalysisResult。")
        except Exception as exc:
            result = AnalysisResult("计算未完成", str(exc))
        self.signals.ready.emit(result)


class CalculatorPage(QWidget):
    def __init__(self, backend, snapshot):
        super().__init__()
        self.backend = backend
        self.snapshot = snapshot
        self.bench = imaging() if backend.uses_bench else Bench()
        self.camera_id = None
        self.task = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 24, 26, 24)
        layout.setSpacing(14)
        title = QLabel(backend.title)
        title.setObjectName("lessonTitle")
        layout.addWidget(title)
        description = QLabel(backend.description)
        description.setWordWrap(True)
        layout.addWidget(description)
        self.actions = QWidget()
        controls = QVBoxLayout(self.actions)
        controls.setContentsMargins(0, 0, 0, 0)
        if backend.uses_bench:
            self.source = QLabel("光路来源　单透镜成像示例")
            self.source.setTextFormat(Qt.PlainText)
            controls.addWidget(self.source)
        row = QHBoxLayout()
        self.compute = QPushButton("检测本机 API 许可" if backend.key == "zemax" else "计算")
        self.compute.clicked.connect(lambda: self.start())
        row.addWidget(self.compute)
        if backend.file_filter:
            choose_file = QPushButton("选择镜头文件并计算…")
            choose_file.clicked.connect(self.select_file)
            row.addWidget(choose_file)
        if backend.uses_bench:
            self.import_button = QPushButton("导入当前二维光路")
            self.import_button.clicked.connect(self.import_axis)
            row.addWidget(self.import_button)
        row.addStretch()
        controls.addLayout(row)
        layout.addWidget(self.actions)
        self.result_view = QPlainTextEdit()
        self.result_view.setReadOnly(True)
        self.result_view.setAccessibleName("光学分析结果")
        self.result_view.setPlaceholderText("计算结果")
        layout.addWidget(self.result_view, 1)

    def import_axis(self):
        self.bench, self.camera_id, name = self.snapshot()
        self.source.setText(f"光路来源　二维同轴台 · {name}（副本）")
        self.start()

    def select_file(self):
        filename, _ = QFileDialog.getOpenFileName(self, "选择光学系统文件", "", self.backend.file_filter)
        if filename:
            self.start(Path(filename))

    def start(self, lens_file=None):
        if self.task is not None:
            return
        self.actions.setEnabled(False)
        self.result_view.setPlainText("正在连接 OpticStudio…" if self.backend.key == "zemax" else "正在计算…")
        request = AnalysisRequest(self.bench, self.camera_id, lens_file)
        self.task = _Calculation(self.backend, request)
        self.task.signals.ready.connect(self.show_result, Qt.QueuedConnection)
        QThreadPool.globalInstance().start(self.task)

    @pyqtSlot(object)
    def show_result(self, result):
        self.task = None
        self.actions.setEnabled(True)
        lines = [result.title, "", *(f"{label}　{value}" for label, value in result.metrics)]
        if result.metrics:
            lines.append("")
        lines.append(result.detail)
        self.result_view.setPlainText("\n".join(lines))


class AppliedOpticsPage(QWidget):
    def __init__(self, snapshot, navigation):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        tabs = QHBoxLayout(navigation)
        tabs.setContentsMargins(0, 0, 0, 0)
        tabs.setSpacing(5)
        navigation.setAccessibleName("应用光学工具")
        self.tools = QComboBox();self.tools.setAccessibleName('应用光学工作台');tabs.addWidget(self.tools)
        self.pages = QStackedWidget()
        layout.addWidget(self.pages, 1)
        self.ray_bench = RayWorkbench()
        def add_tool(key, title, page):
            self.pages.addWidget(page)
            self.tools.addItem(title,key)
        add_tool("ray", "几何光学台", self.ray_bench)
        for backend in registered_backends():
            add_tool(backend.key, backend.title, CalculatorPage(backend, snapshot))
        self.tools.currentIndexChanged.connect(self.pages.setCurrentIndex)
