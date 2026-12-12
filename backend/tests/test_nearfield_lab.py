"""Numerical checks for chapter 3 phase, optical tunnelling and lateral shifts."""
import unittest

import numpy as np
from PyQt5.QtSvg import QSvgRenderer

from src.experiments.nearfield_lab import (
    CRITICAL, EXPERIMENTS, PRESETS, beam_profile, gap_field, gap_solution, jones_reflection,
)
from src.lesson_notes.nearfield_reading import LESSONS, SECTIONS
from src.views.bench_scenes import _Layout
from src.views.nearfield_benches import SCENES
from src.views.lesson import formula_svg


class NearFieldLab(unittest.TestCase):
    def test_jones_phase_preserves_power_and_two_bounces_give_a_circle(self):
        jones, rs, rp = jones_reflection(45, 45, 1)
        np.testing.assert_allclose(np.abs(jones)**2, [.5, .5], atol=1e-12)
        self.assertAlmostEqual(np.degrees(np.angle(rp / rs)), -36.86989765, places=6)
        jones, _, _ = jones_reflection(50.23, 45, 2)
        radius = np.linalg.norm((jones[:, None] * np.exp(-1j * np.linspace(0, 2*np.pi, 301))).real, axis=0)
        np.testing.assert_allclose(radius, 1 / np.sqrt(2), atol=3e-6)
        pure, _, _ = jones_reflection(52, 90, 2)
        self.assertAlmostEqual(abs(pure[0]), 0, places=12)

    def test_single_interface_decay_amplitude_and_two_prism_calibration(self):
        decay, rs, _ = gap_solution(532, 45, 0)
        self.assertAlmostEqual(decay, 239.484, places=3)
        self.assertAlmostEqual(abs(rs), 1, places=12)
        for pol in (0, 1):
            f = gap_field(np.array([0, decay, 2 * decay]), 532, 45, pol)
            np.testing.assert_allclose(f / f[0], np.exp(-np.arange(3)), atol=1e-12)
        for gap, expected in ((0, 1), (100, .660875), (500, .022313)):
            _, r, t = gap_solution(532, 45, 0, gap)
            self.assertAlmostEqual(abs(t)**2, expected, places=6)
            self.assertAlmostEqual(abs(r)**2 + abs(t)**2, 1, places=12)

    def test_layer_fields_match_tangential_boundary_conditions_and_flux(self):
        # Both tangential field and weighted normal derivative must be continuous.
        # Checks two-sided fields, independent of R+T on a symmetric barrier.
        step, gap = .001, 317
        for angle in (41.82, 46, 59.5):
            for pol in (0, 1):
                _, r, t = gap_solution(615, angle, pol, gap)
                self.assertAlmostEqual(abs(r)**2 + abs(t)**2, 1, places=12)
                for edge, val, factors in ((0, 1 + r, (1.5, 1.)), (gap, t, (1., 1.5))):
                    f = gap_field(edge + np.array([-step, 0, step]), 615, angle, pol, gap)
                    np.testing.assert_allclose(f[1], val, atol=1e-11)
                    slopes = np.diff(f) / step
                    if pol:
                        slopes /= np.asarray(factors)**2
                    np.testing.assert_allclose(slopes[0], slopes[1], atol=3e-7)

    def test_finite_beam_converges_to_wide_beam_phase_derivative(self):
        # Analytic s-polarized Artmann result in µm at 45°, applied along the interface.
        theta, k0 = np.deg2rad(45), 2 * np.pi / .532
        s_shift = 2 * np.tan(theta) / (k0 * np.sqrt((1.5 * np.sin(theta))**2 - 1))
        for pol, factor in ((0, 1.), (1, 1.6)):
            x, geometric, reflected, centre, power, _ = beam_profile(532, 45, 20, pol)
            self.assertAlmostEqual(centre, s_shift * factor, delta=.002)
            self.assertAlmostEqual(power, 1, places=10)
            self.assertAlmostEqual(np.sum(x * geometric) / np.sum(geometric), 0, places=10)
            self.assertAlmostEqual(np.sum(x * reflected) / np.sum(reflected), centre, places=4)

    def test_finite_critical_shift_changes_with_waist_and_power_reaches_air(self):
        for pol in (0, 1):
            result = [beam_profile(532, CRITICAL, waist, pol) for waist in (2, 15)]
            for x, _, reflected, centre, power, _ in result:
                self.assertTrue(np.isfinite(reflected).all())
                self.assertTrue(0 < power < 1)
                self.assertTrue(0 < centre < x[-1])
            self.assertGreater(result[1][3], result[0][3])

    def test_calibrated_spots_and_manual_cursors_do_not_shift_underlying_field(self):
        exp = next(e for e in EXPERIMENTS if e.key == "ghshift")
        v = exp.defaults()
        untouched = exp.solve(v)
        placed = exp.solve(v | {"a": -.10, "b": .65})
        self.assertEqual(placed.readings[1][1], "0.750 μm")
        self.assertEqual(placed.readings[0], untouched.readings[0])
        for i, expected in enumerate(("b", "a")):
            self.assertEqual(placed.panels[i].pick_x, expected)
            np.testing.assert_array_equal(placed.panels[i].data, untouched.panels[i].data)
            np.testing.assert_allclose(placed.panels[i].data[45], placed.trace.curves[i][1])

    def test_presets_have_finite_fields_physical_meshes_and_movable_instruments(self):
        for exp in EXPERIMENTS:
            for label, inputs in PRESETS[exp.key]:
                with self.subTest(experiment=exp.key, preset=label):
                    v = exp.defaults() | inputs
                    result = exp.solve(v)
                    self.assertEqual(len(result.readings), 3)
                    for field in result.panels:
                        self.assertTrue(np.isfinite(field.data).all())
                    scene = _Layout(v.get("w"))
                    SCENES[exp.key](scene, v, result)
                    prisms = [p for p in scene.parts if p["kind"] == "prism"]
                    self.assertEqual(len(prisms), 1 + int(exp.key == "ftir" and v["mode"] == 1))
                    for p in prisms:
                        self.assertGreaterEqual(len(p["polygon"]), 3)
                    handles = {handle[0] for handle in scene.scene["handles"]}
                    expected = ({"mix"} if exp.key == "tirpolar" else
                                {"a", "b"} if exp.key == "ghshift" else
                                {"gap" if v["mode"] else "probe"})
                    self.assertEqual(handles, expected)

    def test_notes_match_ui_sections_and_typeset_equations(self):
        for exp in EXPERIMENTS:
            self.assertEqual(len(SECTIONS[exp.key]), 4)
            for expression, _ in LESSONS[exp.key][2]:
                self.assertTrue(QSvgRenderer(formula_svg(expression)).isValid())
