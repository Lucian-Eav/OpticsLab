"""Time-of-flight, impedance, scattering and causality checks for the Yee lab."""

import unittest

import numpy as np
from scipy.interpolate import CubicSpline

from src.experiments.fdtd_lab import EXPERIMENTS, C, TIMES, X, _physical, _run


LAB = EXPERIMENTS[0]


def observe(**settings):
    return LAB.solve(LAB.defaults() | settings)


def measured_rt(result):
    return np.array([float(value.rstrip("%")) / 100 for _, value in result.readings[1:]])


def analytic_rt(wavelength_um, stack):
    """Transfer matrix of homogeneous films between two vacuum half-spaces."""
    matrix = np.eye(2, dtype=complex)
    for n, thickness in stack:
        phase = 2 * np.pi * n * thickness / wavelength_um
        diagonals = np.cos(phase)
        off_diagonal = -1j * np.sin(phase)
        matrix = matrix @ np.array(
            [[diagonals, off_diagonal / n], [off_diagonal * n, diagonals]]
        )
    e, h = matrix @ np.ones(2)
    return np.abs([(e - h) / (e + h), 2 / (e + h)]) ** 2


class MaxwellTimeDomain(unittest.TestCase):
    def test_vacuum_flight_time_and_wave_impedance(self):
        observed = observe(layers=0, time=23)
        a, b, reflected = [y for _, y in observed.trace.curves]
        measured_delay = TIMES[np.argmax(abs(b))] - TIMES[np.argmax(abs(a))]
        self.assertAlmostEqual(measured_delay, (10 - 3) / C, delta=0.26)
        self.assertLess(np.max(abs(a[TIMES > 50])), 0.001)  # outgoing pulse leaves the domain
        np.testing.assert_array_equal(reflected, 0)
        e, scaled_h = observed.panels[0].data[:, X > 2]
        self.assertGreater(np.max(abs(e)), 0.95)
        self.assertLess(np.max(abs(e - scaled_h)), 0.005)

    def test_first_return_has_fresnel_amplitude_and_phase(self):
        observed = observe(d1=2)
        a, _, reflected = [y for _, y in observed.trace.curves]
        # Isolate the return from the front face before any back-face echo.
        early = (TIMES > 21) & (TIMES < 35)
        delay = 2 * (5 - 3) / C
        # Sub-frame translation must preserve the optical carrier amplitude.
        incident = CubicSpline(TIMES, a)(TIMES[early] - delay)
        self.assertAlmostEqual(np.dot(reflected[early], incident) / np.dot(incident, incident),
                               (1 - 1.5) / (1 + 1.5), delta=0.004)

    def test_lossless_stack_scattering_agrees_with_transfer_matrix(self):
        for layers in (1, 2):
            with self.subTest(layers=layers):
                films = [(1.5, 0.1), (2, 0.20)][:layers]
                result = observe(source=2, layers=layers, d1=0.1, d2=0.20)
                powers = measured_rt(result)
                np.testing.assert_allclose(powers, analytic_rt(0.6, films), atol=0.005)
                self.assertAlmostEqual(np.sum(powers), 1, delta=0.003)

    def test_lorentz_film_scattering_at_and_off_resonance(self):
        for wavelength_nm in (500, 600, 700):
            with self.subTest(wavelength_nm=wavelength_nm):
                frequency_ratio = 600 / wavelength_nm
                epsilon = 1.5**2 + 0.45 / (1 - frequency_ratio**2 - 0.10j * frequency_ratio)
                predicted = analytic_rt(wavelength_nm / 1000, [(np.sqrt(epsilon), 0.2)])
                powers = measured_rt(observe(source=2, material=1, d1=0.2, w=wavelength_nm))
                np.testing.assert_allclose(powers, predicted, atol=0.008)
                self.assertLess(np.sum(powers), 0.99)

    def test_observing_a_new_time_or_moving_probes_uses_same_field_movie(self):
        v = LAB.defaults()
        initial = LAB.solve(v)
        count_before = _run.cache_info().misses
        moved = LAB.solve(v | {"time": 39.25, "probe_a": 4.0, "probe_b": 11.25})
        self.assertEqual(_run.cache_info().misses, count_before)
        self.assertEqual(moved.trace.marker, 39.25)
        self.assertGreater(np.max(np.abs(initial.trace.curves[0][1] - moved.trace.curves[0][1])), 0.5)
        movie = _physical(v)
        np.testing.assert_array_equal(moved.panels[0].data[0], movie.electric[157])
        np.testing.assert_array_equal(moved.trace.curves[1][1], movie.electric[:, 1125])

    def test_moving_source_or_sample_delays_first_echo_by_optical_distance(self):
        # Keep pulses far apart: the first return from the front has negative E.
        def first_minimum(**settings):
            reflected = observe(d1=2, **settings).trace.curves[2][1]
            return TIMES[np.flatnonzero(TIMES < 38)[np.argmin(reflected[TIMES < 38])]]

        reference_time = first_minimum()
        self.assertAlmostEqual(first_minimum(source_x=0.5) - reference_time, 0.75 / C, delta=0.27)
        self.assertAlmostEqual(first_minimum(layer_x=5.5) - reference_time, 2 * 0.50 / C, delta=0.27)

    def test_both_extreme_double_layer_settings_remain_finite(self):
        for source in (0, 1, 2):
            for wavelength, n, d in [(450, 2.5, 2.0), (800, 1.0, 0.1)]:
                with self.subTest(source=source, wavelength=wavelength):
                    result = observe(source=source, layers=2, material=1, w=wavelength,
                                     n1=n, n2=n, d1=d, d2=d, time=100.0)
                    for item in result.panels:
                        self.assertTrue(np.isfinite(item.data).all())
                        self.assertLess(np.max(np.abs(item.data)), 5)
                    self.assertTrue(np.isfinite(measured_rt(result)).all())


if __name__ == "__main__":
    unittest.main()
