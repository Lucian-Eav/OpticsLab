"""Numerical contracts for the window camera and one-sided field probes."""

import unittest

import numpy as np

from src.experiments.interface_measure import (
    EXPERIMENTS, SAMPLE_INDICES, component_waves, probe_field, wave_vectors, window_powers,
)


class WindowRadiometry(unittest.TestCase):
    def test_complementary_analyzers_reconstruct_unfiltered_image_in_linear_light(self):
        experiment = EXPERIMENTS[0]
        v = dict(experiment.defaults(), axis=28, angle=65)
        def photo(**changes):
            return experiment.solve(dict(v, **changes)).panels[0].data

        full_frame = photo(analyzer=0)
        np.testing.assert_allclose(photo() + photo(axis=118), full_frame, rtol=3e-7, atol=2e-8)
        np.testing.assert_allclose(photo(inside=0) + photo(outside=0), photo(), rtol=1e-7)
        self.assertEqual(full_frame.shape[-1], 3)
        self.assertGreater(np.max(np.ptp(full_frame, axis=-1)), 0.1)
        self.assertFalse(photo(outside=0, inside=0).any())

    def test_brewster_extinction_and_normal_incidence_for_every_sample(self):
        for index in SAMPLE_INDICES:
            brewster = np.rad2deg(np.arctan(index))
            rs, ts = window_powers(brewster, 0, index)
            rp, tp = window_powers(brewster, 90, index)
            self.assertLess(rp, 1e-27)
            self.assertAlmostEqual(tp, 0.5)
            self.assertGreater(rs, 0.025)
            self.assertAlmostEqual(rs+ts, 0.5)
            for axis in (0, 45, 90):
                r, t = window_powers(0, axis, index)
                self.assertAlmostEqual(2*r, ((index-1)/(index+1))**2)
                self.assertAlmostEqual(2*(r+t), 1)

    def test_index_estimate_uses_student_reading_independent_of_unknown_and_live_angle(self):
        exp = EXPERIMENTS[0]
        v = dict(exp.defaults(), mode=1, measured_angle=52.0, reveal=0)
        for i, n in enumerate(SAMPLE_INDICES):
            result = exp.solve(dict(v, sample=i, angle=35+i))
            self.assertEqual(result.readings[-1][1], f"{np.tan(np.deg2rad(52)):.3f}")
            theta = result.trace.x[np.argmin(result.trace.curves[0][1])]
            self.assertAlmostEqual(np.tan(np.deg2rad(theta)), n, delta=.003)
            self.assertEqual(result.trace.pick_x, "measured_angle")
            self.assertNotIn(f"n={n:.3f}", result.scale)
            checked = exp.solve(dict(v, sample=i, reveal=1))
            self.assertIn(f"n={n:.3f}", checked.scale)


class ElectromagneticProbe(unittest.TestCase):
    def test_vector_fields_obey_all_four_boundary_laws_and_normal_power_conservation(self):
        # Include a magnetic contrast, exact normal incidence, evanescence, and matched media.
        for n1, n2, mu, angle in ((1, 1.5, 1, 45), (1.3, 1.9, 1.7, 68), (1.5, 1, 1.2, 62),
                                   (1.65, 1.22, 0.6, 0), (1, 1, 1, 80)):
            for pol in (0, 1):
                fields = wave_vectors(n1, n2, mu, np.deg2rad(angle), pol)
                (_, ei, hi), (_, er, hr), (_, et, ht) = fields
                np.testing.assert_allclose((ei+er)[:2], et[:2], atol=1e-13)
                np.testing.assert_allclose((hi+hr)[:2], ht[:2], atol=1e-13)
                np.testing.assert_allclose(n1**2*(ei+er)[2], n2**2/mu*et[2], atol=1e-13)
                np.testing.assert_allclose((hi+hr)[2], mu*ht[2], atol=1e-13)
                nflux = [np.cross(e, h.conj()).real[2] for _, e, h in fields]
                self.assertAlmostEqual(nflux[0]+nflux[1], nflux[2], places=12)

    def test_measured_jump_agrees_with_material_laws_in_identical_lab_axes(self):
        v = EXPERIMENTS[1].defaults()
        for pol, mu, component, ratio in ((1, 1, 4, 1/2.25), (1, 1, 5, 2.25),
                                           (0, 1.5, 6, 1/1.5), (0, 1.5, 7, 1.5)):
            kz, amps, _ = component_waves(dict(v, mu2=mu, pol=pol, component=component))
            left = probe_field(0, kz, amps, right=False)
            right = probe_field(0, kz, amps, right=True)
            self.assertGreater(abs(left), 0.1)
            self.assertAlmostEqual((right/left).real, ratio, places=13)

    def test_evanescent_probe_measures_correct_decay_length_and_nonzero_field(self):
        v = dict(EXPERIMENTS[1].defaults(), n1=1.5, n2=1, angle=55, pol=0, component=0)
        kz, amps, _ = component_waves(v)
        decay = 2*np.pi*np.sqrt((1.5*np.sin(np.deg2rad(55)))**2-1)
        interface, one_length = probe_field(np.array((0, 1/decay)), kz, amps)
        self.assertGreater(abs(interface), 0.5)
        self.assertAlmostEqual(abs(one_length/interface), 1/np.e)
        np.testing.assert_allclose(amps[0]+amps[1], amps[2], atol=1e-13)

    def test_spatial_trace_preserves_finite_one_sided_jump_at_zero(self):
        exp = EXPERIMENTS[1]
        result = exp.solve(dict(exp.defaults(), probe=0))
        ix = np.flatnonzero(result.trace.x == 0)
        self.assertEqual(len(ix), 2)
        lhs, rhs = result.trace.curves[0][1][ix]
        self.assertAlmostEqual(lhs, -0.772, places=3)
        self.assertAlmostEqual(rhs, -0.343, places=3)
        self.assertEqual(result.readings[1][1], result.readings[2][1])
