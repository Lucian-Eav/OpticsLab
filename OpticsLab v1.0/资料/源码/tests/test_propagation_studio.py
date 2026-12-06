import unittest

import numpy as np

from src.experiments.propagation_studio import (
    EXPERIMENTS, angular_spectrum, aperture_mask, default_paint_mask,
    fresnel_screen, talbot_slice, talbot_distance,
)


class PropagationPhysics(unittest.TestCase):
    def test_tilted_plane_wave_and_backward_propagation(self):
        wavelength, pitch, z = 500e-9, 2e-6, 1.2e-3
        y, x = np.indices((40, 56))
        field = np.exp(2j * np.pi * (2 * y / 40 - 3 * x / 56))
        kz = 2 * np.pi * np.sqrt(wavelength**-2 - (2 / (40 * pitch))**2 - (3 / (56 * pitch))**2)
        propagated = angular_spectrum(field, pitch, wavelength, z)
        np.testing.assert_allclose(propagated, field * np.exp(1j * kz * z), atol=1e-10)
        np.testing.assert_allclose(angular_spectrum(propagated, pitch, wavelength, -z), field, atol=1e-10)
        rng = np.random.default_rng(23)
        odd = rng.normal(size=(31, 40))
        np.testing.assert_allclose(angular_spectrum(odd, pitch, wavelength, 0, pad_factor=2), odd)

    def test_evanescent_order_decays_and_is_not_amplified_on_reverse(self):
        pitch, wavelength = 120e-9, 500e-9
        wave = np.tile((-1.)**np.arange(32), (24, 1))
        kz_im = 2 * np.pi * np.sqrt((.5 / pitch)**2 - wavelength**-2)
        amplitude = np.abs(angular_spectrum(wave, pitch, wavelength, 75e-9))
        np.testing.assert_allclose(amplitude, np.exp(-75e-9 * kz_im), atol=1e-12)
        self.assertLess(np.abs(angular_spectrum(wave, pitch, wavelength, -75e-9)).max(), 1e-10)

    def test_talbot_full_half_and_quadratic_period_scaling(self):
        distance = talbot_distance(20, 500)
        self.assertAlmostEqual(distance, 1.6)
        self.assertAlmostEqual(talbot_distance(40, 500) / distance, 4)
        x, entrance = talbot_slice(20, 500, .4, 0)
        pixels_per_period = round(20 / (x[1] - x[0]))
        full = talbot_slice(20, 500, .4, distance)[1]
        half = talbot_slice(20, 500, .4, distance / 2)[1]
        np.testing.assert_allclose(full, entrance, atol=2e-12)
        np.testing.assert_allclose(half, np.roll(entrance, pixels_per_period // 2), atol=2e-12)

    def test_fresnel_integral_gaussian_beam_uses_calibrated_coordinates_and_irradiance(self):
        pitch, wavelength, z, waist = 2e-6, 500e-9, .045, 42e-6
        x = (np.arange(256) - 128) * pitch
        field = np.exp(-(x[:, None]**2 + x[None, :]**2) / waist**2)
        screen_x, envelope, _ = fresnel_screen(field, pitch, wavelength, z)
        rayleigh = np.pi * waist**2 / wavelength
        width = waist * np.hypot(1, z / rayleigh)
        expected = (waist / width)**2 * np.exp(-2 * screen_x**2 / width**2)
        np.testing.assert_allclose(abs(envelope[len(screen_x) // 2])**2, expected, atol=2e-10)
        self.assertAlmostEqual((screen_x[1] - screen_x[0]) / (wavelength * z / (512 * pitch)), 1)

    def test_painted_mask_orientation_rotation_shift_and_clipping(self):
        v = EXPERIMENTS[1].defaults() | {"shape": 3, "width": 192, "height": 192}
        mark = np.zeros((96, 96))
        mark[18:30, 60:70] = 1
        v["_mask"] = mark
        axis = (np.arange(256) - 128) * 2.
        def centroid(mask):
            return np.array([np.sum(axis * mask.sum(axis=0)), np.sum(axis * mask.sum(axis=1))]) / mask.sum()
        initial = aperture_mask(v, axis)
        centre = centroid(initial)
        self.assertTrue(np.all(centre > 0))
        moved = centroid(aperture_mask(v | {"rotate": 90, "tx": 24, "ty": -12}, axis))
        np.testing.assert_allclose(moved, [-centre[1] + 24, centre[0] - 12], atol=.1)
        self.assertFalse(aperture_mask(v | {"tx": 600}, axis).any())
        np.testing.assert_allclose(mark.sum(), 120)
        empty = EXPERIMENTS[1].solve(v | {"_mask": np.zeros_like(mark)})
        self.assertEqual(empty.panels[0].data.max(), 0)
        self.assertTrue(np.isfinite(empty.panels[2].data).all())
        self.assertFalse(np.shares_memory(default_paint_mask(), default_paint_mask()))

    def test_far_double_slit_zero_and_translation_phase(self):
        n, pitch, wavelength, z = 256, 2e-6, 500e-9, .2
        axis = (np.arange(n) - n//2) * pitch * 1e6
        v = EXPERIMENTS[1].defaults() | {"shape": 2, "width": 24, "height": 100, "gap": 128}
        base = aperture_mask(v, axis)
        moved = aperture_mask(v | {"tx": 32}, axis)
        coords, _, far = fresnel_screen(base, pitch, wavelength, z)
        _, _, translated = fresnel_screen(moved, pitch, wavelength, z)
        mid = n // 2
        ix = np.argmin(abs(coords - wavelength * z / (2 * 128e-6)))
        self.assertLess(abs(far[mid, ix] / far[mid, mid]), 1e-11)
        phase = np.exp(-2j * np.pi * coords * 32e-6 / (wavelength * z))
        np.testing.assert_allclose(translated, far * phase, atol=2e-12)

    def test_two_propagators_agree_where_camera_pixel_pitch_matches(self):
        n, pitch, wavelength = 256, 2e-6, 532e-9
        z = 2 * n * pitch**2 / wavelength
        axis = (np.arange(n) - n//2) * pitch
        mask = aperture_mask(EXPERIMENTS[1].defaults(), axis * 1e6)
        asm = angular_spectrum(mask, pitch, wavelength, z, pad_factor=2, bandlimit=True)
        coords, scaled, _ = fresnel_screen(mask, pitch, wavelength, z)
        np.testing.assert_allclose(coords, axis, atol=1e-18)
        deviation = np.linalg.norm(abs(asm)**2 - abs(scaled)**2) / np.linalg.norm(abs(asm)**2)
        self.assertLess(deviation, .002)

    def test_camera_keeps_irradiance_when_viewing_far_phase_approximation(self):
        experiment = EXPERIMENTS[1]
        for z in (1., 80.):
            params = experiment.defaults() | {"z": z, "tx": 32}
            actual = experiment.solve(params)
            comparison = experiment.solve(params | {"limit": 1})
            np.testing.assert_array_equal(actual.panels[0].data, comparison.panels[0].data)
            self.assertEqual(actual.panels[0].xlim, comparison.panels[0].xlim)
            expected_slope = -2 * np.pi * 32e-6 / (532e-9 * z)
            self.assertIn(f"{expected_slope:.2f}", comparison.readings[-1][1])


if __name__ == "__main__":
    unittest.main()
