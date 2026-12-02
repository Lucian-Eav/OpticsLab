"""Textbook limits that should survive changes to the models and the UI."""

import unittest

import numpy as np

from src.experiments import THEMES
from src.experiments.guides import slab_roots
from src.experiments.interfaces import coefficients

EXPERIMENTS = {e.key: e for t in THEMES for e in t.experiments}


def solve(key, **changes):
    e = EXPERIMENTS[key]
    return e.solve(e.defaults() | changes)


class PhysicsChecks(unittest.TestCase):
    def test_all_parameter_endpoints_and_choices_are_finite(self):
        for e in EXPERIMENTS.values():
            for k in e.knobs:
                for value in range(len(k.choices)) if k.choices else (k.low, k.high):
                    with self.subTest(experiment=e.key, parameter=k.key, value=value):
                        r = solve(e.key, **{k.key: value})
                        for p in r.panels:
                            self.assertTrue(np.isfinite(p.data).all())
                        for _, y in r.trace.curves:
                            self.assertTrue(np.isfinite(y).all())

    def test_double_slit_missing_order_and_visibility(self):
        # x=±7 mm is order ±3 and the first envelope zero.
        trace = solve("double", a=0.09, d=0.27, w=525, z=1.2).trace
        self.assertAlmostEqual(np.interp(7, trace.x, trace.curves[0][1]), 0, places=9)
        washed = solve("double", w=500, d=0.25, source=2).trace
        # source width λ/d makes the spatial coherence factor zero.
        np.testing.assert_allclose(washed.curves[0][1], washed.curves[1][1], atol=1e-12)

    def test_moving_mirror_half_wavelength_returns_same_signal(self):
        a = solve("michelson", w=600, move=0).panels[0].data
        b = solve("michelson", w=600, move=0.3).panels[0].data
        half = solve("michelson", w=600, move=0.15).panels[0].data
        np.testing.assert_allclose(a, b, atol=1e-13)
        np.testing.assert_allclose(a + half, 1, atol=1e-13)

    def test_fresnel_interface(self):
        r, t, c = coefficients(np.arctan(1.5), 1, 1.5, 1)
        self.assertAlmostEqual(abs(r), 0)
        self.assertAlmostEqual(abs(t) ** 2 * 1.5 * c.real / np.cos(np.arctan(1.5)), 1)
        r, _, ct = coefficients(np.deg2rad(50), 1.5, 1, 0)
        self.assertAlmostEqual(abs(r), 1)
        self.assertGreater(ct.imag, 0)

    def test_fourier_masks(self):
        uniform = solve("abbe", mask=3).trace.curves[0][1]
        self.assertAlmostEqual(np.ptp(uniform), 0)
        horizontal = solve("abbe", mask=1).panels[2].data
        self.assertLess(np.max(np.abs(np.diff(horizontal, axis=0))), 1e-10)
        self.assertGreater(np.ptp(horizontal[0]), 0.1)

    def test_circular_polarization_and_crystal_axis(self):
        values = solve("waveplate", axis=45, delay=90).trace.curves[0][1]
        np.testing.assert_allclose(values, 0.5, atol=1e-12)
        trace = solve("crystal").trace
        self.assertAlmostEqual(trace.curves[0][1][0], trace.curves[1][1][0])

    def test_slab_cutoff_and_ring_critical_coupling(self):
        self.assertEqual(len(slab_roots(0.4, 1.55)), 1)
        for _, _, neff in slab_roots(2, 0.6):
            self.assertTrue(1.45 < neff < 1.5)
        tr = solve("ring", K=0.19, loss=0.9).trace
        self.assertAlmostEqual(np.interp(0, tr.x, tr.curves[0][1]), 0)
        p1, p2 = [y for _, y in solve("coupler").trace.curves]
        np.testing.assert_allclose(p1 + p2, 1)
