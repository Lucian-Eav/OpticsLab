"""Exercise the drawing dialog and the two exposure slots through their Qt widgets."""
import unittest

import numpy as np
from PyQt5.QtCore import QEvent, QPoint, Qt, QTimer
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QPushButton

from src.desktop import Window, make_app
from src.experiments import THEMES
from src.views.mask_editor import MaskEditor


class DiffractionControls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or make_app()
        cls.theme = next(theme for theme in THEMES if theme.key == "diffraction")

    def setUp(self):
        self.win = Window()
        self.win.resize(890,570)
        self.win.show()

    def tearDown(self):
        self.win.close()
        self.win.deleteLater()
        self.app.sendPostedEvents(None, QEvent.DeferredDelete)

    def select(self, key):
        self.win.select(self.theme, next(e for e in self.theme.experiments if e.key == key))

    def button(self, widget, text):
        return next(b for b in widget.findChildren(QPushButton) if b.text() == text)

    def test_mask_confirm_cancel_and_return(self):
        self.select("aperturefield")
        win = self.win
        before = win.result.panels[0].data.copy()
        seen = []
        def edit(confirm):
            dialog = QApplication.activeModalWidget()
            if not isinstance(dialog, MaskEditor):
                return
            self.button(dialog, "全部遮光").click()
            if confirm:
                canvas = dialog.canvas
                QTest.mousePress(canvas, Qt.LeftButton, pos=QPoint(canvas.width()//3, canvas.height()//3))
                QTest.mouseRelease(canvas, Qt.LeftButton, pos=QPoint(canvas.width()//2, canvas.height()//3))
            seen.append(bool(dialog.canvas.mask.any()))
            self.button(dialog, "放入光路" if confirm else "取消").click()
        for confirm in (True,False):
            QTimer.singleShot(0, lambda accepted=confirm: edit(accepted))
            self.button(win, "绘制孔径…").click()
            if confirm:
                drawn = win.painted_mask.copy()
                image = win.result.panels[0].data.copy()
                self.assertEqual(win.controls["shape"].input.currentText(), "自由绘制")
                self.assertFalse(np.allclose(before,image))
            else:
                np.testing.assert_array_equal(win.painted_mask, drawn)
                np.testing.assert_array_equal(win.result.panels[0].data, image)
        self.assertEqual(seen, [True, False])
        self.select("talbot")
        self.select("aperturefield")
        np.testing.assert_array_equal(win.result.panels[0].data, image)

    def test_separate_slots_retain_calibration_camera_and_readout(self):
        self.select("hologram")
        w = self.win
        w.record_hologram_button.click()
        a = w.holograms[0]
        w.controls["slot"].input.setCurrentIndex(1)
        w.controls["stage"].input.setCurrentIndex(1)
        w.render()
        w.change_view("bench")
        self.assertFalse(w.bench.scene["beams"])
        w.controls["stage"].input.setCurrentIndex(0)
        w.controls["w"].input.setValue(610)
        w.controls["sample"].input.setCurrentIndex(1)
        w.controls["shutter"].input.setCurrentIndex(1)
        w.record_hologram_button.click()
        w.controls["stage"].input.setCurrentIndex(1)
        self.assertEqual(w.mode,"analysis")
        w.render()
        self.assertEqual(dict(w.result.readings)["底片 B · 所选频带"], "未记录干涉项")
        w.controls["slot"].input.setCurrentIndex(0)
        w.render()
        w.change_view("camera")
        np.testing.assert_array_equal(w.camera.panel.data, a.counts)
        self.assertTrue(w.camera_tools.isHidden())
        w.change_view("bench")
        self.assertEqual(w.bench.scene["wavelength"], a.wavelength)
        self.assertIn("分层字母", [p["label"] for p in w.bench.scene["parts"]])
        self.assertEqual(len(w.bench.scene["beams"]), 6)
        self.assertIs(w.holograms[0], a)
