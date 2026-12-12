"""A retained frame must look exactly like a newly constructed bench."""

import unittest

from PyQt5.QtGui import QImage
from PyQt5.QtWidgets import QApplication

from src.desktop import make_app
from src.experiments import THEMES
from src.views.bench import BenchView


class BenchFrames(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or make_app()

    def test_cached_frame_tracks_fields_receivers_hardware_and_viewpoint(self):
        def frame(view, experiment, params, angle):
            view.set_playing(False)
            view.resize(420, 260)
            view.azimuth = angle
            view.set_experiment(experiment.key, dict(params), experiment.solve(params))
            image = QImage(view.size(), QImage.Format_RGB32)
            view.render(image)
            return image

        retained = BenchView()
        for key, changes in (("standing", ({"time": 69.3}, {"probe": 0.45})),
                             ("double", ({"ratio": 0.35}, {"d": 0.33}))):
            experiment = next(e for t in THEMES for e in t.experiments if e.key == key)
            params = experiment.defaults()
            previous = frame(retained, experiment, params, -117)
            for values, angle in zip((*changes, {}), (-117, -117, -72)):
                with self.subTest(key=key, values=values, angle=angle):
                    params.update(values)
                    actual = frame(retained, experiment, params, angle)
                    self.assertEqual(actual, frame(BenchView(), experiment, params, angle))
                    self.assertNotEqual(previous, actual)
                    previous = actual
