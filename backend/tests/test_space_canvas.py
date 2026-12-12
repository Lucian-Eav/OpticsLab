"""Exercise the 3D editor's coordinate transforms through native input events."""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PyQt5.QtCore import QMimeData, QPoint, QPointF, Qt
from PyQt5.QtGui import QDragEnterEvent, QDropEvent, QWheelEvent
from PyQt5.QtTest import QSignalSpy, QTest
from PyQt5.QtWidgets import QApplication

from src.space_model import LABELS, Scene, folded, new_element
from src.views.space_canvas import MIME, SpaceCanvas


class SpaceInteraction(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.canvas = SpaceCanvas()
        self.canvas.resize(650, 410)
        self.scene = folded()
        self.canvas.set_scene(self.scene)
        self.canvas.show()
        self.app.processEvents()

    def tearDown(self):
        self.canvas.close()
        self.canvas.deleteLater()
        self.app.processEvents()

    def drag(self, start, delta, button=Qt.LeftButton, mods=Qt.NoModifier):
        QTest.mousePress(self.canvas, button, mods, start)
        QTest.mouseMove(self.canvas, start + delta)
        QTest.mouseRelease(self.canvas, button, mods, start + delta)
        self.app.processEvents()

    def test_pick_above_fold_and_translate_in_plane_or_height(self):
        camera = self.scene.elements[-1]
        selected, moved = QSignalSpy(self.canvas.selected), QSignalSpy(self.canvas.moved)
        origin = self.canvas._screen(camera.position)
        start = QPointF(*origin).toPoint()
        delta = QPoint(39, -21)
        self.drag(start, delta)
        self.assertEqual(selected[-1][0], camera.id)
        eid, xyz = moved[-1]
        self.assertEqual(eid, camera.id)
        self.assertEqual(xyz[2], camera.position[2])
        np.testing.assert_allclose(self.canvas._screen(xyz) - origin, (39, -21), atol=.01)
        self.drag(start, QPoint(0, -19), mods=Qt.ShiftModifier)
        self.assertEqual(moved[-1][1][:2], camera.position[:2])
        self.assertGreater(moved[-1][1][2], camera.position[2])

    def test_orbit_pan_zoom_and_top_view_keep_drop_at_pointer(self):
        element = self.scene.elements[0]
        before = self.canvas._screen(element.position)
        self.drag(QPoint(25, 30), QPoint(45, -10))
        orbit = self.canvas._screen(element.position)
        self.assertGreater(np.linalg.norm(orbit - before), 1)
        self.drag(QPoint(25, 30), QPoint(31, 15), Qt.MiddleButton)
        np.testing.assert_allclose(self.canvas._screen(element.position)-orbit, (31,15), atol=.01)
        pos = QPointF(285, 175)
        before = self.canvas._on_plane(pos, self.canvas._target[2])
        scale = self.canvas._scale
        wheel = QWheelEvent(pos, pos, QPoint(), QPoint(0,120), Qt.NoButton,
                            Qt.NoModifier, Qt.ScrollUpdate, False)
        self.app.sendEvent(self.canvas, wheel)
        self.assertGreater(self.canvas._scale, scale)
        np.testing.assert_allclose(self.canvas._screen(before), (285,175), atol=.01)
        self.canvas.top_view()
        x0 = np.array((0., 0., 42.))
        x, y = self.canvas._screen([x0+[1,0,0], x0+[0,1,0]]) - self.canvas._screen(x0)
        self.assertTrue(x[0] > 0 > y[1])
        self.assertAlmostEqual(x[1], 0.)
        self.assertAlmostEqual(y[0], 0.)
        mime = QMimeData()
        mime.setData(MIME, b"mirror")
        placed = QSignalSpy(self.canvas.placed)
        enter = QDragEnterEvent(pos.toPoint(), Qt.CopyAction, mime, Qt.LeftButton, Qt.NoModifier)
        self.app.sendEvent(self.canvas, enter)
        self.assertTrue(enter.isAccepted())
        drop = QDropEvent(pos, Qt.CopyAction, mime, Qt.LeftButton, Qt.NoModifier)
        self.app.sendEvent(self.canvas, drop)
        self.assertTrue(drop.isAccepted())
        kind, xyz = placed[-1]
        self.assertEqual(kind, "mirror")
        self.assertEqual(xyz[2], 42.)
        np.testing.assert_allclose(self.canvas._screen(xyz), (285,175), atol=.01)

    def test_all_palette_items_have_visible_and_selectable_bodies(self):
        for kind in LABELS:
            with self.subTest(kind=kind):
                element = new_element(kind)
                self.canvas.set_scene(Scene((element,)))
                self.canvas.fit_scene()
                self.canvas.repaint()
                self.assertEqual(self.canvas._hit(QPointF(*self.canvas._screen(element.position))),
                                 element.id)


if __name__ == "__main__":
    unittest.main()
