from dataclasses import replace
import unittest

import numpy as np
from scipy.signal import find_peaks

from src.space_model import PRESETS, Scene, diffraction, folded_image, frame, validate
from src.space_solver import trace


class SpacePropagationTests(unittest.TestCase):
    def test_roundtrip_and_right_handed_coordinate_frames(self):
        for preset in PRESETS.values():
            scene = preset()
            self.assertEqual(Scene.from_json(scene.to_json()), scene)
            for e in scene.elements:
                u, v, n = frame(replace(e, roll_deg=37))
                np.testing.assert_allclose(np.cross(u, v), n, atol=1e-12)
        e = diffraction().elements[0]
        with self.assertRaises(ValueError):
            validate(Scene((replace(e, position=(0, 0, float("nan"))),)))

    def test_double_slit_screen_uses_folded_path_length(self):
        scene = diffraction()
        result = trace(scene)
        self.assertEqual(result.arrivals, 1)
        delta = result.width_mm / len(result.intensity)
        row = result.intensity[len(result.intensity)//2]
        peaks = find_peaks(row, height=.47*row.max(), distance=round(.22/delta))[0]
        x = (peaks-(len(row)-1)/2)*delta
        positive = x[x > .17]
        self.assertAlmostEqual(float(positive.min()), 250*.000532/.30, delta=.035)
        self.assertAlmostEqual(result.power, result.intensity.sum()*delta**2, delta=.0001)
        # Tilting this mirror steers the beam away from the finite sensor.
        changed = tuple(replace(e, yaw_deg=-27) if e.kind == "mirror" else e for e in scene.elements)
        self.assertEqual(trace(Scene(changed)).arrivals, 0)

    def test_relay_image_inversion_and_mirror_parity(self):
        result = trace(folded_image())
        n = len(result.intensity)
        x = (np.arange(n) - (n-1)/2)*result.width_mm/n
        # One 90° fold reverses the horizontal axis of the final image.
        def mean_region(x0, x1, y0, y1):
            return result.intensity[np.ix_((x>y0)&(x<y1),(x>x0)&(x<x1))].mean()
        self.assertGreater(mean_region(-.48,-.34,.36,.58), 5*mean_region(.34,.48,.36,.58))
        self.assertGreater(mean_region(.12,.26,-.74,-.61), 5*mean_region(.12,.26,.61,.74))
