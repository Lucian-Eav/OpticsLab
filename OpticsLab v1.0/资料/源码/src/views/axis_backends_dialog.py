"""Display registered application-optics calculators for a snapshot of the bench."""

from pathlib import Path

from PyQt5.QtCore import QObject, QRunnable, Qt, QThreadPool, pyqtSignal, pyqtSlot
from PyQt5.QtWidgets import (QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel,
                             QPlainTextEdit, QPushButton, QVBoxLayout)

from ..axis_backends import AnalysisRequest, AnalysisResult, registered_backends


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


class AxisBackendsDialog(QDialog):
    def __init__(self, parent, bench, camera_id=None):
        super().__init__(parent)
        self.bench = bench
        self.camera_id = camera_id
        self.backends = registered_backends()
        self.task = None
        self.setWindowTitle("应用光学分析")
        self.setWindowModality(Qt.WindowModal)
        self.resize(565, 465)
        layout = QVBoxLayout(self)
        self.selector = QComboBox()
        self.selector.setAccessibleName("光学计算器")
        for backend in self.backends:
            self.selector.addItem(backend.title)
        layout.addWidget(self.selector)
        self.description = QLabel()
        self.description.setWordWrap(True)
        layout.addWidget(self.description)
        row = QHBoxLayout()
        self.compute = QPushButton()
        self.compute.clicked.connect(lambda: self.start())
        self.file_button = QPushButton("选择镜头文件并计算…")
        self.file_button.clicked.connect(self.select_file)
        row.addWidget(self.compute)
        row.addWidget(self.file_button)
        row.addStretch()
        layout.addLayout(row)
        self.result_view = QPlainTextEdit()
        self.result_view.setReadOnly(True)
        self.result_view.setAccessibleName("光学分析结果")
        layout.addWidget(self.result_view, 1)
        close = QPushButton("关闭")
        close.clicked.connect(self.close)
        layout.addWidget(close, alignment=Qt.AlignRight)
        self.selector.currentIndexChanged.connect(self.select_backend)
        self.select_backend()

    def select_backend(self):
        backend = self.backends[self.selector.currentIndex()]
        self.description.setText(backend.description)
        self.compute.setText("检测本机 API 许可" if backend.key == "zemax" else "计算")
        self.file_button.setVisible(bool(backend.file_filter))
        self.result_view.clear()
        if backend.key == "abcd":
            self.start()

    def select_file(self):
        backend = self.backends[self.selector.currentIndex()]
        filename, _ = QFileDialog.getOpenFileName(self, "选择光学系统文件", "", backend.file_filter)
        if filename:
            self.start(Path(filename))

    def start(self, lens_file=None):
        if self.task is not None:
            return
        backend = self.backends[self.selector.currentIndex()]
        self.selector.setEnabled(False)
        self.compute.setEnabled(False)
        self.file_button.setEnabled(False)
        self.result_view.setPlainText("正在连接 OpticStudio…" if backend.key == "zemax" else "正在计算…")
        request = AnalysisRequest(self.bench, self.camera_id, lens_file)
        self.task = _Calculation(backend, request)
        self.task.signals.ready.connect(self.show_result, Qt.QueuedConnection)
        QThreadPool.globalInstance().start(self.task)

    @pyqtSlot(object)
    def show_result(self, result):
        self.task = None
        self.selector.setEnabled(True)
        self.compute.setEnabled(True)
        self.file_button.setEnabled(True)
        lines = [result.title, "", *(f"{label}　{value}" for label, value in result.metrics)]
        if result.metrics:
            lines.append("")
        lines.append(result.detail)
        self.result_view.setPlainText("\n".join(lines))


def show_backends(parent, bench, camera_id=None):
    """Open a nonblocking Qt dialog; external programs run only on explicit action."""
    dialog = AxisBackendsDialog(parent, bench, camera_id)
    dialog.setAttribute(Qt.WA_DeleteOnClose)
    dialog.show()
    return dialog
