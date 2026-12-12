"""Verify that the compact toolbars and inspector work at the small window size."""
import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import QPoint
from PyQt5.QtWidgets import QApplication, QMessageBox, QPushButton

from src.views.axis_editor import AxisEditor


class CompactAxisLayout(unittest.TestCase):
    def test_shelf_and_inspector_fit_and_file_menu_guards_unsaved_edits(self):
        app = QApplication.instance() or QApplication([])
        editor = AxisEditor(lambda: None)
        self.addCleanup(editor.close)
        editor.resize(890, 570)
        editor.show()
        app.processEvents()

        def origin(widget):
            return widget.mapTo(editor, QPoint())

        self.assertEqual({origin(tile).y() for tile in editor.tiles.values()},
                         {origin(editor.tiles["source"]).y()})
        self.assertLess(origin(editor.tiles["camera"]).y(), origin(editor.rail).y())
        self.assertGreater(origin(editor.element_list).x(), origin(editor.field).x() + editor.field.width())
        inspector = editor.param_scroll.parentWidget()
        self.assertTrue(all(inspector.isAncestorOf(control) for control in (editor.cameras, editor.exposure)))
        narrow = inspector.width()
        editor.resize(1260, 790)
        app.processEvents()
        self.assertGreater(inspector.width(), narrow + 75)
        self.assertLess(origin(editor.field).y() + editor.field.height(), editor.height())

        file_menu = next(b.menu() for b in editor.findChildren(QPushButton) if b.text() == "文件")
        new_file = next(action for action in file_menu.actions() if action.text() == "新建")
        editor.tiles["lens"].click()
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Cancel):
            new_file.trigger()
        self.assertEqual(editor.bench.elements[0].kind, "lens")
        with patch.object(QMessageBox, "question", return_value=QMessageBox.Discard):
            new_file.trigger()
        self.assertFalse(editor.bench.elements)
