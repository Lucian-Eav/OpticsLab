import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import Qt, QThreadPool
from PyQt5.QtWidgets import QApplication

from src.catalog_index import PILOT_CATALOG, search_experiments
from src.desktop import Window
from src.experiments import THEMES


CASES = (("条纹间距", "double"), ("环径测曲率", "wedge"), ("电磁脉冲反射", "fdtd"))


class CatalogSearch(unittest.TestCase):
    def test_registered_titles_and_indices(self):
        experiments = [exp for theme in THEMES for exp in theme.experiments]
        self.assertEqual(len(experiments), 104)
        self.assertLessEqual(set(PILOT_CATALOG), {exp.key for exp in experiments})
        for exp in experiments:
            with self.subTest(title=exp.name):
                hits = search_experiments(THEMES, exp.name, include_archived=True)
                keys = [found.key for _, _, _, found, _ in hits]
                self.assertIn(exp.key, keys)
                self.assertEqual(len(keys), len(set(keys)))
                for ti, ei, theme, found, _ in hits:
                    self.assertIs(THEMES[ti], theme)
                    self.assertIs(theme.experiments[ei], found)

    def test_phenomena_tokens_and_hints(self):
        for query, key in CASES:
            hits = search_experiments(THEMES, query)
            self.assertEqual([hit[3].key for hit in hits], [key])
            self.assertIn(query, hits[0][4])
        hits = search_experiments(THEMES, "  网格  yEe  波动光学 ")
        self.assertEqual([hit[3].key for hit in hits], ["fdtd"])
        self.assertFalse(search_experiments(THEMES, "Yee 不存在的现象"))


class PhenomenonNavigation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.window = Window()
        self.window.show()
        self.app.processEvents()

    def tearDown(self):
        self.window.space_editor._dirty = self.window.axis_editor._dirty = False
        self.window.close()
        QThreadPool.globalInstance().waitForDone(10000)
        self.app.processEvents()
        self.window.deleteLater()

    def test_open_original_experiments_and_return_from_lesson(self):
        w = self.window
        home = w.home_page
        for query, key in CASES:
            with self.subTest(query=query):
                w.show_library()
                home = w.open_quick_search()
                home.search.setText(query)
                self.assertEqual(home.results.count(), 1)
                item = home.results.currentItem()
                ti, ei = item.data(Qt.UserRole)
                exp = THEMES[ti].experiments[ei]
                self.assertEqual(item.data(Qt.UserRole + 1), key)
                home.open_result(item)
                self.assertIs(w.current, exp)
                self.assertEqual(w.current.key, key)
                self.assertTrue(w.result.readings)
                if key == "double":
                    w.adjust("d", 0.35)
                    params = w.params.copy()
                    w.lesson_button.click()
                    self.app.processEvents()
                    self.assertTrue(w.lesson_page.isVisible())
                    w.lesson_page.back.click()
                    self.assertTrue(w.page.isVisible())
                    self.assertIs(w.current, exp)
                    self.assertEqual(w.params, params)
                    self.assertEqual(w.params["d"], 0.35)

    def test_shortcuts_empty_state_and_independent_workspaces(self):
        w = self.window
        home = w.home_page
        self.assertTrue(w.home_page.isVisible())
        home = w.open_quick_search()
        for query, key in CASES:
            home.search.setText(query)
            self.assertEqual(home.search.text(), query)
            self.assertTrue(home.results.isVisible())
            self.assertEqual(home.results.count(), 1)
            self.assertEqual(home.results.currentItem().data(Qt.UserRole + 1), key)
        home.search.setText("不存在的现象")
        self.assertEqual(home.results.count(), 0)
        self.assertTrue(home.empty.isVisible())
        home.search.clear()
        self.assertFalse(home.empty.isVisible())
        home.reject(); home = w.home_page
        self.assertTrue(home.domains_panel.isVisible())
        self.assertEqual(len(home.domain_buttons), 8)
        w.show_axis()
        self.assertTrue(w.axis_editor.isVisible())
        w.show_applied_tool('ray')
        self.assertTrue(w.applied_page.ray_bench.isVisible())
        w.show_axis()
        self.assertTrue(w.axis_editor.isVisible())
        w.show_space()
        self.assertTrue(w.space_editor.isVisible())
