import os
import threading
import time
import unittest
from dataclasses import replace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import Qt, QThreadPool
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication

from src.views.space_editor import SpaceEditor
from src.space_model import new_element, Scene


BUILD = {"preset": "双缝衍射", "add": [], "edits": [
    {"kind": "source", "number": 1, "key": "wavelength_nm", "value": 532}],
    "reply": "请预览双缝光路。"}


class AssistantUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.ready = patch("src.views.assistant.installed", return_value=True).start()
        self.addCleanup(patch.stopall)
        self.editor = SpaceEditor(lambda: None, lambda: None)
        self.editor.open_assistant()
        self.dialog = self.editor.assistant_dialog

    def tearDown(self):
        self.editor._timer.stop()
        QThreadPool.globalInstance().waitForDone(4000)
        self.app.processEvents()
        self.dialog.close()
        self.editor.close()
        self.editor.deleteLater()
        self.app.processEvents()

    def until(self, predicate):
        end = time.monotonic() + 5
        while not predicate() and time.monotonic() < end:
            QTest.qWait(10)
        self.assertTrue(predicate())

    def request_build(self):
        with patch.object(self.dialog.runtime, "complete", return_value=BUILD) as complete:
            self.dialog.starters[0].click()
            self.dialog.send.click()
            self.until(lambda: self.dialog.pending is not None)
            self.assertIn("532 nm", complete.call_args.args[0][-1]["content"])

    def test_edit_multiline_preview_apply_measure_undo_from_workbench(self):
        editor, dialog = self.editor, self.dialog
        dialog.resize(440, 435)
        dialog.starters[0].click()
        first = dialog.input.text()
        QTest.keyClick(dialog.input, Qt.Key_Return, Qt.ShiftModifier)
        dialog.input.insertPlainText("请说明原因")
        self.assertEqual(dialog.input.text(), first + "\n请说明原因")
        with patch.object(dialog.runtime, "complete", return_value=BUILD) as complete:
            QTest.keyClick(dialog.input, Qt.Key_Return)
            self.until(lambda: dialog.pending is not None)
        self.assertIn(first + "\n请说明原因", complete.call_args.args[0][-1]["content"])
        self.assertIn("532", dialog.notes.toPlainText())
        self.assertFalse(editor.scene.elements)
        self.assertTrue(dialog.apply.isVisible())
        self.assertEqual((dialog.width(), dialog.height()), (440, 435))
        self.assertGreater(dialog.pages.height(), 45)
        dialog.apply.click()
        self.until(lambda: "探测功率" in dialog.transcript.toPlainText())
        self.assertEqual(editor.scene.elements[0].params["wavelength_nm"], 532)
        self.assertTrue(dialog.undo.isVisible())
        dialog.undo.click()
        self.assertFalse(editor.scene.elements)
        self.assertFalse(editor._dirty)
        self.assertIn("已撤销", dialog.transcript.toPlainText())
        dialog.clear.click()
        self.assertEqual(dialog.pages.currentWidget(), dialog.welcome)
        self.assertFalse(dialog.history)

    def test_independent_manual_edit_expires_preview_and_protects_undo(self):
        editor, dialog = self.editor, self.dialog
        self.request_build()
        editor.add_element("source")
        manually_edited = editor.scene
        dialog.apply.click()
        self.assertIs(editor.scene, manually_edited)
        self.assertIsNone(dialog.pending)
        self.assertIn("方案已失效", dialog.transcript.toPlainText())
        dialog.clear.click()
        self.request_build()
        dialog.apply.click()
        editor.add_element("lens")
        manually_edited = editor.scene
        dialog.undo.click()
        self.assertIs(editor.scene, manually_edited)
        self.assertIn("台面已有后续修改", dialog.transcript.toPlainText())

    def test_delayed_reply_respects_new_scene_and_next_draft(self):
        dialog = self.dialog
        release = threading.Event()

        def complete(prompt, progress):
            release.wait(3)
            return BUILD

        with patch.object(dialog.runtime, "complete", side_effect=complete):
            dialog.starters[0].click()
            dialog.send.click()
            self.editor.add_element("source")
            dialog.input.setText("我正在写的下一条问题")
            release.set()
            self.until(lambda: dialog.job is None)
        self.assertEqual(dialog.input.text(), "我正在写的下一条问题")
        self.assertIn("等待回复时", dialog.transcript.toPlainText())
        self.assertIsNone(dialog.pending)
        self.assertFalse(dialog.history)

    def test_install_progress_and_offline_camera(self):
        dialog = self.dialog
        self.ready.return_value = False
        dialog.refresh()
        dialog.read.click()
        self.assertIn("没有探测器", dialog.transcript.toPlainText())
        dialog.input.setText("我的草稿")
        self.assertFalse(dialog.send.isEnabled())
        release = threading.Event()

        def install(progress):
            progress("模型下载与合并 35%")
            release.wait(3)
            self.ready.return_value = True

        with patch("src.views.assistant.install", side_effect=install):
            dialog.setup.click()
            self.until(lambda: dialog.progress.value() == 35)
            self.assertFalse(dialog.setup.isEnabled())
            self.assertIn("35%", dialog.status.text())
            release.set()
            self.until(lambda: dialog.job is None)
        self.assertTrue(dialog.send.isEnabled())
        self.assertFalse(dialog.setup.isVisible())
        self.assertEqual(dialog.input.text(), "我的草稿")

    def test_current_hand_built_bench_is_inspected_then_aligned_only_on_apply(self):
        editor, dialog = self.editor, self.dialog
        laser = new_element('source', (-80, 9, 45))
        stop = new_element('aperture', (0, 13, 47))
        stop = replace(stop, params={**stop.params, 'diameter_mm': .32})
        camera = replace(new_element('camera', (140, 2, 54)), yaw_deg=168, roll_deg=24)
        scene = Scene((laser, stop, camera))
        editor.set_scene(scene, '我的未命名实验')
        self.until(lambda: editor._result_revision == editor._revision)
        self.assertEqual(editor._result.power, 0)
        dialog.inspect.click()
        self.assertIn('圆孔', dialog.transcript.toPlainText())
        self.assertIn('相机', dialog.transcript.toPlainText())
        self.assertIsNone(dialog.pending)
        with patch.object(dialog.runtime, 'start'), patch.object(dialog.runtime, 'generate',
                    return_value={'intent': 'align_horizontal'}) as classify:
            dialog.input.setText('给我调到同轴等高')
            dialog.send.click()
            self.until(lambda: dialog.job is None)
        self.assertIn('圆孔', classify.call_args.args[0][-1]['content'])
        self.assertIs(editor.scene, scene)
        self.assertIsNotNone(dialog.pending)
        self.assertIn('相机', dialog.notes.toPlainText())
        dialog.apply.click()
        self.until(lambda: editor._result_revision == editor._revision)
        self.assertGreater(editor._result.power, 0)
        self.assertEqual(editor.scene.elements[1].position, (0, 9, 45))
        self.assertEqual(editor.scene.elements[2].roll_deg, 0)
        self.assertEqual(editor.scene.elements[1].params['diameter_mm'], .32)
        dialog.undo.click()
        self.assertEqual(editor.scene, scene)

    def test_targeted_question_never_applies_whole_bench_shortcut(self):
        editor, dialog = self.editor, self.dialog
        editor.set_scene(Scene((new_element('source'), new_element('aperture', (80, 4, 44)),
                                new_element('camera', (170, 3, 48)))))
        with patch.object(dialog.runtime, 'start'), patch.object(dialog.runtime, 'generate',
                    return_value={'intent': 'inspect'}):
            dialog.input.setText('先别调，检查一下是否同轴等高')
            dialog.send.click()
            self.until(lambda: dialog.job is None)
        self.assertIsNone(dialog.pending)
        self.assertIn('圆孔', dialog.transcript.toPlainText())
        self.assertEqual(editor.scene.elements[1].position, (80, 4, 44))
