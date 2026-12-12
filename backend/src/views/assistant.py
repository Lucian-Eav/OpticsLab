"""Non-modal local assistant for the free-space workbench."""
import re

from PyQt5.QtCore import QObject, QRunnable, Qt, QThreadPool, QTimer, pyqtSignal
from PyQt5.QtGui import QTextCursor
from PyQt5.QtWidgets import (
    QApplication, QDialog, QFrame, QHBoxLayout, QPlainTextEdit, QProgressBar,
    QSizePolicy, QStackedWidget, QVBoxLayout, QWidget,
)

from ..assistant_bench import detector_reading, messages, propose
from ..assistant_runtime import LocalAssistant
from ..assistant_optics import align_horizontal, inspect_bench
from ..local_model import install, installed
from ..space_model import LABELS
from .assistant_widgets import STYLE, QuestionEdit, StarterButton, Transcript, button, label
from .brand import BrandMark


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
            self.signals.finished.emit(None, str(exc) or type(exc).__name__)
        else:
            self.signals.finished.emit(result, "")


class AssistantDialog(QDialog):
    def __init__(self, editor, parent=None):
        super().__init__(editor if parent is None else parent)
        self.editor = editor
        self.setObjectName("assistant")
        self.setStyleSheet(STYLE)
        self.setWindowTitle("光学实验助手")
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.setMinimumSize(440, 435)
        self.resize(562, 523)
        self.runtime = LocalAssistant()
        QApplication.instance().aboutToQuit.connect(self.runtime.close)
        self.history = []
        self.pending = self.undo_state = self.job = self.watch_revision = None
        self.context_timer = QTimer(self, interval=350)
        self.context_timer.timeout.connect(self.sync_context)
        self.readout_timer = QTimer(self, interval=120)
        self.readout_timer.timeout.connect(self.show_readout)

        box = QVBoxLayout(self)
        box.setContentsMargins(19, 15, 19, 13)
        box.setSpacing(9)
        header = QHBoxLayout()
        header.setSpacing(10)
        header.addWidget(BrandMark(54, 43))
        titles = QVBoxLayout()
        titles.setSpacing(0)
        titles.addWidget(label("光学实验助手", "title"))
        self.context = label("", "context")
        self.context.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        titles.addWidget(self.context)
        header.addLayout(titles, 1)
        self.clear = button("新对话", self.clear_chat)
        header.addWidget(self.clear)
        box.addLayout(header)
        rule = QFrame()
        rule.setObjectName("rule")
        rule.setFixedHeight(1)
        box.addWidget(rule)

        self.pages = QStackedWidget()
        self.welcome = self._welcome_page()
        self.transcript = Transcript()
        self.pages.addWidget(self.welcome)
        self.pages.addWidget(self.transcript)
        box.addWidget(self.pages, 1)
        self.plan_card = self._plan_card()
        box.addWidget(self.plan_card)

        tools = QHBoxLayout()
        self.inspect = button("检查光路", self.inspect_current)
        self.inspect.setToolTip("检查实际台面的光轴、器件姿态、偏差和追迹，不改动元件")
        tools.addWidget(self.inspect)
        self.read = button("读取相机", self.read_camera)
        self.read.setToolTip("直接读取当前台面的仿真结果")
        self.undo = button("撤销上次应用", self.undo_last)
        tools.addWidget(self.read)
        tools.addWidget(self.undo)
        tools.addStretch()
        box.addLayout(tools)
        self.composer = self._composer()
        box.addWidget(self.composer)

        model = QHBoxLayout()
        self.status = label("", "detail")
        self.status.setWordWrap(True)
        model.addWidget(self.status, 1)
        self.setup = button("安装模型 · 2.5 GB", self.setup_model)
        self.setup.setToolTip("下载 Qwen3-4B 及推理引擎，安装后可离线对话")
        model.addWidget(self.setup)
        box.addLayout(model)
        self.progress = QProgressBar()
        self.progress.setAccessibleName("模型任务进度")
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(4)
        box.addWidget(self.progress)
        self.refresh()

    def _welcome_page(self):
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(2, 1, 2, 1)
        box.setSpacing(6)
        box.addStretch(2)
        box.addWidget(label("想做什么实验？", "welcomeTitle"))
        box.addWidget(label("从一个问题开始，光路改动会先显示预览。", "detail"))
        self.starters = []
        for text in ("帮我搭一个 532 nm 的双缝实验", "把当前光路调到同轴等高"):
            starter = StarterButton(text)
            starter.clicked.connect(lambda checked=False, question=text: self.fill_question(question))
            self.starters.append(starter)
            box.addWidget(starter)
        box.addStretch(3)
        return page

    def _plan_card(self):
        card = QFrame()
        card.setObjectName("plan")
        box = QVBoxLayout(card)
        box.setContentsMargins(11, 6, 9, 7)
        box.setSpacing(3)
        bar = QHBoxLayout()
        self.plan_title = label("", "planTitle")
        bar.addWidget(self.plan_title, 1)
        self.discard = button("放弃", self.discard_plan)
        self.apply = button("应用到三维台", self.apply_plan, "action")
        bar.addWidget(self.discard)
        bar.addWidget(self.apply)
        box.addLayout(bar)
        self.notes = QPlainTextEdit(readOnly=True)
        self.notes.setObjectName("planNotes")
        self.notes.setAccessibleName("待应用的光路修改")
        self.notes.document().setDocumentMargin(1)
        self.notes.setTabChangesFocus(True)
        box.addWidget(self.notes)
        return card

    def _composer(self):
        frame = QFrame()
        frame.setObjectName("composer")
        box = QVBoxLayout(frame)
        box.setContentsMargins(9, 7, 9, 7)
        box.setSpacing(2)
        self.input = QuestionEdit()
        self.input.submitted.connect(self.ask)
        self.input.textChanged.connect(self._update_send)
        self.input.editing.connect(self._highlight_composer)
        box.addWidget(self.input)
        bar = QHBoxLayout()
        self.key_hint = label("", "detail")
        bar.addWidget(self.key_hint, 1)
        self.send = button("发送", self.ask, "action")
        self.send.setMinimumWidth(63)
        bar.addWidget(self.send)
        box.addLayout(bar)
        return frame

    def _highlight_composer(self, active):
        self.composer.setProperty("editing", active)
        self.composer.style().unpolish(self.composer)
        self.composer.style().polish(self.composer)

    def _update_send(self):
        draft = self.input.toPlainText()
        over = len(draft) > 1600
        self.key_hint.setText(f"已输入 {len(draft)} / 1600 字" if over else "Enter 发送    Shift + Enter 换行")
        self.send.setEnabled(self.model_ready and not self.job and bool(draft.strip()) and not over)
        self.clear.setEnabled(not self.job and (bool(draft) or not self.transcript.document().isEmpty()))

    def refresh(self):
        self.model_ready = installed()
        self.setup.setVisible(not self.model_ready)
        self.setup.setEnabled(not self.job)
        self.plan_card.setVisible(self.pending is not None)
        self.apply.setEnabled(self.pending is not None and not self.job)
        self.undo.setVisible(self.undo_state is not None)
        self.undo.setEnabled(not self.job)
        self.read.setEnabled(not self.job and not self.readout_timer.isActive())
        self.inspect.setEnabled(not self.job)
        self.progress.setVisible(self.job is not None)
        if not self.job:
            self.status.setText("Qwen3-4B · 本机推理" if self.model_ready else "安装本地模型后可离线对话")
        self._update_send()
        self.sync_context()

    def sync_context(self):
        editor = self.editor
        selected = next((LABELS[e.kind] for e in editor.scene.elements if e.id == editor.selected_id), "")
        text = f"三维自由光学台 · {len(editor.scene.elements)} 个器件"
        if selected:
            text += " · 已选" + selected
        self.context.setText(self.context.fontMetrics().elidedText(text, Qt.ElideRight, self.context.width()))
        self.context.setToolTip(text)
        if self.pending and self._request_changed():
            self.pending = None
            self.plan_card.hide()
            self.apply.setEnabled(False)
            self.post("方案已失效", "光路或选中器件已改变。请按当前台面重新提问。")

    def _request_changed(self):
        return (self.request_revision != self.editor._revision
                or self.request_selected != self.editor.selected_id)

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()
        self.context_timer.start()

    def hideEvent(self, event):
        self.context_timer.stop()
        super().hideEvent(event)

    def fill_question(self, question):
        self.input.setPlainText(question)
        self.input.moveCursor(QTextCursor.End)
        self.input.setFocus()

    def post(self, author, text):
        self.pages.setCurrentWidget(self.transcript)
        self.transcript.add_message(author, text)
        self.clear.setEnabled(not self.job)

    def clear_chat(self):
        if self.job:
            return
        self.history.clear()
        self.pending = None
        self.readout_timer.stop()
        self.transcript.clear()
        self.input.clear()
        self.pages.setCurrentWidget(self.welcome)
        self.refresh()
        self.input.setFocus()

    def run_job(self, action, done, initial):
        job = Job(action)
        self.job = job
        self.progress.setRange(0, 0)
        self.status.setText(initial)
        self.refresh()
        job.signals.status.connect(self.show_progress, Qt.QueuedConnection)
        job.signals.finished.connect(done, Qt.QueuedConnection)
        QThreadPool.globalInstance().start(job)

    def show_progress(self, text):
        self.status.setText(text)
        amount = re.search(r"(\d+)%", text)
        if amount:
            self.progress.setRange(0, 100)
            self.progress.setValue(int(amount.group(1)))

    def setup_model(self):
        if not self.job and not installed():
            self.run_job(install, self.finish_setup, "正在准备安装…")

    def finish_setup(self, _, error):
        self.job = None
        self.refresh()
        if error:
            self.post("模型安装未完成", error + "\n可再次点击「安装模型」重试。")
        elif self.model_ready:
            self.input.setFocus()

    def ask(self):
        question = self.input.toPlainText().strip()
        if not question or len(self.input.toPlainText()) > 1600 or self.job:
            return
        if not installed():
            self.refresh()
            return
        e = self.editor
        self.request_scene = e.scene
        self.request_selected = e.selected_id
        self.request_revision = e._revision
        self.question = question
        if self.pending:
            self.discard_plan()
        result = e._result if e._result_revision == e._revision else None
        reading = detector_reading(result)
        self.request_geometry = inspect_bench(e.scene, e.selected_id, result, e.camera_id)
        geo = self.request_geometry
        if len(geo) > 2500:
            geo = geo[:1650] + '\n（部分元件略）\n' + geo[-800:]
        prompt = messages(question, e.scene, e.selected_id, reading, self.history, geo, e.camera_id)
        self.post("你", question)
        self.input.clear()
        self.run_job(lambda progress: self.runtime.complete(prompt, progress), self.finish_answer,
                     "正在准备回答…")

    def finish_answer(self, plan, error):
        self.job = None
        if not error:
            try:
                if plan == {'tool': 'align_horizontal'}:
                    candidate, summary = align_horizontal(self.request_scene)
                    notes = summary.splitlines()
                    text = ('以光源的水平出射方向为基准，保持轴向位置和光学参数。请核对下方的调整量。'
                            if notes else '当前光路已经同轴等高，无需调整。')
                elif plan == {'tool': 'inspect'}:
                    candidate, notes, text = self.request_scene, [], self.request_geometry
                else:
                    candidate, notes = propose(self.request_scene, plan, self.request_selected)
                    text = plan['reply']
                changed = self._request_changed()
                if changed and notes:
                    raise ValueError("等待回复时光路或选中器件已改变。请按当前台面重新提问。")
                self.post("助手 · 提问时的台面" if changed else "助手", text)
                if notes:
                    self.pending = (candidate, self.request_revision)
                    self.plan_title.setText(f"方案预览 · {len(notes)} 项修改")
                    self.notes.setPlainText("\n".join("•  " + note for note in notes))
                    self.notes.setFixedHeight(min(3, len(notes)) * self.notes.fontMetrics().lineSpacing() + 9)
                    self.notes.moveCursor(QTextCursor.Start)
                if not changed:
                    self.history.extend(({"role": "user", "content": self.question},
                                         {"role": "assistant", "content": text[:600]}))
                    self.history = self.history[-6:]
            except (KeyError, ValueError, TypeError) as exc:
                error = str(exc)
        if error:
            self.post("未执行", error)
            if not self.input.toPlainText():
                self.fill_question(self.question)
        self.refresh()
        QTimer.singleShot(0, self.transcript.ensureCursorVisible)
        self.input.setFocus()

    def discard_plan(self):
        if self.pending:
            self.pending = None
            self.post("实验台", "已放弃预览，保留当前光路。")
            self.refresh()

    def apply_plan(self):
        self.sync_context()
        if not self.pending or self.job:
            return
        candidate, _ = self.pending
        self.pending = None
        e = self.editor
        before = (e.scene, e.selected_id, e.camera_id, e._dirty)
        selected = e.selected_id if any(x.id == e.selected_id for x in candidate.elements) else None
        if selected is None:
            selected = next((x.id for x in candidate.elements if x.kind in ("camera", "probe")),
                            candidate.elements[0].id if candidate.elements else None)
        e._change(candidate.elements, selected)
        e.canvas.fit_scene()
        self.undo_state = (before, e.scene)
        self.post("方案已应用", self.notes.toPlainText())
        self.read_camera()
        self.refresh()

    def read_camera(self):
        e = self.editor
        self.watch_revision = e._revision
        if e.camera_id is None:
            self.readout_timer.stop()
            self.post("相机读数", "当前台面没有探测器。添加相机或观察面后即可读取。")
        elif e._revision == e._result_revision:
            self.show_readout()
        else:
            self.post("相机", "仿真正在计算，完成后将在这里显示读数。")
            self.readout_timer.start()
        self.read.setEnabled(not self.job and not self.readout_timer.isActive())

    def inspect_current(self):
        e = self.editor
        result = e._result if e._result_revision == e._revision else None
        self.post('现场光路', inspect_bench(e.scene, e.selected_id, result, e.camera_id))

    def show_readout(self):
        e = self.editor
        if self.watch_revision != e._revision:
            self.readout_timer.stop()
            self.post("相机", "台面已改变，可重新读取当前相机。")
        elif e._result_revision == e._revision:
            self.readout_timer.stop()
            reading = detector_reading(e._result)
            self.post("相机读数", reading)
            self.history.append({"role": "assistant", "content": "程序测得：" + reading})
            self.history = self.history[-6:]
        self.read.setEnabled(not self.job and not self.readout_timer.isActive())

    def undo_last(self):
        if not self.undo_state or self.job:
            return
        (scene, selected, camera, dirty), after = self.undo_state
        self.undo_state = self.pending = None
        self.readout_timer.stop()
        e = self.editor
        if e.scene is after:
            e._change(scene.elements, selected)
            if camera is not None:
                index = e.cameras.findData(camera)
                if index >= 0:
                    e.cameras.setCurrentIndex(index)
            e._dirty = dirty
            e._caption()
            e.canvas.fit_scene()
            self.post("已撤销", "已恢复应用前的光路。")
            self.history.append({"role": "assistant", "content": "上一次应用已撤销，先前的相机读数属于旧光路。"})
        else:
            self.post("无法撤销", "台面已有后续修改，已保留当前光路。")
        self.refresh()
