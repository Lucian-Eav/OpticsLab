"""Non-modal local assistant for the free-space workbench."""
from PyQt5.QtCore import QObject, QRunnable, QThreadPool, QTimer, pyqtSignal
from PyQt5.QtWidgets import (QApplication, QDialog, QHBoxLayout, QLabel, QLineEdit,
                             QPlainTextEdit, QPushButton, QVBoxLayout)

from ..assistant_bench import detector_reading, messages, propose
from ..assistant_runtime import LocalAssistant
from ..local_model import install, installed


class JobSignals(QObject):
    status = pyqtSignal(str)
    finished = pyqtSignal(object, str)


class Job(QRunnable):
    def __init__(self, action):
        super().__init__()
        self.action = action
        self.signals = JobSignals()

    def run(self):
        try:
            result = self.action(self.signals.status.emit)
        except Exception as exc:
            self.signals.finished.emit(None, str(exc))
        else:
            self.signals.finished.emit(result, "")


class AssistantDialog(QDialog):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor
        self.setWindowTitle("光学实验助手")
        self.resize(560, 445)
        self.runtime = LocalAssistant()
        QApplication.instance().aboutToQuit.connect(self.runtime.close)
        self.history = []
        self.pending = self.undo_state = self.job = None
        self.readout_timer = QTimer(self)
        self.readout_timer.setInterval(100)
        self.readout_timer.timeout.connect(self.show_readout)
        box = QVBoxLayout(self)
        self.transcript = QPlainTextEdit(readOnly=True)
        self.transcript.setPlaceholderText("试试「帮我搭一个 532 nm 的双缝实验」，或问「为什么改变缝距会影响条纹？」")
        self.transcript.setAccessibleName("实验对话")
        box.addWidget(self.transcript, 1)
        self.status = QLabel()
        self.status.setWordWrap(True)
        box.addWidget(self.status)
        row = QHBoxLayout()
        self.input = QLineEdit()
        self.input.setPlaceholderText("描述想搭的光路、要改的参数，或询问当前读数…")
        self.input.setMaxLength(1600)
        self.send = QPushButton("发送")
        self.input.returnPressed.connect(self.ask)
        self.send.clicked.connect(self.ask)
        row.addWidget(self.input, 1)
        row.addWidget(self.send)
        box.addLayout(row)
        row = QHBoxLayout()
        self.setup = QPushButton("安装本地模型（2.5 GB）")
        self.setup.clicked.connect(self.setup_model)
        self.apply = QPushButton("应用到实验台")
        self.apply.clicked.connect(self.apply_plan)
        self.undo = QPushButton("撤销上次应用")
        self.undo.clicked.connect(self.undo_last)
        self.clear = QPushButton("新对话")
        self.clear.clicked.connect(self.clear_chat)
        for button in (self.setup, self.apply, self.undo, self.clear):
            button.setAutoDefault(False)
            row.addWidget(button)
        box.addLayout(row)
        self.refresh()

    def refresh(self):
        ready = installed()
        self.setup.setVisible(not ready)
        self.setup.setEnabled(not self.job)
        self.send.setEnabled(ready and not self.job)
        self.apply.setEnabled(self.pending is not None and not self.job)
        self.undo.setEnabled(self.undo_state is not None and not self.job)
        self.clear.setEnabled(not self.job)
        self.status.setText("Qwen3-4B · 本机推理" if ready else "首次使用需下载模型，安装完成后可离线对话。")

    def clear_chat(self):
        self.history.clear()
        self.pending = None
        self.readout_timer.stop()
        self.transcript.clear()
        self.refresh()

    def run_job(self, action, done):
        job = Job(action)
        self.job = job
        self.refresh()
        job.signals.status.connect(self.status.setText)
        job.signals.finished.connect(done)
        QThreadPool.globalInstance().start(job)

    def setup_model(self):
        self.run_job(install, self.finish_setup)

    def finish_setup(self, _, error):
        self.job = None
        self.refresh()
        if error:
            self.status.setText("安装未完成，可重新安装：" + error)

    def ask(self):
        question = self.input.text().strip()
        if not question or self.job or not installed():
            return
        e = self.editor
        self.request_scene = e.scene
        self.request_selected = e.selected_id
        self.request_revision = e._revision
        self.question = question
        self.pending = None
        reading = detector_reading(e._result if e._result_revision == e._revision else None)
        prompt = messages(question, e.scene, e.selected_id, reading, self.history)
        self.transcript.appendPlainText(f"你　{question}")
        self.input.clear()
        self.run_job(lambda progress: self.runtime.complete(prompt, progress), self.finish_answer)

    def finish_answer(self, plan, error):
        self.job = None
        if not error:
            try:
                candidate, notes = propose(self.request_scene, plan, self.request_selected)
                if notes and self.editor._revision != self.request_revision:
                    raise ValueError("等待回复时台面已改变，请根据当前光路重新提问。")
                if notes:
                    self.pending = (candidate, self.request_revision)
                text = plan["reply"]
                self.transcript.appendPlainText("助手　" + text)
                if notes:
                    self.transcript.appendPlainText("待应用\n" + "\n".join(notes))
                self.history.extend(({"role": "user", "content": self.question},
                                     {"role": "assistant", "content": text[:600]}))
                self.history = self.history[-6:]
            except (KeyError, ValueError, TypeError) as exc:
                error = str(exc)
        if error:
            self.transcript.appendPlainText("未执行　" + error)
        self.refresh()
        self.input.setFocus()

    def apply_plan(self):
        if not self.pending:
            return
        candidate, revision = self.pending
        self.pending = None
        e = self.editor
        if revision != e._revision:
            self.transcript.appendPlainText("台面已改变，请重新描述修改。")
        else:
            before = (e.scene, e.selected_id, e.camera_id, e._dirty)
            selected = e.selected_id if any(x.id == e.selected_id for x in candidate.elements) else None
            if selected is None:
                selected = next((x.id for x in candidate.elements if x.kind == "camera"),
                                candidate.elements[0].id if candidate.elements else None)
            e._change(candidate.elements, selected)
            e.canvas.fit_scene()
            self.undo_state = (before, e.scene)
            self.transcript.appendPlainText("已应用，实验台正在计算。")
            self.watch_revision = e._revision
            self.readout_timer.start()
        self.refresh()

    def show_readout(self):
        e = self.editor
        if self.watch_revision != e._revision:
            self.readout_timer.stop()
        elif e._result_revision == e._revision:
            self.readout_timer.stop()
            reading = detector_reading(e._result)
            self.transcript.appendPlainText("仿真读数　" + reading)
            self.history.append({"role": "assistant", "content": "已应用方案，程序测得：" + reading})

    def undo_last(self):
        if self.undo_state:
            (scene, selected, camera, dirty), after = self.undo_state
            self.undo_state = self.pending = None
            if self.editor.scene is after:
                self.editor._change(scene.elements, selected)
                if camera is not None:
                    index = self.editor.cameras.findData(camera)
                    if index >= 0:
                        self.editor.cameras.setCurrentIndex(index)
                self.editor._dirty = dirty
                self.editor._caption()
                self.editor.canvas.fit_scene()
                self.transcript.appendPlainText("已撤销本次光路修改。")
            else:
                self.transcript.appendPlainText("台面已有后续修改，已保留当前光路。")
            self.refresh()
