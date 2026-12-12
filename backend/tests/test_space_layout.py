"""The compact shelf must expose every draggable tile at the small window size."""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication
from src.space_model import SPECS, Scene
from src.views.space_editor import SpaceEditor


class SpaceLayout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_full_shelf_and_detector_fit_small_host(self):
        editor = SpaceEditor()
        editor.setAttribute(Qt.WA_DontShowOnScreen)
        editor.resize(890, 475)
        editor.show()
        self.app.processEvents()
        self.addCleanup(editor.deleteLater)
        self.addCleanup(editor.close)
        self.assertFalse(hasattr(editor, "axis_button"))
        self.assertFalse(hasattr(editor, "library_button"))
        self.assertGreaterEqual(editor.canvas.width(), 650)
        self.assertGreater(editor.element_list.mapTo(editor, editor.element_list.rect().center()).x(),
                           editor.canvas.width())
        shown = []
        self.assertFalse(editor.shelf.isVisible())
        editor.add_button.click()
        for index in range(editor.category.count()):
            editor.category.setCurrentIndex(index)
            for kind, tile in editor.tiles.items():
                if tile.isVisible():
                    shown.append(kind)
                    center = tile.mapTo(editor, tile.rect().center())
                    self.assertTrue(editor.rect().contains(center))
                    self.assertLess(center.y(), editor.canvas.mapTo(editor, editor.canvas.rect().topLeft()).y())
        self.assertCountEqual(shown, SPECS)
        self.assertFalse(editor.field.isVisible())
        editor.tiles["source"].click()
        editor.tiles["camera"].click()
        self.app.processEvents()
        self.assertTrue(editor.field.isVisible())
        open_height = editor.canvas.height()
        editor.camera_focus.click()
        self.app.processEvents()
        self.assertFalse(editor.canvas.isVisible())
        self.assertTrue(editor.exposure.isVisible())
        self.assertTrue(editor.columns.widget(1).isAncestorOf(editor.exposure))
        editor.camera_focus.click()
        editor.detector_toggle.click()
        self.app.processEvents()
        self.assertFalse(editor.field.isVisible())
        self.assertGreater(editor.canvas.height(), open_height + 50)
        editor.detector_toggle.click()
        self.app.processEvents()
        self.assertTrue(editor.field.isVisible())
        editor.set_scene(Scene())
