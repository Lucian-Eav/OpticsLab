import os
import tempfile
import time
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import QTimer
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QFileDialog, QMessageBox

from src.space_model import PRESETS, SPECS, Scene
from src.space_solver import trace
from src.views.space_editor import SpaceEditor


class SpaceEditing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.visits = []
        self.editor = SpaceEditor(lambda: self.visits.append("axis"), lambda: self.visits.append("library"))
        self.editor.resize(1000, 680)
        self.editor.show()
        self.app.processEvents()

    def tearDown(self):
        self.editor.set_scene(Scene())
        self.wait_until(lambda: not self.editor._running)
        self.editor.close()
        self.editor.deleteLater()
        self.app.processEvents()

    def wait_until(self, condition):
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            QTest.qWait(10)
            if condition():
                return
        self.fail("Timed out waiting for the space editor")

    def settled(self):
        editor = self.editor
        self.wait_until(lambda: not editor._running and not editor._timer.isActive() and editor._result is not None)

    def test_build_folded_path_from_empty_palette_and_resolve_submicron_edits(self):
        editor = self.editor
        self.assertFalse(editor.scene.elements)
        for kind in ("source", "mirror", "camera"):
            editor.tiles[kind].click()
        self.settled()
        self.assertFalse(editor.tiles["source"].isEnabled())
        self.assertEqual(editor._result.arrivals, 1)
        source, mirror, camera = editor.scene.elements
        self.assertGreater(camera.position[1], mirror.position[1])
        editor.element_list.setCurrentRow(1)
        self.assertEqual(editor.selected_id, mirror.id)
        self.assertTrue({s.key for s in SPECS["mirror"]} <= editor.controls.keys())
        editor.controls["x_mm"].setValue(mirror.position[0] + .000032)
        self.assertAlmostEqual(editor.scene.elements[1].position[0] - mirror.position[0], .000032, places=8)
        editor.controls["pitch_deg"].setValue(8.125)
        self.assertAlmostEqual(editor.scene.elements[1].pitch_deg, 8.125)
        editor.canvas.moved.emit(mirror.id, (2.5, -4., 65.))
        self.assertEqual(editor.scene.elements[1].position, (2.5, -4., 65.))
        self.assertEqual(editor.controls["y_mm"].value(), -4.)
        editor.remove_button.click()
        self.assertEqual([e.id for e in editor.scene.elements], [source.id, camera.id])
        editor.axis_button.click()
        editor.library_button.click()
        self.assertEqual(self.visits, ["axis", "library"])

    def test_interferometer_camera_selection_and_phase_edit(self):
        editor = self.editor
        editor.load_preset("双输出干涉仪")
        self.settled()
        self.assertEqual(editor.cameras.count(), 2)
        editor.cameras.setCurrentIndex(0)
        self.settled()
        first = editor._result.power
        first_gray = editor.field.image.pixelColor(editor.field.image.width() // 2,
                                                   editor.field.image.height() // 2).red()
        editor.cameras.setCurrentIndex(1)
        self.settled()
        self.assertAlmostEqual(first + editor._result.power, 1., delta=.1)
        self.assertGreater(abs(first - editor._result.power), .3)
        self.assertEqual(editor._result.arrivals, 2)
        self.assertIn("光程差", editor.reading.text())
        self.assertIsNotNone(editor.field.image)
        second_gray = editor.field.image.pixelColor(editor.field.image.width() // 2,
                                                    editor.field.image.height() // 2).red()
        self.assertGreater(abs(first_gray - second_gray), 50)
        plate = next(e for e in editor.scene.elements if e.kind == "phase_plate")
        editor.select_element(plate.id)
        previous_power = editor._result.power
        phase = editor.controls["phase_deg"]
        phase.setValue(180 if abs(phase.value()) < 90 else 0)
        self.settled()
        self.assertGreater(abs(previous_power - editor._result.power), .3)

    def test_save_cancel_replacement_and_roundtrip(self):
        editor = self.editor
        editor.canvas.placed.emit("source", (-30., 10., 54.))
        scene = editor.scene
        self.assertEqual(scene.elements[0].position, (-30., 10., 54.))
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Cancel):
            self.assertFalse(editor.may_close())
            editor.new_file()
        self.assertEqual(editor.scene, scene)
        with tempfile.TemporaryDirectory() as directory:
            chosen = Path(directory) / "自由光路"
            with patch.object(QFileDialog, "getSaveFileName", return_value=(str(chosen), "")):
                self.assertTrue(editor.save_file())
            self.assertTrue(editor.may_close())
            editor.new_file()
            self.assertFalse(editor.scene.elements)
            with patch.object(QFileDialog, "getOpenFileName", return_value=(str(chosen.with_suffix(".json")), "")):
                editor.open_file()
            self.assertEqual(editor.scene, scene)

    def test_late_result_cannot_overwrite_open_document_and_view_changes_do_not_solve(self):
        editor = self.editor
        entered, release = Event(), Event()
        calls = []

        def delayed(scene, camera_id):
            calls.append((scene, camera_id))
            if len(calls) == 1:
                entered.set()
                release.wait(5)
            return trace(scene, camera_id)

        with patch("src.views.space_editor.trace", side_effect=delayed):
            editor.set_scene(PRESETS["双输出干涉仪"]())
            self.wait_until(entered.is_set)
            editor.set_scene(Scene())
            editor.tiles["source"].click()
            editor.tiles["camera"].click()
            release.set()
            self.settled()
            self.assertEqual(editor._result.arrivals, 1)
            self.assertEqual(calls[-1], (editor.scene, editor.camera_id))
            solved = len(calls)
            editor.canvas.top_view()
            editor.canvas.fit_scene()
            editor.exposure.setCurrentIndex(1)
            editor.select_element(editor.scene.elements[0].id)
            QTest.qWait(110)
            self.assertEqual(len(calls), solved)

    def test_drag_emits_intermediate_solutions_while_pointer_is_still_moving(self):
        editor = self.editor
        editor.add_element("source")
        editor.add_element("camera")
        self.settled()
        cam = editor.scene.elements[-1]
        step = [0]

        def move():
            step[0] += 1
            editor.move_element(cam.id, (cam.position[0], .05 * step[0], cam.position[2]))

        timer = QTimer(editor)
        timer.timeout.connect(move)
        with patch("src.views.space_editor.trace", wraps=trace) as solve:
            timer.start(10)
            try:
                self.wait_until(lambda: solve.call_count >= 2 and step[0] >= 6)
            finally:
                timer.stop()
            self.settled()
            self.assertEqual(solve.call_args.args[0], editor.scene)
