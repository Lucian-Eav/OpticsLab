import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt5.QtCore import Qt, QThreadPool
from PyQt5.QtGui import QPalette
from PyQt5.QtWidgets import QApplication, QLabel, QPushButton

from src.catalog_index import (CATALOG, DOMAINS, domain_counts, experiments_by_domain,
                               search_experiments, validate_catalog)
from src.desktop import Window, make_app
from src.views.style import TOKENS
from src.experiments import THEMES
from src.views.home import HomePage


GROUPS = {
    '几何光学': 'pinhole snell_depth fermat_path thin_lens thick_lens mirror_caustic spherical_aberration coma_astigmatism field_distortion stops_pupils grin_mirage tir_prisms',
    '波动光学': 'beats standing fdtd interface ftir ghshift film double youngpol virtual localization michelson fresnel babinet zones talbot grating',
    '高斯光束与激光': 'fp cavity_decay rect_cavity dual_cavity gaussian_beam gaussian_lens hermite_gauss laguerre_gauss beam_m2 cavity_stability laser_rates qswitch_modelock',
    '傅里叶光学': 'aperturefield airy imagequality fourierbench hologram fourier_props speckle_polygon zernike_psf phase_contrast gs_cgh optical_correlator',
    '偏振光学': 'window tirpolar vectorlight polarimeter waveplate compensator calcite crystal prisms rotation lcdpixel poincare_mueller',
    '光与物质相互作用': 'oscillator beer_lambert drude_metal rabi_saturation rayleigh dipole mie_scattering blackbody_planck photoelectric boundary spr_kretschmann shg_phase_match',
    '色散与光谱': 'material pulse prism_sellmeier achromatic_doublet filmcolor bragg michelsonlab fplab fts_spectrometer voigt_broadening gratingspec',
    '光学仪器与系统': 'wedge whitescan heterodyne slab rect_guide coupler ring psi_unwrap step_fiber telescope_microscope shack_hartmann oct_tomography',
}


class Catalog(unittest.TestCase):
    def test_registry_and_domains(self):
        self.assertTrue(validate_catalog(THEMES))
        self.assertEqual(tuple(GROUPS), DOMAINS)
        self.assertEqual(domain_counts(THEMES), (12, 17, 12, 11, 12, 12, 11, 12))
        self.assertEqual(len(CATALOG), 104)
        with self.assertRaises(TypeError):
            CATALOG['extra'] = CATALOG['double']
        with self.assertRaises(ValueError):
            validate_catalog(THEMES[:-1])
        for domain, keys in GROUPS.items():
            rows = experiments_by_domain(THEMES, domain)
            self.assertCountEqual([row[3].key for row in rows], keys.split())
            for ti, ei, theme, exp, entry in rows:
                self.assertIs(THEMES[ti].experiments[ei], exp)
                self.assertIs(CATALOG[exp.key], entry)
                self.assertTrue(entry.phenomena and entry.aliases and entry.summary)

    def test_search_fields_and_primary_filter(self):
        def keys(query, domain=None):
            return [row[3].key for row in search_experiments(THEMES, query, domain)]
        for alias in ('迈克耳孙', '迈克尔逊'):
            self.assertCountEqual(keys(alias), ['michelson', 'michelsonlab'])
            self.assertEqual(keys(alias, '色散与光谱'), ['michelsonlab'])
        self.assertEqual(keys('激光耦入 导模'), ['slab'])


class Hub(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or make_app()

    def setUp(self):
        self.w = Window()
        self.w.show()
        self.home = self.w.home_page
        self.app.processEvents()

    def tearDown(self):
        self.w.space_editor._dirty = self.w.axis_editor._dirty = False
        self.w.close()
        QThreadPool.globalInstance().waitForDone(10000)
        self.app.processEvents()
        self.w.deleteLater()

    def test_domain_results_and_original_readings(self):
        h = self.home
        self.w.show_library()
        for domain, keys in GROUPS.items():
            h.domain_buttons[domain].click()
            items = [h.results.item(i) for i in range(h.results.count())]
            self.assertCountEqual([x.data(Qt.UserRole + 1) for x in items if x.data(Qt.UserRole + 1)], keys.split())
            if domain in ('傅里叶光学', '偏振光学', '色散与光谱', '光学仪器与系统'):
                key = items[0].data(Qt.UserRole + 1)
                h.results.itemClicked.emit(items[0])
                self.assertEqual(self.w.current.key, key)
                self.assertTrue(self.w.result.readings)
                self.w.show_library()
        h.back_domains_button.click()
        self.assertFalse(h.results.isVisible())
        self.assertTrue(h.domains_panel.isVisible())

    def test_default_center_and_domain_search(self):
        h = self.home
        self.assertTrue(h.isVisible())
        self.assertTrue(self.w.hub_buttons['实验中心'].isChecked())
        self.assertEqual(TOKENS['brand_primary'], '#8154D9')
        self.assertNotEqual(TOKENS['app_bg'], '#000000')
        self.assertNotEqual(self.app.palette().color(QPalette.Window).name(), '#000000')
        self.assertTrue(h.domains_panel.isVisible())
        self.assertEqual(tuple(h.domain_buttons), DOMAINS)
        self.assertTrue(all(button.isVisible() for button in h.domain_buttons.values()))
        for kind in (QLabel, QPushButton):
            self.assertFalse(any('教材六章' in child.text() for child in h.findChildren(kind)))
        h.domain_buttons['几何光学'].click()
        self.assertTrue(h.results.isVisible())
        self.assertFalse(h.domains_panel.isVisible())
        h.back_domains_button.click()
        h.domain_buttons['色散与光谱'].click()
        self.assertIn('michelsonlab', [h.results.item(i).data(Qt.UserRole+1) for i in range(h.results.count())])
        h.back_domains_button.click()
        self.assertTrue(h.domains_panel.isVisible())
        self.assertFalse(h.results.isVisible())

    def test_home_without_routes_and_notice_close(self):
        home = HomePage(lambda *args: None)
        home.show()
        self.app.processEvents()
        self.assertEqual(len(home.domain_buttons), 8)
        self.assertTrue(home.domains_panel.isVisible())
        home.open_domain('几何光学')
        ray = next(item for item in map(home.results.item, range(home.results.count()))
                   if item.data(Qt.UserRole) == 'open_ray')
        self.assertFalse(ray.flags() & Qt.ItemIsEnabled)
        home.back_domains_button.click()
        self.assertTrue(home.domains_panel.isVisible())
        home.close()
        home.deleteLater()

    def test_routes_preserve_benches_and_current_lesson(self):
        w, h = self.w, self.home
        self.assertTrue(h.isVisible())
        w.show_space()
        self.assertTrue(w.space_editor.isVisible())
        w.space_editor.add_element('lens')
        lens = w.space_editor.selected_id
        w.show_library()
        h.domain_buttons['几何光学'].click()
        w.hub_buttons['实验中心'].click()
        self.assertTrue(h.domains_panel.isVisible())
        for section, route, tool in [('自由光路', 'open_space', None), ('自由光路', 'open_axis', None),
                                     ('自由光路', 'open_ray', 'ray'), ('数据与分析', 'open_abcd', 'abcd'),
                                     ('数据与分析', 'open_external_lens', 'zemax')]:
            w.hub_buttons[section].click()
            w.subbuttons[tool or route.removeprefix('open_')].click()
            if tool:
                self.assertTrue(w.applied_page.isVisible())
                self.assertEqual(w.applied_page.tools.currentData(), tool)
            elif route == 'open_space':
                self.assertTrue(w.space_editor.isVisible())
                self.assertEqual(w.space_editor._element(lens).kind, 'lens')
                self.assertTrue(w.space_editor._dirty)
            else:
                self.assertTrue(w.axis_editor.isVisible())
            w.show_library()
        h.domain_buttons['波动光学'].click()
        h.open_result(h.results.currentItem())
        result = w.result
        w.show_library()
        w.hub_buttons['学习与实验指南'].click()
        self.app.processEvents()
        self.assertTrue(w.lesson_page.isVisible())
        self.assertIs(w.result, result)
        w.lesson_page.back.click()
        self.assertTrue(w.page.isVisible())
        self.assertFalse(any('Zemax' in b.text() for b in w.physical_page.findChildren(QPushButton)))
