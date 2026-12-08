from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PyQt5.QtCore import QPoint, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QMessageBox

from src.ray_trace import center
from src.views.ray_workbench import RayWorkbench


class NativeRayWorkbenchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.w = RayWorkbench()
        self.w.setAttribute(Qt.WA_DontShowOnScreen)
        self.w.resize(890, 480)
        self.w.show()
        self.app.processEvents()

    def tearDown(self):
        self.w.close()
        self.w.deleteLater()
        self.app.processEvents()

    def test_inspect_screen_drag_rotate_and_undo(self):
        w, canvas = self.w, self.w.canvas
        src, lens, screen = w.scene.elements
        self.assertGreaterEqual(canvas.width(), 610)
        self.assertGreaterEqual(canvas.height(), 330)
        w.picker.setCurrentIndex(w.picker.findData(screen.id))
        self.assertIn("中心偏移 -18.00 mm", w.screen_reading.text())
        start = canvas.pt(center(lens)).toPoint()
        moved = start + QPoint(16, -14)
        QTest.mousePress(canvas, Qt.LeftButton, pos=start)
        QTest.mouseMove(canvas, moved)
        QTest.mouseRelease(canvas, Qt.LeftButton, pos=moved)
        changed = w.scene.get(lens.id)
        self.assertGreater(changed.x, lens.x)
        self.assertGreater(changed.y, lens.y)
        self.assertEqual(w.params["x"].value(), changed.x)
        self.assertTrue(w.dirty)
        w.undo_button.click()
        self.assertEqual(w.scene.get(lens.id), lens)
        self.assertFalse(w.dirty)
        w.redo_button.click()
        anchor = canvas.pt(center(changed)).toPoint()
        QTest.mousePress(canvas, Qt.LeftButton, pos=anchor + QPoint(28, 0))
        QTest.mouseRelease(canvas, Qt.LeftButton, pos=anchor + QPoint(0, -30))
        self.assertAlmostEqual(w.scene.get(lens.id).angle, 90, delta=2)
        w.undo()
        self.assertEqual(w.scene.get(lens.id), changed)

    def test_build_from_blank_save_reload_and_reject_bad_file(self):
        w = self.w
        self.assertTrue(w.load_example("empty"))
        for kind, pos in (("ray", -75 + 0j), ("lens", 0j), ("screen", 65 + 0j)):
            w.tool_picker.setCurrentIndex(w.tool_picker.findData(kind))
            QTest.mouseClick(w.canvas, Qt.LeftButton, pos=w.canvas.pt(pos).toPoint())
        screen = w.scene.elements[2]
        self.assertEqual(len(w.tracing.screen_hits[screen.id]), 1)
        w.select(w.scene.elements[1].id)
        w.params["focal"].setValue(-35)
        w.extension_box.click()
        self.assertTrue(w.tracing.extensions)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "我的光路.json"
            self.assertTrue(w.save_path(path))
            saved = w.scene
            self.assertFalse(w.dirty)
            self.assertTrue(w.load_example("prism"))
            self.assertTrue(w.open_path(path))
            self.assertEqual(w.scene, saved)
            self.assertFalse(w.undo_button.isEnabled())
            path.write_text("{]", encoding="utf-8")
            with patch.object(QMessageBox, "warning") as warning:
                self.assertFalse(w.open_path(path))
                warning.assert_called_once()
            self.assertEqual(w.scene, saved)
        w.select(screen.id)
        w.delete_button.click()
        self.assertIsNone(w.scene.get(screen.id))
        self.assertTrue(w.dirty)
        w.undo()
        self.assertFalse(w.dirty)

    def test_cancel_scene_replacement_preserves_edits(self):
        w = self.w
        w.params["focal"].setValue(55)
        state = w.scene
        with patch.object(w, "may_close", return_value=False):
            self.assertFalse(w.load_example("empty"))
        self.assertEqual(w.scene, state)
