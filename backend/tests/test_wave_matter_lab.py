"""Checks for probe readings, angular nulls, phase lag and conserved flux."""

import unittest

import numpy as np

from src.experiments.wave_matter_lab import EXPERIMENTS
from src.experiments.waves import material


BY_KEY = {exp.key: exp for exp in EXPERIMENTS}


def solve(key, **values):
    experiment = BY_KEY[key]
    return experiment.solve(experiment.defaults() | values)


class WaveMatterLab(unittest.TestCase):
    def test_true_nodes_persist_in_time_and_shift_with_phase(self):
        # At λ=600 nm and φ=0 the first two positive nodes are 0.15 and 0.45 µm.
        for x in (0.15, 0.45):
            for time in (0, 60, 155, 267):
                result = solve("standing", w=600, probe=x, time=time)
                self.assertEqual(float(result.readings[0][1]), 0)
                self.assertEqual(result.readings[1][1], "0.300 μm")
                self.assertEqual(float(result.readings[2][1]), 0)
        shifted = solve("standing", w=600, phase=180, probe=0)
        self.assertEqual(float(shifted.readings[0][1]), 0)
        reversed_field = solve("standing", w=600, time=180, probe=0)
        self.assertEqual(float(reversed_field.readings[0][1]), -2)

    def test_forward_and_backward_energy_transport_and_partial_nodes(self):
        for ratio, net in ((0, 1), (0.5, 0.75), (2, -3)):
            result = solve("standing", w=600, ratio=ratio, probe=0.15, time=90)
            self.assertAlmostEqual(float(result.readings[2][1]), net)
            self.assertAlmostEqual(float(result.readings[0][1]), 1 - ratio)
            self.assertNotIn("波节", result.readings[1][0])

    def test_spherical_geometric_spreading_and_shell_power(self):
        # Probe ratio and conservation for a changed source power, away from defaults.
        result = solve("sphere", power=1.5, r1=0.8, r2=1.6)
        profile = result.trace
        sample = lambda curve: np.interp([0.8, 1.6], profile.x, profile.curves[curve][1])
        a, b = sample(0)
        self.assertAlmostEqual(a / b, 2)
        a, b = sample(1)
        self.assertAlmostEqual(a / b, 4)
        np.testing.assert_allclose(profile.curves[2][1], 1.5)
        for (_, value), radius in zip(result.readings[:2], (0.8, 1.6)):
            intensity = float(value.split()[0])
            self.assertAlmostEqual(intensity * 4 * np.pi * radius**2, 1.5, delta=0.002)
        self.assertEqual(result.readings[2][1], "1.50 / 1.50 mW")
        other_phase = solve("sphere", power=1.5, r1=0.8, r2=1.6, time=180)
        np.testing.assert_allclose(other_phase.panels[0].data, -result.panels[0].data, atol=1e-13)
        self.assertEqual(other_phase.readings, result.readings)

    def test_oscillator_displacement_and_polarization_at_resonance(self):
        out = solve("oscillator", freq=1, damping=0.2, strength=0.5, time=90)
        e, p, displacement = (y for _, y in out.trace.curves)
        self.assertEqual(out.trace.marker, 90)
        self.assertAlmostEqual(e[0], 1)
        self.assertAlmostEqual(p[0], 0)
        self.assertAlmostEqual(p[90], 2.5)
        self.assertAlmostEqual(displacement[90], -5)
        _, marker_p, _ = out.panels[0].paths[1]
        self.assertAlmostEqual(marker_p[-1], p[90])
        self.assertEqual(out.readings[0][1], "90.0°")

    def test_dispersion_matches_material_and_fixed_thickness_absorption(self):
        parameters = dict(freq=1, damping=0.15, strength=0.55)
        trace = solve("oscillator", view=1, **parameters).trace
        legacy = material(parameters).trace
        for idx in (0, 1):
            wanted = np.interp(trace.x, legacy.x, legacy.curves[idx][1])
            np.testing.assert_allclose(trace.curves[idx][1], wanted, atol=2e-4)
        n, extinction, trans = (y for _, y in trace.curves)
        at_resonance = np.argmin(abs(trace.x - 1))
        self.assertAlmostEqual(n[at_resonance], 1.5492, delta=0.001)
        self.assertAlmostEqual(extinction[at_resonance], 1.183, delta=0.001)
        self.assertAlmostEqual(trans[at_resonance], 0.0243, delta=0.0001)
        damped = solve("oscillator", freq=1, damping=0.3, strength=0.55, view=1).trace
        self.assertGreater(damped.curves[2][1][at_resonance], trans[at_resonance])

    def test_side_detector_nulls_rotation_and_unpolarized_average(self):
        for axis, phi, expected in ((0, 0, 0), (0, 90, 1), (42, 42, 0), (42, 87, 0.5)):
            out = solve("dipole", mode=0, axis=axis, phi=phi)
            self.assertAlmostEqual(float(out.readings[0][1]), expected)
            self.assertAlmostEqual(float(out.readings[1][1]), expected)
        unpolarized = solve("dipole", mode=1, phi=31, axis=24).trace
        rays = [solve("dipole", mode=0, phi=31, axis=a).trace.curves[0][1] for a in (24, 114)]
        np.testing.assert_allclose(unpolarized.curves[0][1], np.mean(rays, axis=0), atol=1e-14)
        for theta, expected in ((0, 1), (90, 0.5), (180, 1)):
            self.assertAlmostEqual(np.interp(theta, unpolarized.x, unpolarized.curves[0][1]), expected)

    def test_renderer_contract_at_control_limits(self):
        for exp in EXPERIMENTS:
            for knob in exp.knobs:
                for value in (knob.low, knob.high):
                    with self.subTest(exp=exp.key, knob=knob.key, value=value):
                        result = solve(exp.key, **{knob.key: value})
                        self.assertLessEqual(len(result.readings), 3)
                        self.assertLessEqual(len(result.trace.curves), 3)
                        for _, values in result.trace.curves:
                            self.assertEqual(values.shape, result.trace.x.shape)
                            self.assertTrue(np.isfinite(values).all())
                        for field in result.panels:
                            self.assertTrue(np.isfinite(field.data).all())
                            for xs, ys, _ in field.paths:
                                self.assertTrue(np.isfinite(xs).all() and np.isfinite(ys).all())
