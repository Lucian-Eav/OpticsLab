"""Independent checks on transverse overlap, supermode beating and PEC fields."""
import unittest

import numpy as np
from scipy.integrate import trapezoid

from src.experiments import guide_modes as lab


class GuideModes(unittest.TestCase):
    def setUp(self):
        self.s, self.c, self.r = [e.defaults() for e in lab.EXPERIMENTS]

    def test_slab_orthonormality_and_launch_parity(self):
        x = np.linspace(-20, 20, 20001)
        beta, fields, weights = lab.slab_launch(self.s | {"offset": 0}, x)
        self.assertEqual(len(beta), 2)
        gram = trapezoid(fields[:, None] * fields[None, :], x, axis=-1)
        np.testing.assert_allclose(gram, np.eye(2), atol=1e-7)
        self.assertLess(abs(weights[1]), 1e-10)
        v = self.s | {"offset": 0.55}
        _, _, weights = lab.slab_launch(v, x)
        self.assertGreater(abs(weights[1]), 0.2)
        self.assertLess(sum(weights**2), 1)
        values = trapezoid(fields * lab.input_gaussian(x, v["waist"], v["offset"]), x)
        np.testing.assert_allclose(values, weights, atol=2e-7)

    def test_slab_output_repeats_after_full_beat_and_mirrors_at_half(self):
        x = np.linspace(-4, 4, 401)
        beta, _, weights = lab.slab_launch(self.s, x)
        self.assertGreater(abs(weights[1]), .1)
        beat = 2*np.pi / (beta[0] - beta[1])
        trace = lambda z: lab.slab(self.s | {"z": z}).trace.curves[1][1]
        initial = trace(0)
        np.testing.assert_allclose(trace(beat/2), initial[::-1], atol=1e-10)
        np.testing.assert_allclose(trace(beat), initial, atol=1e-10)
        cutoff = lab.slab(self.s | {"mode": 1, "w": 850, "d": 1, "m": 1})
        self.assertFalse(cutoff.panels[0].data.any())
        self.assertFalse(cutoff.panels[1].data.any())
        self.assertIn("截止", str(cutoff.readings))
        launch_camera = lab.slab(self.s | {"z": 0}).panels[1].data
        mirror_camera = lab.slab(self.s | {"z": beat/2}).panels[1].data
        np.testing.assert_allclose(launch_camera[:, ::-1], mirror_camera, atol=1e-12)
        np.testing.assert_array_equal(launch_camera[0], launch_camera[-1])

    def test_coupler_prediction_parity_and_power_at_the_detector(self):
        bs, profiles = lab.pair_modes(self.c["gap"], np.linspace(-10, 10, 1001))
        self.assertGreater(bs[0], bs[1])
        np.testing.assert_allclose(profiles[0], profiles[0, ::-1], atol=1e-10)
        np.testing.assert_allclose(profiles[1], -profiles[1, ::-1], atol=1e-10)
        transfer = np.pi/(bs[0] - bs[1])/1000
        p = lab.coupler(self.c | {"z": transfer})
        self.assertAlmostEqual(float(dict(p.readings)["端口 2 功率"].strip("%"))/100, 1)
        for launch in (1, 2):
            r = lab.coupler(self.c | {"launch": launch})
            for _, curve in r.trace.curves:
                np.testing.assert_allclose(curve, .5, atol=1e-12)
        far, _ = lab.pair_modes(self.c["gap"] + .5, np.array([0., 1.]))
        self.assertLess(far[0]-far[1], bs[0]-bs[1])
        detuned = lab.coupler(self.c | {"model": 1, "delta": 2, "k": 1})
        self.assertAlmostEqual(np.max(detuned.trace.curves[1][1]), .5, places=4)
        for _, powers in lab.coupler(self.c | {"model": 1, "delta": 2, "launch": 1}).trace.curves:
            np.testing.assert_allclose(powers, powers[0])

    def test_double_slab_material_interfaces_match_derivatives(self):
        gap = 1.0
        h = 1e-5
        for edge in (gap/2, gap/2 + lab.PAIR_WIDTH):
            x = edge + np.array([-h, 0, h])
            _, f = lab.pair_modes(gap, x)
            np.testing.assert_allclose((f[:, 2]-f[:, 1])/h, (f[:, 1]-f[:, 0])/h, atol=5e-5)

    def test_pec_walls_cutoff_and_axial_poynting(self):
        for index in range(len(lab.RECT_MODES)):
            v = self.r | {"mode": index, "f": 40}
            _, _, E, H, beta, fc = lab.pec_fields(v)
            ex, ey, ez = E
            for component in (ey, ez):
                np.testing.assert_allclose(component[:, [0, -1]], 0, atol=1e-12)
            for component in (ex, ez):
                np.testing.assert_allclose(component[[0, -1], :], 0, atol=1e-12)
            self.assertGreater(beta.real, 0)
            self.assertGreater(np.max(lab.axial_flux(E, H)), 0)
            _, _, E, H, beta, _ = lab.pec_fields(v | {"f": .9*fc})
            self.assertGreater(beta.imag, 0)
            np.testing.assert_allclose(lab.axial_flux(E, H), 0, atol=1e-14)
            threshold = lab.rect_guide(v | {"f": fc, "field": 2})
            np.testing.assert_array_equal(threshold.panels[0].data, 0)
            self.assertIn("临界", str(threshold.readings))

    def test_below_cutoff_exponential_decay_and_frequency_scale(self):
        v = self.r | {"a": 22.86, "b": 10.16, "mode": 0, "field": 0, "f": 5}
        _, _, _, _, beta, fc = lab.pec_fields(v)
        self.assertAlmostEqual(fc, 6.55714, delta=.0001)
        first = lab.rect_guide(v | {"z": 0}).panels[0].data
        next_plane = lab.rect_guide(v | {"z": 8}).panels[0].data
        np.testing.assert_allclose(next_plane, first*np.exp(-8*beta.imag), atol=1e-10)
        above = lab.rect_guide(v | {"f": 10, "field": 2})
        s = above.panels[0].data
        np.testing.assert_allclose(s, np.broadcast_to(s[0], s.shape))
        np.testing.assert_allclose(s[:, s.shape[1]//2], 1)


if __name__ == "__main__":
    unittest.main()
