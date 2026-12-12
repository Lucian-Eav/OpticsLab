import unittest

from src.assistant_bench import detector_reading, propose
from src.space_model import PRESETS, Scene
from src.space_solver import trace


class AssistantBenchTests(unittest.TestCase):
    def test_invalid_last_edit_does_not_partially_modify_scene(self):
        scene = PRESETS["双缝衍射"]()
        before = scene.to_json()
        edits = [{"kind": "double_slit", "number": 1, "key": "spacing_mm", "value": .45},
                 {"kind": "double_slit", "number": 1, "key": "width_mm", "value": .55}]
        with self.assertRaises(ValueError):
            propose(scene, {"preset": "", "add": [], "edits": edits, "reply": ""})
        self.assertEqual(scene.to_json(), before)

    def test_source_camera_route_and_selected_component(self):
        scene, _ = propose(Scene(), {"preset": "", "add": ["source", "bandpass", "camera"],
                                     "edits": [{"kind": "bandpass", "number": 1,
                                                "key": "peak_transmission", "value": .5}], "reply": ""})
        result = trace(scene, scene.elements[-1].id)
        self.assertAlmostEqual(result.power, .5, places=3)
        self.assertIn("0.5 P", detector_reading(result))

    def test_unknown_parameter_and_ambiguous_indices(self):
        scene = PRESETS["双缝衍射"]()
        for key, index, value in [("wavelength", 1, 532), ("wavelength_nm", 2, 532),
                                  ("wavelength_nm", 0, 532), ("wavelength_nm", 1, float("nan"))]:
            with self.subTest(key=key, index=index, value=value), self.assertRaises(ValueError):
                propose(scene, {"preset": "", "add": [], "edits": [
                    {"kind": "source", "number": index, "key": key, "value": value}], "reply": ""})
