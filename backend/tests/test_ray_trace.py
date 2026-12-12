import json
import math
import unittest
from dataclasses import replace

from src.ray_model import EXAMPLES, Scene, element, example, validate
from src.ray_trace import MAX_EVENTS, emissions, trace, unit


class RayPhysicsTests(unittest.TestCase):
    def test_real_image_and_reciprocity(self):
        for launch, detector, normal in ((-100, 100, 0), (100, -100, 180)):
            with self.subTest(launch=launch):
                source = element("point", launch, 18, angle=normal, spread=22, count=11)
                lens = element("lens", focal=50, size=110)
                screen = element("screen", detector, 0)
                # Deliberately place detector first in the object list.
                result = trace(Scene(elements=(screen, source, lens)))
                self.assertEqual(result.emitted, 11)
                self.assertEqual(len(result.screen_hits[screen.id]), 11)
                for height in result.screen_hits[screen.id]:
                    self.assertAlmostEqual(height, -18)
                self.assertFalse(any(s.event == "escape" for s in result.segments))

    def test_rotated_diverging_lens_has_virtual_focus(self):
        for angle in (0, 63, 180):
            direction = unit(angle)
            origin = (17 + 9j) - 75 * direction
            source = element("beam", origin.real, origin.imag, angle=angle, size=20, count=5)
            lens = element("lens", 17, 9, angle=angle, focal=-40)
            result = trace(Scene(elements=(source, lens), extensions=True))
            focus = (17 + 9j) - 40 * direction
            self.assertEqual(len(result.extensions), 5)
            for p, q in result.extensions:
                ratio = (focus - p) / (q - p)
                self.assertAlmostEqual(ratio.imag, 0)
                self.assertTrue(0 < ratio.real < 1)

    def test_refracting_slab_parallel_exit_and_shift(self):
        source = element("ray", -65, -60, angle=45)
        slab = element("slab", thickness=20, size=120, index=1.5)
        result = trace(Scene(elements=(slab, source)))
        first, inside, after = result.segments
        self.assertEqual([s.event for s in result.segments], ["refraction", "refraction", "escape"])
        alpha = math.asin(math.sin(math.pi / 4) / 1.5)
        self.assertAlmostEqual(inside.end.imag - first.end.imag, 20 * math.tan(alpha))
        self.assertAlmostEqual(((after.end - after.start) / unit(45)).imag, 0)

    def test_internal_source_either_transmits_or_reflects(self):
        slab = element("slab", size=140, thickness=20, index=1.5)
        for angle, expected_event in ((40, "refraction"), (45, "tir")):
            with self.subTest(angle=angle):
                source = element("ray", angle=angle)
                result = trace(Scene(elements=(slab, source)))
                first, second = result.segments[:2]
                self.assertEqual(first.event, expected_event)
                outgoing = (second.end - second.start) / abs(second.end - second.start)
                if angle == 45:
                    self.assertAlmostEqual(outgoing.real, -unit(angle).real)
                    self.assertAlmostEqual(outgoing.imag, unit(angle).imag)
                else:
                    self.assertAlmostEqual(outgoing.imag, 1.5 * unit(angle).imag)

    def test_examples_reach_detectors_and_prism_turns_beam(self):
        for key, count in (("lens", 9), ("glass", 5), ("mirror", 5), ("prism", 5)):
            scene = example(key)
            result = trace(scene)
            self.assertEqual(sum(map(len, result.screen_hits.values())), count, key)
            self.assertEqual(result.tir, 5 if key == "prism" else 0, key)
            self.assertEqual(result.truncated, 0)
        prism = trace(example("prism"))
        self.assertEqual([s.event for s in prism.segments[:4]], ["refraction", "tir", "refraction", "screen"])
        exit_path = prism.segments[3]
        self.assertAlmostEqual(((exit_path.end - exit_path.start) / unit(-45)).imag, 0)

    def test_finite_apertures_nearest_absorber_and_trapped_ray(self):
        ray = element("ray", 0, 12)
        near, far = element("screen", 3, 0, size=15), element("screen", 9, 0)
        result = trace(Scene(elements=(far, near, ray)))
        self.assertEqual(result.screen_hits, {far.id: [12], near.id: []})
        near = replace(near, size=30)
        result = trace(Scene(elements=(far, near, ray)))
        self.assertEqual(result.screen_hits, {far.id: [], near.id: [12]})
        mirrors = (element("mirror", -10, 0), element("mirror", 10, 0))
        loop = trace(Scene(elements=(ray, *mirrors)))
        self.assertEqual(loop.truncated, 1)
        self.assertEqual(len(loop.segments), MAX_EVENTS)
        self.assertEqual(loop.segments[2].end, loop.segments[0].end)

    def test_full_circle_samples_are_distinct(self):
        rays = list(emissions(element("point", spread=360, count=4)))
        self.assertEqual(len({complex(round(d.real, 8), round(d.imag, 8)) for _, d in rays}), 4)


class RayFileTests(unittest.TestCase):
    def test_all_scenes_roundtrip(self):
        for key in EXAMPLES:
            with self.subTest(key=key):
                scene = example(key)
                self.assertEqual(Scene.from_json(scene.to_json()), scene)

    def test_invalid_fields_and_excess_samples(self):
        scene = example("lens")
        for key, value in (("version", True), ("version", 2), ("extensions", 1), ("unit", "cm")):
            doc = json.loads(scene.to_json())
            doc[key] = value
            with self.assertRaises(ValueError):
                Scene.from_json(json.dumps(doc))
        for key, value in (("focal", 0), ("x", float("nan")), ("angle", True), ("id", [])):
            doc = json.loads(scene.to_json())
            doc["elements"][1][key] = value
            with self.assertRaises(ValueError):
                Scene.from_json(json.dumps(doc))
        with self.assertRaises(ValueError):
            validate(Scene(elements=tuple(element("beam", count=41) for _ in range(6))))
        with self.assertRaises(ValueError):
            validate(Scene(elements=(scene.elements[0], scene.elements[0])))
