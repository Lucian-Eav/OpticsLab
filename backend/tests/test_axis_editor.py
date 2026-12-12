"""Edit real prescriptions through the Qt controls and read the detector."""

import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import QPoint, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QFileDialog

from src.axis_model import Bench, PRESETS
from src.views.axis_editor import AxisEditor


class AxisEditing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.editor = AxisEditor(lambda: None)
        self.editor.resize(890, 570)
        self.editor.show()
        self.app.processEvents()

    def tearDown(self):
        self.editor.set_bench(Bench())
        self.editor.close()
        self.editor.deleteLater()
        self.app.processEvents()

    def wait_for_frame(self):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            QTest.qWait(10)
            if not self.editor._running and not self.editor._timer.isActive() and self.editor.field.image is not None:
                return
        self.fail("No detector image: " + self.editor.reading.text())

    def test_build_overlap_select_drag_and_remove(self):
        editor = self.editor
        self.assertFalse(editor.bench.elements)
        for kind in ("source", "object", "lens", "camera"):
            editor.tiles[kind].click()
        source, target, lens, camera = editor.bench.elements
        self.assertFalse(editor.tiles["source"].isEnabled())
        editor.select_element(target.id)
        editor.controls["z_mm"].setValue(source.z_mm)
        self.assertEqual(editor._element(target.id).z_mm, source.z_mm)
        editor.element_list.setCurrentRow(0)
        self.assertEqual(editor.selected_id, source.id)
        editor.element_list.setCurrentRow(1)
        self.assertEqual(editor.selected_id, target.id)
        editor.controls["pattern"].setCurrentIndex(1)
        self.assertEqual(editor._element(target.id).params["pattern"], 1)

        rail = editor.rail
        point = QPoint(round(rail.x_for_z(lens.z_mm)), round(rail._axis_y()))
        QTest.mousePress(rail, Qt.LeftButton, pos=point)
        QTest.mouseRelease(rail, Qt.LeftButton, pos=point + QPoint(28, 0))
        self.assertEqual(editor.selected_id, lens.id)
        self.assertGreater(editor._element(lens.id).z_mm, lens.z_mm)
        self.assertEqual(editor.controls["z_mm"].value(), editor._element(lens.id).z_mm)
        editor.remove_button.click()
        self.assertIsNone(editor._element(lens.id))
        self.assertEqual(editor.camera_id, camera.id)

    def test_numeric_defocus_align_and_json_roundtrip(self):
        editor = self.editor
        editor.load_preset("单透镜成像")
        editor.controls["z_mm"].setValue(400)
        self.wait_for_frame()
        self.assertEqual(editor._focus, (450, -2))
        self.assertTrue(editor.focus_button.isEnabled())
        editor.focus_button.click()
        self.assertEqual(editor._element(editor.camera_id).z_mm, 450)
        with tempfile.TemporaryDirectory() as path:
            selected = str(Path(path) / "我的光路.json")
            with patch.object(QFileDialog, "getSaveFileName", return_value=(selected, "")):
                self.assertTrue(editor.save_file())
            fitted = editor.bench
            editor.new_file()
            self.assertFalse(editor.bench.elements)
            with patch.object(QFileDialog, "getOpenFileName", return_value=(selected, "")):
                editor.open_file()
            self.assertEqual(editor.bench, fitted)
            self.assertEqual(editor._element(editor.camera_id).z_mm, 450)

    def test_change_camera_and_verify_extinction_at_fixed_and_auto_exposure(self):
        editor = self.editor
        editor.set_bench(PRESETS["偏振片与双相机"]())
        self.wait_for_frame()
        downstream_power = editor._last_wave.transmission
        editor.cameras.setCurrentIndex(0)
        self.wait_for_frame()
        self.assertEqual(editor.camera_id, editor.selected_id)
        self.assertAlmostEqual(downstream_power / editor._last_wave.transmission, 0.5, delta=0.02)
        editor.cameras.setCurrentIndex(1)
        second = [e for e in editor.bench.ordered() if e.kind == "polarizer"][-1]
        editor.select_element(second.id)
        editor.controls["angle_deg"].setValue(90)
        self.wait_for_frame()
        for index in (0, 1):
            editor.exposure.setCurrentIndex(index)
            image = editor.field.image
            pixels = image.constBits()
            pixels.setsize(image.byteCount())
            self.assertEqual(max(bytes(pixels)), 0)

    def test_4f_preset_remains_editable(self):
        editor = self.editor
        editor.load_preset("4f 空间滤波")
        aperture = next(e for e in editor.bench.elements if e.kind == "aperture")
        self.wait_for_frame()
        power = editor._last_wave.transmission
        editor.select_element(aperture.id)
        editor.controls["diameter_mm"].setValue(0.08)
        self.wait_for_frame()
        self.assertLess(editor._last_wave.transmission, power)
        self.assertAlmostEqual(editor._focus[1], -1)
