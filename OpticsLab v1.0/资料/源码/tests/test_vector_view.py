import os
import unittest

import numpy as np
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt5.QtCore import QEvent, QPoint, QPointF, Qt
from PyQt5.QtGui import QMouseEvent, QWheelEvent
from PyQt5.QtTest import QSignalSpy, QTest
from PyQt5.QtWidgets import QApplication

from src.experiments import vector_light
from src.views.vector_light_view import VectorScope


class VectorScopeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.scope = VectorScope()
        self.scope.resize(420, 182)
        self.scope.setAttribute(Qt.WA_DontShowOnScreen)
        self.scope.show()
        self.addCleanup(self.scope.deleteLater)
        self.addCleanup(self.scope.close)
        self.params = vector_light.EXPERIMENTS[0].defaults()
        self.scope.set_fields(self.params)
        self.app.processEvents()

    def test_probe_reaches_both_ends_in_each_orientation(self):
        for view in ("orbit", "propagation", "front"):
            self.scope.view.setCurrentIndex(self.scope.view.findData(view))
            self.assertEqual(self.scope.view.currentData(), view)
            self.scope.grab()
            rail = self.scope.rail
            signals = QSignalSpy(self.scope.parameterDragged)
            for x, expected in ((rail.left(), 0.), (rail.right(), 2.)):
                QTest.mouseClick(self.scope, Qt.LeftButton, pos=QPoint(round(x), round(rail.center().y())))
                self.assertEqual(list(signals[-1]), ["probe", expected])

    def test_independent_channel_layers_and_extinction(self):
        # With in-phase sources in the same basis, amplitudes add; changing only
        # phase by 180 degrees extinguishes both E and H on the sum channel.
        v = self.params | {"pol1": 2, "pol2": 2, "ax": .73, "ay": .73, "delta": 180}
        self.scope.set_fields(v)
        waves = vector_light.electric_channels(v, .193, np.linspace(0, 1, 41))
        self.assertGreater(np.ptp(waves[0][0]), .9)
        for direction, *_ in self.scope._traces(2, waves):
            np.testing.assert_allclose(direction, 0, atol=1e-14)
        self.scope.buttons[0].click()
        self.assertFalse(self.scope.buttons[0].isChecked())
        self.assertTrue(self.scope.buttons[1].isChecked())
        self.assertTrue(self.scope.buttons[2].isChecked())
        self.scope.set_fields(v | {"vectors": 2})
        self.assertFalse(self.scope.buttons[1].isEnabled())
        self.assertTrue(self.scope.buttons[2].isEnabled())
        self.scope.view.setCurrentIndex(self.scope.view.findData("front"))
        self.scope.grab()
        self.scope.set_fields(v)
        self.assertFalse(self.scope.buttons[0].isChecked())
        self.assertTrue(self.scope.buttons[1].isChecked())

    def test_orbit_zoom_and_reset_only_move_the_observer(self):
        s = self.scope
        self.assertEqual(s.view.currentData(), "orbit")
        # Compare scene pixels away from the controls, at exactly the same (z,t).
        def frame():
            return s.grab().toImage().copy(12, 40, 396, 102)
        initial = frame()
        parameters = dict(s.params)
        events = QSignalSpy(s.parameterDragged)
        start, end = QPoint(170, 75), QPoint(249, 92)
        QTest.mousePress(s, Qt.LeftButton, pos=start)
        move = QMouseEvent(QEvent.MouseMove, QPointF(end), Qt.NoButton, Qt.LeftButton, Qt.NoModifier)
        self.app.sendEvent(s, move)
        QTest.mouseRelease(s, Qt.LeftButton, pos=end)
        orbited = frame()
        self.assertNotEqual(orbited, initial)
        wheel = QWheelEvent(QPointF(end), QPointF(s.mapToGlobal(end)), QPoint(), QPoint(0, 120),
                            Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
        self.app.sendEvent(s, wheel)
        self.assertNotEqual(frame(), orbited)
        s.view.setCurrentIndex(s.view.findData("front"))
        s.view.setCurrentIndex(s.view.findData("orbit"))
        QTest.mouseDClick(s, Qt.LeftButton, pos=start)
        self.assertEqual(frame(), initial)
        self.assertEqual(len(events), 0)
        self.assertEqual(s.params, parameters)

    def test_3d_sum_evolves_for_each_state_and_stays_dark_at_extinction(self):
        s = self.scope
        s.buttons[0].click()
        s.buttons[1].click()

        def scene(params, time):
            s.set_fields(self.params | params | {"time": time})
            return s.grab().toImage().copy(12, 40, 396, 102)

        for delta in (0, 45, 90, -90):
            with self.subTest(delta=delta):
                self.assertNotEqual(scene({"delta": delta}, 0.), scene({"delta": delta}, .25))
        cancelled = {"pol1": 0, "pol2": 0, "delta": 180}
        self.assertEqual(scene(cancelled, 0.), scene(cancelled, .25))
        self.assertEqual(scene(cancelled, 0.), scene({"ax": 0, "ay": 0}, 0.))
