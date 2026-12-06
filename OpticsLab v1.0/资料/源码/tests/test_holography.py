"""Read actual sensor counts to focus two planes and measure a phase object."""
import unittest

import numpy as np

from src.experiments import holography as lab
from src.views.camera import expose


class HologramMeasurements(unittest.TestCase):
    def setUp(self):
        self.params = lab.EXPERIMENTS[0].defaults()

    def acquire(self, ev=0, **settings):
        v = self.params | settings
        return lab.record(v, expose(lab.live(v), ev, True))

    def read_shot(self, shot, **settings):
        return lab.solve(self.params | dict(stage=1, _shot=shot) | settings)

    def test_two_depths_refocus_different_letters_from_one_sensor_frame(self):
        shot = self.acquire()
        image2, image9 = (self.read_shot(shot, focus=z).panels[-1].data for z in lab.DEPTHS)
        def sharpness(image, center):
            region = (abs(lab.YY) < .11) & (abs(lab.XX-center) < .075)
            return np.sum(np.hypot(*np.gradient(image))[region]**2)
        self.assertGreater(sharpness(image2,-.1), 3*sharpness(image9,-.1))
        self.assertGreater(sharpness(image9,.1), 3*sharpness(image2,.1))

    def test_phase_step_and_conjugate_from_selected_sideband(self):
        shot = self.acquire(sample=1, opd=120)
        for center, depth, expected in ((90, 2, 120), (-90, -2, -120)):
            res = self.read_shot(shot, bandx=center, focus=depth)
            value = dict(res.readings)["B−A 等效光程差"]
            self.assertAlmostEqual(float(value.split()[0]), expected, delta=4)
            np.testing.assert_array_equal(res.panels[0].data, shot.counts)
        zeros = lab.record(self.params, np.zeros_like(shot.counts))
        self.assertEqual(dict(self.read_shot(zeros).readings)["B−A 等效光程差"], "无有效相位")

    def test_exposure_shutter_and_empty_slot(self):
        clipped = self.acquire(ev=4, sample=1)
        self.assertGreater(clipped.clipped, 50)
        for shutter in (1,2):
            res = self.read_shot(self.acquire(shutter=shutter), slot=1)
            self.assertEqual(dict(res.readings)["底片 B · 所选频带"], "未记录干涉项")
            self.assertEqual(dict(res.readings)["B−A 等效光程差"], "无有效相位")
        for stage in (1,2):
            res = self.read_shot(None, slot=1, stage=stage)
            self.assertIn("底片 B 尚无记录", res.panels[0].name)
            self.assertFalse(res.panels[0].data.any())

    def test_optical_readout_at_the_plate_and_after_propagation(self):
        shot = self.acquire()
        at, propagated = (self.read_shot(shot, stage=2, focus=z).panels[0].data for z in (0,-2))
        np.testing.assert_allclose(at, shot.counts**2, atol=1e-14)
        self.assertTrue(np.isfinite(propagated).all())
        self.assertGreater(np.std(at-propagated), .02)
