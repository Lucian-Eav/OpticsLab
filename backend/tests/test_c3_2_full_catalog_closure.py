import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import unittest

import numpy as np

from src.catalog_index import CATALOG
from src.experiment_session import ExperimentSession
from src.experiments import THEMES


def experiment(key):
    return next((theme, exp) for theme in THEMES for exp in theme.experiments if exp.key == key)


class AcquisitionSessionTests(unittest.TestCase):
    def setUp(self):
        self.session = ExperimentSession()

    def select(self, key):
        self.session.select(*experiment(key))

    def test_all_status_families_and_invalidation(self):
        s = self.session
        self.assertIsNone(s.acquisition_status())
        self.select('wedge')
        self.assertIsNone(s.acquisition_status())
        s.adjust('mode', 2)
        self.assertIn('未记录暗环', s.acquisition_status()[1])
        s.record_ring()
        self.assertIn('1 级暗环', s.acquisition_status()[1])
        s.adjust('w', s.params['w'] + 1)
        self.assertIn('未记录暗环', s.acquisition_status()[1])
        s.adjust('mode', 0)
        self.assertIsNone(s.acquisition_status())

        self.select('aperturefield')
        self.assertIn('未绘制', s.acquisition_status()[1])
        s.set_painted_mask(np.ones((2, 2)))
        self.assertIn('已载入', s.acquisition_status()[1])

        self.select('hologram')
        self.assertIn('A/B 均未曝光', s.acquisition_status()[1])
        s.record_hologram(lambda frame, ev, noise: np.ones_like(frame))
        s.adjust('slot', 1)
        self.assertEqual(s.acquisition_status(), ('全息底片', '已曝光底片：A · 当前槽位 B'))
        s.record_hologram(lambda frame, ev, noise: np.ones_like(frame))
        self.assertEqual(s.acquisition_status(), ('全息底片', '已曝光底片：A / B · 当前槽位 B'))

        self.select('whitescan')
        self.assertIn('尚未采集', s.acquisition_status()[1])
        s.acquire_white_scan()
        self.assertIn('已完成', s.acquisition_status()[1])
        s.adjust('sample', 1)
        self.assertIn('尚未采集', s.acquisition_status()[1])

        self.select('polarimeter')
        self.assertIn('0/6 通道', s.acquisition_status()[1])
        s.adjust('setting', 1)
        s.record_polar_action('record')
        self.assertIn('1/6 通道', s.acquisition_status()[1])
        s.adjust('sample', (s.params['sample'] + 1) % 3)
        self.assertIn('0/6 通道', s.acquisition_status()[1])

        self.select('compensator')
        self.assertIsNone(s.acquisition_status())
        s.adjust('mode', 1)
        self.assertIn('未记录暗点', s.acquisition_status()[1])
        s.adjust('position', .60)
        s.record_polar_action('null')
        self.assertIn('空架 +0.60 mm', s.acquisition_status()[1])
        s.adjust('w', s.params['w'] + 1)
        self.assertIn('未记录暗点', s.acquisition_status()[1])
        s.adjust('mode', 0)
        self.assertIsNone(s.acquisition_status())

        self.select('rotation')
        self.assertIn('尚未记录', s.acquisition_status()[1])
        s.adjust('analyzer', 92.4)
        s.record_polar_action('null')
        self.assertIn('已记录 1 组刻度', s.acquisition_status()[1])
        s.adjust('length', s.params['length'] - .1)
        self.assertIn('尚未记录', s.acquisition_status()[1])

        self.select('lcdpixel')
        self.assertIn('未采集', s.acquisition_status()[1])
        s.record_polar_action('sweep')
        s.record_polar_action('record')
        s.adjust('pattern', 1)
        s.record_polar_action('write')
        self.assertEqual(s.acquisition_status(), ('液晶实测数据', '扫描曲线 1 条 · 单点 1 处 · 写入像素 1 个'))
        self.select('double')
        self.assertIsNone(s.acquisition_status())


class FullCatalogClosureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt5.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_all_61_experiments_and_no_resolve_on_layout_toggles(self):
        from PyQt5.QtWidgets import QPushButton
        from src.desktop import Window

        catalog = [(theme, exp) for theme in THEMES for exp in theme.experiments]
        self.assertEqual(len(catalog), 104)
        self.assertEqual(len({exp.key for _, exp in catalog}), 104)
        window = Window()
        try:
            for theme, exp in catalog:
                with self.subTest(experiment=exp.key):
                    window.select(theme, exp)
                    self.app.processEvents()
                    self.assertEqual(window.current.key, exp.key)
                    self.assertEqual(window.domain_badge.text(), CATALOG[exp.key].domain)
                    self.assertIsNotNone(window.result)
                    self.assertGreater(len(window.result.readings), 0)
                    revision = window.session.revision
                    for toggle in (window.guided_toggle, window.nav_toggle, window.analysis_toggle):
                        toggle.click()
                        toggle.click()
                    self.app.processEvents()
                    self.assertFalse(window.screen_update.isActive())
                    self.assertEqual(window.session.revision, revision)
                    self.assertFalse(any('Zemax' in b.text() for b in window.physical_page.findChildren(QPushButton)))
                    self.assertEqual(window.navigator.acquisition_card.isHidden(),
                                     window.session.acquisition_status() is None)
        finally:
            window.close()

    def test_interactive_acquisition_status_sync(self):
        from src.desktop import Window

        window = Window()
        def check(fragment, revision):
            self.assertEqual(window.session.revision, revision)
            for card, detail in ((window.navigator.acquisition_card, window.navigator.acquisition_detail),
                                 (window.inspector_acquisition_card, window.inspector_acquisition_detail)):
                self.assertFalse(card.isHidden())
                self.assertIn(fragment, detail.text())

        try:
            window.select(*experiment('wedge'))
            revision = window.session.revision
            window.adjust('mode', 2)
            check('未记录暗环', revision)
            window.record_diameter()
            check('1 级暗环', revision + 1)
            self.assertFalse(window.screen_update.isActive())
            window.adjust('w', window.params['w'] + 1)
            check('未记录暗环', revision + 1)

            window.select(*experiment('hologram'))
            revision = window.session.revision
            window.record_hologram()
            check('已曝光底片：A', revision + 1)
            window.adjust('stage', 1)
            self.assertFalse(window.acquisition_section.isHidden())
            self.assertTrue(window.record_hologram_button.isHidden())
            check('已曝光底片：A', revision + 1)

            window.select(*experiment('polarimeter'))
            revision = window.session.revision
            window.adjust('setting', 1)
            window.record_polar_action('record')
            check('1/6 通道（H）', revision + 1)
            self.assertFalse(window.screen_update.isActive())
            window.adjust('sample', (window.params['sample'] + 1) % 3)
            check('0/6 通道', revision + 1)

            window.select(*experiment('whitescan'))
            revision = window.session.revision
            window.acquire_surface()
            check('已完成', revision + 1)
            self.assertTrue(window.view_buttons['surface'].isEnabled())
            window.adjust('sample', (window.params['sample'] + 1) % 2)
            self.assertIsNone(window.session.white_scan)
            check('尚未采集', revision + 1)
            self.assertFalse(window.view_buttons['surface'].isEnabled())
        finally:
            window.close()


if __name__ == '__main__':
    unittest.main()
