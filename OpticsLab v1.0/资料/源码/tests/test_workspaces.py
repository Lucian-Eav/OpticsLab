"""Navigate through both disciplines without replacing a student's experiment."""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import QThreadPool
from PyQt5.QtWidgets import QApplication, QPushButton

from src.desktop import Window
from src.axis_model import imaging


class Workspaces(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = Window()
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.space_editor._dirty = self.window.axis_editor._dirty = False
        self.window.close()
        QThreadPool.globalInstance().waitForDone(10000)
        self.app.processEvents()
        self.window.deleteLater()

    def test_switch_restores_edited_3d_bench_and_lesson(self):
        w = self.window
        physical, applied = (w.section_group.button(i) for i in range(2))
        self.assertTrue(w.space_editor.isVisible())
        w.space_editor.add_element("lens")
        lens_id = w.space_editor.selected_id
        applied.click()
        self.assertTrue(w.applied_page.ray_bench.isVisible())
        w.applied_page.tools.setCurrentIndex(w.applied_page.tools.findData('zemax'))
        zemax = w.applied_page.pages.currentWidget()
        self.assertEqual(zemax.backend.key, "zemax")
        self.assertTrue(zemax.compute.isVisible())
        self.assertIsNone(zemax.task)
        self.assertFalse(w.physical_page.isVisible())
        physical.click()
        self.assertTrue(w.space_editor.isVisible())
        self.assertEqual(w.space_editor.selected_id, lens_id)
        self.assertEqual(w.space_editor._element(lens_id).kind, "lens")
        self.assertTrue(w.space_editor._dirty)
        self.assertFalse(any("Zemax" in b.text() for b in w.physical_page.findChildren(QPushButton)))
        w.show_library()
        w.home_page.tiles[0].click()
        w.lesson_button.click()
        self.app.processEvents()
        lesson = w.lesson_page
        self.assertTrue(lesson.isVisible())
        applied.click()
        physical.click()
        self.assertIs(w.lesson_page, lesson)
        self.assertTrue(lesson.isVisible())

    def test_explicit_import_preserves_camera_and_isolates_both_documents(self):
        w = self.window
        w.show_axis()
        w.axis_editor.set_bench(imaging(), "我的透镜")
        w.axis_editor.controls["z_mm"].setValue(400)
        selected_camera = w.axis_editor.camera_id
        w.section_group.button(1).click()
        w.applied_page.tools.setCurrentIndex(w.applied_page.tools.findData('abcd'))
        analysis = w.applied_page.pages.currentWidget()
        self.assertEqual(analysis.bench.ordered()[-1].z_mm, 450)
        analysis.import_button.click()
        QThreadPool.globalInstance().waitForDone(10000)
        self.app.processEvents()
        self.assertEqual(analysis.camera_id, selected_camera)
        self.assertIn("我的透镜", analysis.source.text())
        self.assertIn("-50 mm", analysis.result_view.toPlainText())
        w.section_group.button(0).click()
        self.assertTrue(w.axis_editor.isVisible())
        self.assertEqual(w.axis_editor.controls["z_mm"].value(), 400)
        w.axis_editor.controls["z_mm"].setValue(425)
        w.section_group.button(1).click()
        self.assertIs(analysis, w.applied_page.pages.currentWidget())
        self.assertEqual(analysis.bench.ordered()[-1].z_mm, 400)
        self.assertIn("-50 mm", analysis.result_view.toPlainText())

    def test_switch_hides_free_space_assistant_and_keeps_unsent_question(self):
        w = self.window
        w.space_editor.open_assistant()
        dialog = w.space_editor.assistant_dialog
        dialog.input.setText("比较两个相机的读数")
        w.section_group.button(1).click()
        self.assertFalse(dialog.isVisible())
        self.assertTrue(w.applied_page.ray_bench.isVisible())
        w.section_group.button(0).click()
        w.space_editor.open_assistant()
        self.assertIs(w.space_editor.assistant_dialog, dialog)
        self.assertEqual(dialog.input.text(), "比较两个相机的读数")
        dialog.close()
