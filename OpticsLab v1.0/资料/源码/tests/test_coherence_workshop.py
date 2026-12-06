"""Independent optical predictions and native scene checks for the coherence tables."""
import unittest
from unittest.mock import patch

import numpy as np
from PyQt5.QtGui import QImage
from PyQt5.QtWidgets import QApplication

from src.experiments.coherence_workshop import (
    ARM, EXPERIMENTS, FIELD_RMS, FOCAL, GLASS_INDEX, HALF_APERTURE, PLATE, PRESETS,
    PUPIL_RMS, WEDGE_CENTRE, WEDGE_SLOPE, localized_field, overlap_bounds,
    virtual_sources,
)
from src.lesson_notes.coherence_reading import LESSONS, SECTIONS
from src.views.bench import BenchView
from src.views.bench_scenes import _Layout
from src.views.coherence_benches import SCENES


EXPS = {e.key: e for e in EXPERIMENTS}


class CoherenceWorkshop(unittest.TestCase):
    def test_independent_malus_measurements_and_probe_extrema(self):
        young = EXPS["youngpol"]
        for extra, peaks in (
            ({}, (4, 0)), ({"ratio": .25}, (2.25, .25)),
            ({"p1": 0, "p2": 90}, (1, 1)),
            ({"p1": 0, "p2": 90, "analyzer": 1}, (1, 0)),
            ({"p1": 0, "p2": 90, "analyzer": 1, "axis": 135}, (0, 1)),
        ):
            v = young.defaults() | extra
            for pos, expected in zip((0, .665), peaks):
                r = young.solve(v | {"probe": pos})
                self.assertAlmostEqual(float(r.readings[1][1]), expected)
            blocked = [young.solve(v | {"shutter": flag}).trace.curves[0][1] for flag in (1, 2)]
            for curve in blocked:
                self.assertEqual(float(np.ptp(curve)), 0.)
            self.assertAlmostEqual(sum(line[0] for line in blocked), .5 * sum(peaks))
        # Extinguishing both slits leaves no denominator for visibility.
        no_light = young.solve(young.defaults() | {"p1": 135, "p2": 135})
        self.assertEqual(no_light.readings[-1][1], "无光")
        self.assertFalse(np.any(no_light.panels[0].data))

    def test_screen_bounds_agree_with_backtracing_to_each_half_aperture(self):
        for device in (0, 1):
            for tilt, length, bend in ((0, 600, 4), (-51, 870, 5.9), (47, 348, 1.8)):
                v = EXPS["virtual"].defaults() | {"device": device, "tilt": tilt, "distance": length, "angle": bend}
                h, a = virtual_sources(v)
                t = np.radians(tilt)
                screen = np.linspace(-8, 8, 503)
                transverse, depth = screen*np.cos(t), length + screen*np.sin(t)
                bounds = overlap_bounds(v, length, tilt)
                for s, edges, reported in ((h, (0, HALF_APERTURE), bounds[0]),
                                           (-h, (-HALF_APERTURE, 0), bounds[1])):
                    stop = s + a*(transverse-s)/(depth+a)
                    np.testing.assert_array_equal((edges[0] <= stop) & (stop <= edges[1]),
                                                  (reported[0] <= screen) & (screen <= reported[1]))
        # Finite outer edges dominate before inner edges when the mirrors are wide apart.
        v = EXPS["virtual"].defaults() | {"angle": 6, "distance": 1000}
        self.assertLess(float(EXPS["virtual"].solve(v).readings[1][1].split()[0]), 3)

    def test_lloyd_phase_inversion_and_single_ray_region(self):
        exp = EXPS["virtual"]
        lloyd = exp.defaults() | {"device": 2}
        camera = exp.solve(lloyd).panels[0]
        central = camera.data[camera.data.shape[0]//2]
        x = np.linspace(*camera.xlim, len(central))
        self.assertEqual(central[len(x)//2], 0.)
        self.assertAlmostEqual(central[np.argmin(abs(x-.266))], 1., delta=.003)
        np.testing.assert_allclose(central[(x > 1.21) & (x < 4)], .25)
        self.assertFalse(central[x < 0].any())
        biprism = exp.solve(lloyd | {"device": 1}).panels[0]
        self.assertEqual(biprism.data[biprism.data.shape[0]//2, len(x)//2], 1.)
        self.assertAlmostEqual(overlap_bounds(lloyd, 600)[1][1], lloyd["height"]*600 / ARM)

    def test_extended_source_image_against_direct_intensity_integration(self):
        default = EXPS["localization"].defaults()
        x, y = 1.50, .27
        lam = default["w"] * 1e-6
        sigma = default["source"] * .001
        angles = np.linspace(-.36, .36, 6001)
        for wedge, z in ((True, 80), (False, 65)):
            v = default | {"mode": int(not wedge)}
            A, B = 1-z/FOCAL, 2*FOCAL-z
            # Backtrace each ray from this pixel; directly sum its transmission
            # times exp(i delta). Factorize the two Gaussian pupil meridians.
            def integral(pixel, axis):
                if wedge:
                    u = (pixel - B*angles) / A
                    q = u + 2*FOCAL*angles
                    weight = np.exp(-.5*((angles/sigma)**2 + (u/FIELD_RMS)**2 + (q/PUPIL_RMS)**2))
                    phase = (4*np.pi*WEDGE_SLOPE / lam * u) if axis == 0 else 0
                else:
                    q = (pixel-z*angles)/A
                    weight = np.exp(-.5*((angles/sigma)**2 + (q/PUPIL_RMS)**2))
                    phase = -2*np.pi*PLATE/(GLASS_INDEX*lam)*angles**2
                return np.sum(weight * np.exp(1j*phase)) / weight.sum()
            centre = WEDGE_CENTRE if wedge else GLASS_INDEX*PLATE
            numeric = np.exp(4j*np.pi*centre / lam) * integral(x, 0) * integral(y, 1)
            exact, _ = localized_field(v, z, x, y)
            self.assertAlmostEqual(abs(numeric - exact), 0., places=11)

    def test_focus_planes_and_source_size_effect(self):
        exp = EXPS["localization"]
        for mode, focus in ((0, 100), (1, 50)):
            for sigma in (2, 32, 65):
                v = exp.defaults() | {"mode": mode, "source": sigma, "focus": focus}
                result = exp.solve(v)
                self.assertEqual(result.trace.x[np.argmax(result.trace.curves[0][1])], focus)
                self.assertAlmostEqual(max(result.trace.curves[0][1]), 1.)
        wide = abs(localized_field(exp.defaults(), 80, 1.5, 0)[0])
        narrow = abs(localized_field(exp.defaults() | {"source": 3}, 80, 1.5, 0)[0])
        self.assertAlmostEqual(wide, .0016, places=4)
        self.assertAlmostEqual(narrow, .8426, places=4)

    def test_presets_move_native_instruments_and_use_calibrated_camera(self):
        def scene_for(key, v, result):
            scene = _Layout(v["w"])
            scene.scene["caption"] = SCENES[key](scene, v, result)
            return scene.scene

        app = QApplication.instance() or QApplication([])
        with patch("src.views.bench.scene_for", scene_for):
            view = BenchView()
            view.resize(560, 340)
            view.set_playing(False)
            for key, exp in EXPS.items():
                self.assertEqual(len(LESSONS[key][2]), 3)
                self.assertEqual(len(SECTIONS[key]), 4)
                settings = list(PRESETS[key])
                if key == "youngpol":
                    settings.append(("遮住缝一", {"shutter": 1}))
                for label, values in settings:
                    with self.subTest(key=key, preset=label):
                        v = exp.defaults() | values
                        solved = exp.solve(v)
                        view.set_experiment(key, v, solved)
                        scene = view.scene
                        self.assertTrue(np.isfinite(view._vertices).all())
                        camera = next(p for p in scene["parts"] if p["kind"] == "screen")
                        self.assertGreater(np.ptp(camera["texture"].astype(float)), 0)
                        keys = {h[0] for h in scene["handles"]}
                        self.assertTrue(({"p1","p2","probe"} if key == "youngpol" else
                                         {"tilt","distance"} if key == "virtual" else {"focus"}) <= keys)
                        if key == "youngpol" and v["analyzer"]:
                            self.assertIn("axis", keys)
                        self.assertTrue(all(np.linalg.norm(h[2]) > 0 for h in scene["handles"]))
                        frame = QImage(view.size(), QImage.Format_RGB32)
                        view.render(frame)
                        self.assertFalse(frame.isNull())
        self.assertIsNotNone(app)
