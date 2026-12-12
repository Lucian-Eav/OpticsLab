import unittest

import numpy as np

from src import polar_catalog
from src.experiments import vector_light as lab


class PolarizedSuperposition(unittest.TestCase):
    def setUp(self):
        self.values = lab.EXPERIMENTS[0].defaults()

    def test_opposite_circular_inputs_form_a_line_at_half_the_relative_phase(self):
        times = np.arange(101) / 100
        for delta in (-167, -90, 0, 36, 90, 180):
            with self.subTest(delta=delta):
                v = self.values | {"pol1": 2, "pol2": 3, "delta": delta}
                _, _, (x, y) = lab.electric_channels(v, .18, times)
                angle = np.deg2rad(delta / 2)
                # Perpendicular projection vanishes for the full period.
                np.testing.assert_allclose(y*np.cos(angle)-x*np.sin(angle), 0, atol=1e-14)
                expected = np.sqrt(2) * np.cos(2*np.pi*(.18-times) + angle)
                np.testing.assert_allclose(x*np.cos(angle)+y*np.sin(angle), expected, atol=1e-14)
                self.assertEqual(dict(lab.solve(v).readings)["合成偏振态"], "线偏振")

    def test_constructive_and_destructive_interference_for_all_source_polarizations(self):
        for polarization in range(4):
            with self.subTest(polarization=polarization):
                v = self.values | {"pol1": polarization, "pol2": polarization}
                single = lab.solve(v | {"ay": 0}).panels[0].data
                bright = lab.solve(v | {"delta": 0}).panels[0].data
                np.testing.assert_allclose(bright, 4 * single)
                for delta in (-180, 180):
                    v["delta"] = delta
                    self.assertFalse(np.any(lab.fields(v, 1.12, np.arange(16)/16)))
                    result = lab.solve(v)
                    self.assertFalse(result.panels[0].data.any())
                    self.assertEqual(dict(result.readings)["合成偏振态"], "无光")
                    self.assertEqual(dict(result.readings)["主轴方位"], "—")

    def test_source_normalization_handedness_and_single_input_limit(self):
        z, t = 0, np.array([0, .25])
        for source, sign, name in ((2, 1, "左旋"), (3, -1, "右旋")):
            v = self.values | {"pol1": source, "ax": 1.3, "ay": 0}
            first, second, total = lab.electric_channels(v, z, t)
            expected = 1.3*np.array([[1, 0], [0, sign]])/np.sqrt(2)
            np.testing.assert_allclose(first, expected, atol=1e-14)
            np.testing.assert_array_equal(second, np.zeros((2, 2)))
            np.testing.assert_array_equal(first, total)
            result = lab.solve(v)
            self.assertEqual(dict(result.readings)["合成偏振态"], "圆偏振 · "+name)
            self.assertEqual(dict(result.readings)["主轴方位"], "—")
            np.testing.assert_allclose(result.panels[0].data * lab.SENSOR_REFERENCE, 1.3**2/(2*lab.Z0))

    def test_every_basis_pair_obeys_superposition_and_poynting_flux(self):
        z = np.array([0, .12, .7])[:, None]
        t = np.arange(256)/256
        for pol1 in range(4):
            for pol2 in range(4):
                v = self.values | {"pol1": pol1, "pol2": pol2, "delta": 37,
                                   "ax": .75, "ay": 1.25, "index": 1.54}
                a, b, total = map(np.asarray, lab.electric_channels(v, z, t))
                np.testing.assert_allclose(a+b, total, atol=1e-14)
                ex, ey, hx, hy, flux = lab.fields(v, z, t)
                np.testing.assert_allclose(hx, -ey * v["index"]/lab.Z0)
                np.testing.assert_allclose(hy, ex * v["index"]/lab.Z0)
                camera = lab.solve(v).panels[0].data[0, 0] * lab.SENSOR_REFERENCE
                np.testing.assert_allclose(flux.mean(axis=1), camera)

    def test_legacy_inputs_and_new_catalog_presets(self):
        old = {key: value for key, value in self.values.items() if key not in ("pol1", "pol2")}
        np.testing.assert_array_equal(lab.fields(old, .13, .22), lab.fields(self.values, .13, .22))
        states = [dict(lab.solve(self.values | values).readings)["合成偏振态"]
                  for _, values in polar_catalog.PRESETS["vectorlight"]]
        self.assertEqual(states[:3], ["线偏振", "圆偏振 · 左旋", "圆偏振 · 右旋"])
        self.assertEqual(states[-3:], ["线偏振", "无光", "圆偏振 · 左旋"])
