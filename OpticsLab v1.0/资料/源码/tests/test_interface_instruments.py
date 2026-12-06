"""Check the calibrated camera and the parameter selected by an optical measurement."""

import unittest

import numpy as np
from PyQt5.QtCore import QPoint, Qt, QEvent
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication

from src.desktop import Window, make_app
from src.experiments import THEMES
from src.model import panel
from src.views.camera import CameraView


class InterfaceInstruments(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or make_app()

    def test_rgb_exposure_preserves_channels_orientation_and_counts_clipped_pixels(self):
        # Cartesian lower row is red; the upper row is green. One pixel clips two channels.
        signal = np.array([[[.7, 0., 0.], [2., 2., 0.]], [[0., .4, 0.], [0., 0., .3]]])
        scene = panel(signal, "RGB", [0, 2], [0, 2], palette="rgb")
        camera = CameraView()
        self.assertEqual(camera.capture(scene, 0, False, "#ffffff"), 25.)
        top = camera.image.pixelColor(0, 0)
        bottom = camera.image.pixelColor(0, 1)
        self.assertGreater(top.green(), top.red())
        self.assertGreater(bottom.red(), bottom.green())
        self.assertEqual(bottom.blue(), 0)
        camera.capture(scene, -1, False, "#ffffff")
        self.assertLess(camera.image.pixelColor(0, 0).green(), top.green())

    def test_clicking_film_camera_moves_the_physical_spectrometer_probe(self):
        win = Window()
        try:
            win.setAttribute(Qt.WA_DontShowOnScreen)
            win.show()
            theme = next(t for t in THEMES if t.key == "interface")
            experiment = next(e for e in theme.experiments if e.key == "filmcolor")
            win.select(theme, experiment)
            win.change_view("camera")
            self.app.processEvents()
            win.camera.grab()
            key, rect, limits = win.camera.pick_regions[0]
            self.assertEqual(key, "probe_x")
            target = QPoint(round(rect.left() + .77 * rect.width()), round(rect.center().y()))
            QTest.mouseClick(win.camera, Qt.LeftButton, pos=target)
            QTest.qWait(60)
            knob = next(k for k in experiment.knobs if k.key == key)
            self.assertAlmostEqual(win.params[key], limits[0] + .77 * (limits[1] - limits[0]),
                                   delta=knob.step + (limits[1] - limits[0]) / rect.width())
            self.assertEqual(win.result.readings, experiment.solve(win.params).readings)
        finally:
            win.close()
            win.deleteLater()
            self.app.sendPostedEvents(None, QEvent.DeferredDelete)
