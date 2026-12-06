"""Optical conjugates and the actual applied-optics backend contract."""

import unittest
from unittest.mock import patch

from src import axis_backends as api
from src.axis_model import Bench, Element, imaging, spatial_filter


def bench_for(focal_length, object_z, lens_z, camera_z):
    return Bench((Element("camera", "camera", camera_z), Element("obj", "object", object_z),
                  Element("lens", "lens", lens_z, {"f_mm": focal_length})))


class AxisBackends(unittest.TestCase):
    def test_real_conjugate_and_camera_defocus(self):
        bench = bench_for(100, -30, 120, 400)
        self.assertEqual(api.focus_image(bench), (420, -2))
        backend = next(b for b in api.registered_backends() if b.key == "abcd")
        result = backend.calculate(api.AnalysisRequest(bench, "camera"))
        self.assertEqual(result.title, "实像")
        self.assertEqual(dict(result.metrics)["相机 z − 共轭像面 z"], "-20 mm")
        self.assertEqual(api.focus_image(imaging()), (450, -2))

    def test_virtual_and_infinite_images(self):
        self.assertEqual(api.focus_image(bench_for(100, 0, 50, 300)), (-50, 2))
        z, m = api.focus_image(bench_for(-100, 0, 100, 300))
        self.assertAlmostEqual(z, 50)
        self.assertAlmostEqual(m, 0.5)
        infinity = api.paraxial_image(bench_for(100, 0, 100, 300))
        self.assertIsNone(infinity.image_z)
        self.assertAlmostEqual(infinity.efl, 100)

    def test_afocal_relay_forms_a_finite_conjugate(self):
        system = api.paraxial_image(spatial_filter())
        self.assertIsNone(system.efl)
        self.assertAlmostEqual(system.image_z, 320)
        self.assertAlmostEqual(system.magnification, -1)

    def test_two_lenses_and_camera_order(self):
        bench = Bench(bench_for(100, 0, 150, 450).elements + (
            Element("rearCamera", "camera", 650),
            Element("rearLens", "lens", 550, {"f_mm": 50}),
            Element("stop", "aperture", 250)))
        self.assertEqual(api.focus_image(bench, "camera"), (450, -2))
        z, m = api.focus_image(bench)
        self.assertAlmostEqual(z, 650)
        self.assertAlmostEqual(m, 2)
        self.assertIsNone(api.focus_image(bench, "other"))

    def test_empty_source_only_and_colocated_planes(self):
        illuminated = Bench((Element("src", "source", 0), Element("lens", "lens", 50, {"f_mm": 100})))
        self.assertIsNone(api.focus_image(illuminated))
        self.assertIsNone(api.focus_image(Bench()))
        self.assertEqual(api.focus_image(bench_for(100, 50, 50, 50)), (50, 1))

    def test_additional_calculator_registered_with_the_same_contract(self):
        called = []

        def calculate(request):
            called.append(request.camera_id)
            return api.AnalysisResult("test", "calculated")

        with patch.dict(api._backends):
            backend = api.Backend("test", "test", "test", calculate)
            api.register_backend(backend)
            self.assertEqual(api.registered_backends()[-1].calculate(api.AnalysisRequest(imaging(), "cam")).title, "test")
            self.assertEqual(called, ["cam"])
            with self.assertRaises(ValueError):
                api.register_backend(backend)


if __name__ == "__main__":
    unittest.main()
