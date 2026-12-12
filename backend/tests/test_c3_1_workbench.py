import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import unittest

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication, QPushButton

from src.desktop import Window
from src.experiments import THEMES
from src.lessons import LESSONS


class C31WorkbenchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def open(self, key):
        window = Window()
        theme, exp = next((t, e) for t in THEMES for e in t.experiments if e.key == key)
        window.select(theme, exp)
        self.app.processEvents()
        return window, theme, exp

    def test_five_regions_and_guided_switch_do_not_solve(self):
        for key in ("double", "gratingspec", "wedge", "hologram", "vectorlight", "rect_cavity"):
            with self.subTest(key=key):
                w, _, _ = self.open(key)
                self.assertTrue(hasattr(w, "domain_badge"))
                self.assertTrue(hasattr(w, "navigator"))
                self.assertTrue(hasattr(w, "view_stack"))
                self.assertTrue(hasattr(w, "controls"))
                self.assertTrue(hasattr(w, "readouts"))
                self.assertTrue(hasattr(w, "result_plots"))
                revision = w.session.revision
                w.guided_toggle.setChecked(True)
                self.app.processEvents()
                lesson = LESSONS[key]
                self.assertIn(lesson.lead, w.navigator.guided_lead.text())
                self.assertIn(lesson.takeaway, w.navigator.guided_steps.text())
                self.assertIn(w.result.readings[0][1], w.navigator.guided_readings.text())
                w.guided_toggle.setChecked(False)
                w.nav_toggle.setChecked(False)
                w.nav_toggle.setChecked(True)
                w.analysis_toggle.setChecked(False)
                w.analysis_toggle.setChecked(True)
                self.app.processEvents()
                self.assertEqual(w.session.revision, revision)
                w.guided_toggle.setChecked(True)
                before = w.session.revision
                knob = w.current.knobs[0]
                w.adjust(knob.key, knob.initial + knob.step)
                w.screen_update.stop()
                w.render()
                self.assertEqual(w.session.revision, before + 1)
                self.assertIn(w.result.readings[0][1], w.navigator.guided_readings.text())
                w.close()

    def test_domain_navigation_and_lesson_return(self):
        w, theme, exp = self.open("double")
        row = next(i for i in range(w.navigator.domain_list.count())
                   if w.navigator.domain_list.item(i).data(Qt.UserRole + 1) != exp.key)
        w.navigator.domain_list.setCurrentRow(row)
        w.navigator.domain_list.itemClicked.emit(w.navigator.domain_list.item(row))
        self.app.processEvents()
        self.assertNotEqual(w.current.key, exp.key)
        self.assertTrue(w.result.readings)
        original = w.current.key
        w.navigator.open_full_guide.click()
        self.app.processEvents()
        self.assertIsNotNone(w.lesson_page)
        w.back_to_experiment()
        self.assertEqual(w.current.key, original)
        self.assertFalse(any("Zemax" in b.text() for b in w.physical_page.findChildren(QPushButton)))
        w.close()


if __name__ == "__main__":
    unittest.main()
