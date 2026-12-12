import unittest
from types import SimpleNamespace

import numpy as np
from scipy.signal import find_peaks

from src.axis_wave import solve_wave


def element(kind, z, ident=None, **params):
    return SimpleNamespace(id=ident or kind, kind=kind, z_mm=z, params=params)


def bench(*elements):
    return SimpleNamespace(elements=elements)


def source(z=0, waist=1., angle=0):
    return element("source", z, wavelength_nm=532., waist_mm=waist, polarization_deg=angle)


def coordinates(result):
    count = result.intensity.shape[0]
    return (np.arange(count) - (count - 1) / 2) * (result.extent_mm / count)


class AxisPropagationTests(unittest.TestCase):
    def test_camera_and_source_guidance_and_downstream_independence(self):
        self.assertIsNone(solve_wave(bench()).intensity)
        self.assertIn("光源", solve_wave(bench(element("camera", 0))).message)
        self.assertIn("相机", solve_wave(bench(source())).message)
        front = element("camera", -2, "front")
        sensor = element("camera", 40, "screen")
        scene = bench(sensor, front, source(), element("aperture", 42, diameter_mm=.12))
        self.assertIsNone(solve_wave(scene, "front").intensity)
        self.assertIsNone(solve_wave(scene, "missing").intensity)
        result = solve_wave(scene)
        self.assertEqual(result.camera_id, "screen")
        bare = solve_wave(bench(source(), sensor))
        np.testing.assert_array_equal(result.intensity, bare.intensity)
        through = solve_wave(bench(source(), element("camera", 10, "observation"), sensor))
        np.testing.assert_array_equal(through.intensity, bare.intensity)

    def test_free_gaussian_size_and_finite_sensor_power(self):
        waist, wave_mm, distance = .13, .000532, 200.
        scene = bench(source(waist=waist), element("camera", distance))
        result = solve_wave(scene)
        x = coordinates(result)
        intensity = result.intensity
        measured = 2 * np.sqrt((intensity.sum(axis=0) * x**2).sum() / intensity.sum())
        predicted = waist * np.hypot(1, wave_mm * distance / (np.pi * waist**2))
        self.assertAlmostEqual(measured / predicted, 1., delta=.008)
        self.assertAlmostEqual(result.transmission, 1., delta=.001)
        estimated_power = intensity.sum() * (x[1] - x[0])**2
        self.assertAlmostEqual(estimated_power / (np.pi * waist**2 / 2), 1., delta=.002)

    def test_homogeneous_jones_chain_and_coincident_plate_order(self):
        analyser = element("polarizer", 5, angle_deg=90.)
        quarter = element("waveplate", 5, angle_deg=45., retardance_deg=90.)
        camera = element("camera", 20)
        def power(*plates):
            return solve_wave(bench(source(), *plates, camera)).transmission
        self.assertLess(power(analyser), 1e-12)
        self.assertAlmostEqual(power(quarter, analyser), .5, delta=.001)
        self.assertLess(power(analyser, quarter), 1e-12)
        self.assertAlmostEqual(power(element("polarizer", 3, angle_deg=30.)), .75, delta=.001)
        crossed = solve_wave(bench(source(), analyser, camera))
        self.assertEqual(crossed.intensity.max(), 0.)

    def test_thin_lens_forms_a_twofold_inverted_image(self):
        obj = element("object", 0, pattern=0, size_mm=.8)
        lens = element("lens", 150, f_mm=100., diameter_mm=2.4)
        field = bench(source(-10, 1.5), obj, lens, element("camera", 450))
        result = solve_wave(field)
        coords = coordinates(result)
        def region(x_range, y_range):
            xs = (coords > x_range[0]) & (coords < x_range[1])
            ys = (coords > y_range[0]) & (coords < y_range[1])
            return float(np.mean(result.intensity[np.ix_(ys, xs)]))
        # The upper horizontal stroke moves to y≈−0.7 mm, the left
        # vertical stroke to x≈+0.45 mm. The original height is 0.8 mm.
        bright_end = region((-.26, -.12), (-.74, -.61))
        bright_stem = region((.36, .47), (.40, .62))
        empty_end = region((-.26, -.12), (.61, .74))
        beyond_end = region((.36, .47), (.96, 1.1))
        self.assertGreater(bright_end, 8 * empty_end)
        self.assertGreater(bright_stem, 8 * beyond_end)
        self.assertGreater(min(bright_stem, bright_end), .035)

    def test_double_slit_fringe_pitch_matches_physical_screen_coordinates(self):
        result = solve_wave(bench(source(), element("double_slit", 20, width_mm=.08,
                                                    spacing_mm=.30), element("camera", 270)))
        x = coordinates(result)
        row = result.intensity[result.intensity.shape[0] // 2]
        peaks, _ = find_peaks(row, height=row.max() * .35,
                              distance=round(.22 / (x[1] - x[0])))
        first = x[peaks][x[peaks] > .17].min()
        self.assertAlmostEqual(first, .000532 * 250 / .30, delta=.035)

    def test_single_slit_first_minimum_and_grating_focal_orders(self):
        result = solve_wave(bench(source(), element("slit", 20, width_mm=.08),
                                  element("camera", 270)))
        x = coordinates(result)
        row = result.intensity[len(x) // 2]
        minima, _ = find_peaks(-row)
        first = x[minima][x[minima] > .4].min()
        self.assertAlmostEqual(first, .000532 * 250 / .08, delta=.08)
        focal = solve_wave(bench(source(), element("grating", 0, period_mm=.16),
                                 element("lens", 0, f_mm=100., diameter_mm=2.4),
                                 element("camera", 100)))
        x = coordinates(focal)
        row = focal.intensity[len(x) // 2]
        peaks, _ = find_peaks(row, height=.12 * row.max())
        first = x[peaks][x[peaks] > .1].min()
        self.assertAlmostEqual(first, .000532 * 100 / .16, delta=.02)

    def test_circular_stop_transmission_and_unresolved_lens_warning(self):
        scene = (source(), element("camera", 0))
        stop = element("aperture", 0, diameter_mm=.9)
        result = solve_wave(bench(*scene, stop))
        self.assertAlmostEqual(result.transmission, 1 - np.exp(-2 * .45**2), delta=.004)
        limited = solve_wave(bench(*scene, element("lens", 0, f_mm=10, diameter_mm=6)))
        self.assertIn("有效口径", limited.message)
        self.assertTrue(np.isfinite(limited.intensity).all())

    def test_four_f_relay_and_fourier_plane_pupil(self):
        relay = (source(-10, 1.5), element("object", 0, pattern=0, size_mm=.8),
                 element("lens", 80, "L1", f_mm=80., diameter_mm=2.4),
                 element("lens", 240, "L2", f_mm=80., diameter_mm=2.4),
                 element("camera", 320))
        full = solve_wave(bench(*relay))
        filtered = solve_wave(bench(*relay, element("aperture", 160, diameter_mm=.18)))
        self.assertLess(filtered.transmission, .93 * full.transmission)
        x = coordinates(full)
        y_middle = (x > .14) & (x < .30)
        left = (x > -.25) & (x < -.15)
        right = (x > .15) & (x < .25)
        self.assertGreater(full.intensity[np.ix_(y_middle, right)].mean(),
                           6 * full.intensity[np.ix_(y_middle, left)].mean())


if __name__ == "__main__":
    unittest.main()
