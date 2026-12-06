"""A saved bench is the handoff between the editor and optical backends."""
from dataclasses import replace
import json
import unittest

from src.axis_model import Bench, PRESETS, new_element, validate


class PrescriptionTests(unittest.TestCase):
    def test_presets_and_order_survive_serialization(self):
        for title, factory in PRESETS.items():
            with self.subTest(title=title):
                bench = factory()
                self.assertEqual(Bench.from_json(bench.to_json()), bench)
                self.assertEqual(len({e.id for e in bench.elements}), len(bench.elements))
        kinds = ["camera", "waveplate", "source", "polarizer"]
        bench = Bench(tuple(new_element(kind, 0) for kind in kinds))
        restored = Bench.from_json(bench.to_json())
        self.assertEqual([e.kind for e in restored.ordered()],
                         ["source", "waveplate", "polarizer", "camera"])

    def test_invalid_and_incomplete_prescriptions(self):
        self.assertEqual(Bench.from_json(Bench().to_json()), Bench())
        el = new_element("lens", 0)
        for element in (replace(el, z_mm=float("nan")),
                        replace(el, params=dict(el.params, f_mm=0)),
                        replace(el, params=dict(el.params, f_mm=True)),
                        replace(el, params={})):
            with self.assertRaises(ValueError):
                validate(Bench((element,)))
        for kind in ("source", "object"):
            with self.assertRaises(ValueError):
                validate(Bench(tuple(new_element(kind, z) for z in (0, 1))))
        doc = json.loads(Bench().to_json())
        for key, val in (("length_unit", "m"), ("version", 2), ("elements", [{}])):
            with self.assertRaises(ValueError):
                Bench.from_json(json.dumps(dict(doc, **{key: val})))
