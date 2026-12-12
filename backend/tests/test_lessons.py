"""Integration checks for reading a guide from an experiment in progress."""

import unittest

from PyQt5.QtCore import QEvent, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QLabel, QPushButton, QScrollArea

from src.desktop import Window, make_app
from src.experiments import THEMES
from src.lesson_notes import guide_reading
from src.views.lesson import Formula


class LessonNavigation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or make_app()

    def setUp(self):
        self.window = Window()

    def tearDown(self):
        self.window.close()
        self.window.deleteLater()
        self.app.sendPostedEvents(None, QEvent.DeferredDelete)

    def test_every_experiment_opens_a_guide_with_renderable_equations(self):
        for theme in THEMES:
            for experiment in theme.experiments:
                with self.subTest(experiment=experiment.key):
                    self.window.select(theme, experiment)
                    self.window.lesson_button.click()
                    guide = self.window.lesson_page
                    self.assertEqual(guide.findChild(QLabel, "lessonTitle").text(), experiment.name)
                    formulas = guide.findChildren(Formula)
                    self.assertTrue(formulas)
                    for formula in formulas:
                        self.assertTrue(formula.svg.isValid())
                        self.assertGreater(formula.natural.width(), 0)
                    guide.back.click()
                    self.app.sendPostedEvents(None, QEvent.DeferredDelete)

    def test_waveguide_and_cavity_pages_use_their_own_current_readings(self):
        """Older versions registered three guides in two different dictionaries."""
        entries = {experiment.key: (theme, experiment) for theme in THEMES
                   for experiment in theme.experiments}
        for key, sections in guide_reading.SECTIONS.items():
            with self.subTest(experiment=key):
                theme, experiment = entries[key]
                self.window.select(theme, experiment)
                self.window.lesson_button.click()
                page = self.window.lesson_page
                self.assertEqual(page.findChild(QLabel, "lessonLead").text(),
                                 guide_reading.LESSONS[key][0])
                menu = page.findChild(QPushButton, "lessonContents").menu()
                titles = [action.text() for action in menu.actions()]
                for heading, _ in sections:
                    self.assertIn(heading, titles)
                page.back.click()
                self.app.sendPostedEvents(None, QEvent.DeferredDelete)

    def test_return_retains_camera_and_updated_reading(self):
        window = self.window
        window.show()
        window.show_library()
        window.open_quick_search()
        window.quick_search.search.setText('双缝干涉')
        window.quick_search.open_result(window.quick_search.results.item(0))
        self.assertEqual(window.current.key, 'double')
        window.activateWindow()
        window.change_view("camera")
        window.bench.azimuth = -75
        window.exposure.setValue(1.5)
        window.controls["d"].input.setValue(0.18)
        window.toggle_scan()
        window.lesson_button.click()
        self.app.processEvents()
        self.assertFalse(window.scan_timer.isActive())
        expected = window.current.solve(window.params).readings
        reading_text = window.lesson_page.findChild(QLabel, "lessonReadings").text()
        self.assertTrue(all(value in reading_text for _, value in expected))
        QTest.keyClick(window.lesson_page.back, Qt.Key_Escape)
        self.assertIsNone(window.lesson_page)
        self.assertTrue(window.camera.isVisible())
        self.assertEqual(window.bench.azimuth, -75)
        self.assertEqual(window.exposure.value(), 1.5)
        self.assertAlmostEqual(window.params["d"], 0.18)

        window.lesson_button.click()
        first_group = window.experiment_title.menu().actions()[0].menu().actions()[0].menu()
        first_group.actions()[0].trigger()
        self.app.processEvents()
        self.assertIsNone(window.lesson_page)
        self.assertTrue(window.page.isVisible())
        self.assertEqual(window.current, THEMES[0].experiments[0])

    def test_contents_jumps_to_experiment_text_in_a_small_window(self):
        window = self.window
        window.resize(900, 600)
        window.show()
        window.show_library()
        window.open_quick_search()
        window.quick_search.search.setText('双缝干涉')
        window.quick_search.open_result(window.quick_search.results.item(0))
        window.lesson_button.click()
        self.app.processEvents()
        guide = window.lesson_page
        actions = guide.findChild(QPushButton, "lessonContents").menu().actions()
        scroll = guide.findChild(QScrollArea, "lessonScroll")
        headings = {w.text(): w for w in guide.findChildren(QLabel, "lessonHeading")}
        for action in actions[1:]:
            action.trigger()
            heading = headings[action.text()]
            y = heading.mapTo(scroll.viewport(), heading.rect().topLeft()).y()
            self.assertTrue(0 <= y < scroll.viewport().height(), action.text())
        actions[0].trigger()
        self.assertEqual(scroll.verticalScrollBar().value(), 0)
