import unittest

import numpy as np
from PyQt5.QtCore import QEvent, QPoint, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication

from src.desktop import Window, make_app
from src.experiments import THEMES, heterodyne


class HeterodyneMeasurement(unittest.TestCase):
    def test_many_cycles_reverse_and_reference_phase_cancel(self):
        t = np.linspace(0, 1, 8001)
        reference_phase = 2*np.pi*(500*t+12*t*t)
        truth = -1200*t + 120*np.sin(8*np.pi*t)
        ref = heterodyne.iq_receiver(reference_phase)
        sample = heterodyne.iq_receiver(reference_phase + .93 + 4*np.pi*truth/532)
        recovered = heterodyne.demodulate(ref, sample, 532)
        np.testing.assert_allclose(recovered, truth, atol=1e-9)
        self.assertLess(recovered[-1], 0)

    def test_signed_vibration_from_recorded_samples(self):
        for amplitude, rate in ((-1200, 2), (300, 4), (750, 7.3)):
            t, _, _, x, (a, f) = heterodyne.acquire(1, amplitude, rate, 420, 1000)
            self.assertAlmostEqual(a, abs(amplitude), delta=.004)
            self.assertAlmostEqual(f, rate, places=4)
            self.assertAlmostEqual(x[100], amplitude*np.sin(2*np.pi*rate*t[100]), places=7)
        self.assertIsNone(heterodyne.acquire(1, 0, 2, 633, 500)[-1][1])


class MeasurementSession(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or make_app()
        cls.theme = next(t for t in THEMES if t.key == "interference")

    def setUp(self):
        self.win = Window()
        self.win.setAttribute(Qt.WA_DontShowOnScreen)
        self.win.resize(890, 570)
        self.win.show()

    def open(self, key):
        self.win.select(self.theme, next(e for e in self.theme.experiments if e.key == key))
        self.app.processEvents()

    def tearDown(self):
        self.win.close()
        self.win.deleteLater()
        self.app.sendPostedEvents(None, QEvent.DeferredDelete)

    def test_scan_probes_rescan_and_surface(self):
        self.open("whitescan")
        w = self.win
        self.assertFalse(w.view_buttons["surface"].isEnabled())
        w.acquire_button.click()
        self.assertEqual(w.mode, "surface")
        data = w.white_scan
        self.assertAlmostEqual(float(w.result.readings[2][1].split()[0]), 1.670, places=3)
        self.assertFalse(w.surface.grab().isNull())
        w.view_buttons["camera"].click()
        w.controls["active"].input.setCurrentIndex(0)
        QTest.qWait(45)
        w.camera.grab()
        _, rect, _, _, _ = w.camera.pick_regions[0]
        QTest.mouseClick(w.camera, Qt.LeftButton, pos=QPoint(round(rect.left()+.77*rect.width()),
                                                           round(rect.top()+.24*rect.height())))
        QTest.qWait(45)
        self.assertGreater(w.params["ax"], 10)
        self.assertGreater(w.params["ay"], 8)
        self.assertIs(w.white_scan, data)
        self.assertAlmostEqual(float(w.result.readings[2][1].split()[0]), 0., places=3)
        self.assertEqual(len(w.camera.panel.probes), 2)
        w.controls["sample"].input.setCurrentIndex(1)
        QTest.qWait(35)
        self.assertIsNone(w.white_scan)
        self.assertFalse(w.view_buttons["surface"].isEnabled())
        self.assertNotIn("_white_scan", w.params)

    def test_recorded_ring_diameters_fit_and_invalidate(self):
        self.open("wedge")
        w = self.win
        w.controls["mode"].input.setCurrentIndex(2)
        for order in (2, 5, 8):
            r = np.sqrt(order * .000532 * 760)
            for knob, value in (("order", order), ("a", -r), ("b", r)):
                w.controls[knob].input.setValue(value)
            w.record_button.click()
        self.assertEqual(len(w.ring_records), 3)
        self.assertAlmostEqual(float(w.result.readings[2][1].split()[0]), 760, delta=1)
        w.controls["w"].input.setValue(550)
        self.assertEqual(len(w.ring_records), 0)
        self.assertNotIn("_rings", w.params)
