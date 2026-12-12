import unittest

import numpy as np

from src.experiments.film_workshop import (
    EXPERIMENTS, FILM_WAVE, bragg, bragg_layers, filmcolor, high_bands, plate_terms,
    spectral_minima, unpolarized_film,
)
from src.experiments.layer_optics import reflected_rgb, stack_field, stack_solution


class ReflectionAndFields(unittest.TestCase):
    def test_energy_conservation_across_bands_and_incidence_angles(self):
        layers = [(2.24, 70), (1.47, 155), (1.62, 43)] * 5
        wavelength = np.linspace(400, 810, 271)
        for theta in [0, 31, 60]:
            for polarization in ("s", "p"):
                _, _, r, t = stack_solution(wavelength, layers, substrate=1.53,
                                            angle=theta, polarization=polarization)
                np.testing.assert_allclose(r+t, 1, atol=2e-13, rtol=0)

    def test_series_matches_independent_recursive_single_layer_solution(self):
        waves = np.linspace(460, 720, 31)
        partial = plate_terms(waves, 2.35, 147, 41, 30).sum(axis=0)
        exact = stack_solution(waves, [(2.35, 147)], angle=41)[0]
        np.testing.assert_allclose(partial, exact, atol=1e-13, rtol=0)
        terms = plate_terms(600, 3, 300, 0, 2)
        np.testing.assert_allclose(terms.real, [-.5, .375, .09375])
        self.assertAlmostEqual(abs(sum(terms[:2]))**2, .015625)
        self.assertLess(abs(stack_solution(600, [(3., 300)])[0]), 2e-14)

    def test_match_to_quarter_wave_admittance_in_either_order(self):
        layers = [(2.4, 62.5), (1.5, 100)]*6
        for layers_in, ratio in [(layers, 2.4/1.5), (layers[::-1], 1.5/2.4)]:
            yin = 1.52*ratio**12
            r, _, _, _ = stack_solution(600, layers_in, substrate=1.52)
            self.assertAlmostEqual(r.real, (1-yin)/(1+yin), places=13)

    def test_interface_continuity_and_power_in_each_layer(self):
        layers = [(2.1, 68), (1.52, 112), (1.94, 155), (1.41, 92)]
        sub, w = 1.47, 527
        r, t, _, trans, amplitudes = stack_solution(w, layers, substrate=sub, internal=True)
        e, h = 1+r, 1-r
        for (index, thick), (a, b) in zip(layers, amplitudes):
            np.testing.assert_allclose([a+b, index*(a-b)], [e, h], atol=1e-13, rtol=0)
            self.assertAlmostEqual(index*(abs(a)**2 - abs(b)**2), trans, places=13)
            phase = np.exp(2j*np.pi*index*thick/w)
            e, h = a*phase+b/phase, index*(a*phase-b/phase)
        np.testing.assert_allclose([e, h], [t, sub*t], atol=1e-13, rtol=0)
        intensities, _ = stack_field(w, layers, [0., 100.], sub)
        np.testing.assert_allclose(intensities, [abs(1+r)**2, abs(t)**2])

    def test_halfwave_defect_opens_a_narrow_peak_and_localizes_the_field(self):
        values = {**EXPERIMENTS[2].defaults(), "defect": 1, "pairs": 8}
        layers = bragg_layers(values)
        _, _, r, t = stack_solution(np.array([580, 600, 620]), layers)
        self.assertLess(r[1], 1e-24)
        self.assertGreater(t[1], .99999999)
        self.assertTrue(np.all(r[[0, 2]] > .98))
        intensity, _ = stack_field(600, layers, [45.6, 50])
        self.assertGreater(intensity[0], 42)
        self.assertLess(intensity[1], .005)
        reverse = bragg_layers(dict(values, pairs=7, reverse=1))
        self.assertEqual(reverse, bragg_layers(dict(values, pairs=7))[::-1])

    def test_measured_threshold_width_split_and_spectral_window(self):
        exp = EXPERIMENTS[2]
        values = exp.defaults()
        result = bragg(values)
        wl, reflect = result.trace.x, result.trace.curves[0][1]
        bands = high_bands(wl, reflect)
        self.assertEqual(len(bands), 1)
        left, right = bands[0]
        self.assertAlmostEqual(right-left, 190.5, places=1)
        crossings = stack_solution(np.array([left, right]), bragg_layers(values))[2]
        np.testing.assert_allclose(crossings, .9, atol=2e-5, rtol=0)
        defect = bragg(dict(values, defect=1, pairs=8))
        segments = high_bands(defect.trace.x, defect.trace.curves[0][1])
        self.assertEqual(len(segments), 2)
        self.assertLess(segments[0][1], 600)
        self.assertGreater(segments[1][0], 600)
        clipped = bragg(dict(values, dh=75, dl=120, w=720))
        self.assertTrue(clipped.readings[-1][1].startswith("≥"))
        weak = bragg(dict(values, nh=1.8, nl=1.7, dh=83.5, dl=88.0))
        self.assertEqual(high_bands(weak.trace.x, weak.trace.curves[0][1]), [])


class WhiteLightAndMeasurement(unittest.TestCase):
    def test_dark_valleys_recover_thickness_at_both_angles(self):
        wavelengths = np.arange(380., 780.01, .5)
        for angle in [0, 45]:
            depth, n = 875., 1.50
            refl = unpolarized_film(wavelengths, n, depth, angle)
            mins = spectral_minima(wavelengths, refl)
            g = 2*np.sqrt(n*n-np.sin(np.deg2rad(angle))**2)
            recovered = 1/(g*(1/mins[:-1]-1/mins[1:]))
            np.testing.assert_allclose(recovered, depth, atol=.02, rtol=0)
            for w in mins:
                self.assertAlmostEqual(w*round(g*depth/w)/g, depth, places=2)
        theta = np.rad2deg(np.arctan(1.5))
        p = stack_solution(wavelengths, [(1.5, 300)], angle=theta, polarization="p")[2]
        self.assertLess(float(p.max()), 1e-26)

    def test_color_preserves_luminance_and_source_weighting(self):
        profiles = np.vstack((np.zeros_like(FILM_WAVE), np.ones_like(FILM_WAVE)*.2,
                              np.ones_like(FILM_WAVE)))
        daylight = reflected_rgb(FILM_WAVE, profiles, 0)
        tungsten = reflected_rgb(FILM_WAVE, profiles, 1)
        np.testing.assert_allclose(daylight[0], 0)
        np.testing.assert_allclose(daylight[1], .2*daylight[2])
        self.assertAlmostEqual(daylight[2].max(), 1)
        self.assertLess(tungsten[2, 2]/tungsten[2, 0], .22)

    def test_wedge_pick_moves_spectrum_while_uniform_sample_and_lamp_preserve_dips(self):
        params = EXPERIMENTS[1].defaults()
        wedge = filmcolor(params)
        edge = filmcolor(dict(params, probe_x=0))
        self.assertFalse(np.allclose(wedge.trace.curves[0][1], edge.trace.curves[0][1]))
        uniform = filmcolor(dict(params, sample=0))
        tungsten = filmcolor(dict(params, sample=0, source=1, probe_x=5.02))
        np.testing.assert_array_equal(uniform.trace.curves[0][1], tungsten.trace.curves[0][1])
        self.assertFalse(np.allclose(uniform.panels[0].data, tungsten.panels[0].data))
        self.assertTrue(np.all(uniform.panels[0].data[:, :1] == uniform.panels[0].data))
        no_valley = filmcolor(dict(params, sample=0, d=50))
        self.assertEqual(no_valley.readings[2][1], "—")
        unknown = filmcolor(dict(params, sample=3, w=525, order=5))
        self.assertEqual(unknown.readings[2][1], "875.0 nm")
        self.assertTrue(all(label != "局部膜厚" for label, _ in unknown.readings))
        revealed = filmcolor(dict(params, sample=3, reveal=1))
        self.assertEqual(dict(revealed.readings)["局部膜厚"], "875.0 nm")


if __name__ == "__main__":
    unittest.main()
