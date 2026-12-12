"""Independent detector-based benchmarks for polarization measurements."""
import unittest

import numpy as np

from src.experiments import polar_measure as lab
from src.views.bench_scenes import _Layout
from src.views.polar_measure_benches import SCENES


class Polarimetry(unittest.TestCase):
    def setUp(self):
        self.params = lab.EXPERIMENTS[0].defaults()

    def collect(self, sample, readings=None):
        state = None
        for index in range(1, 7):
            v = self.params | {"sample":sample, "setting":index}
            if readings is not None:
                v["_sensor"] = lab.SPOT*readings[index-1]
            state = lab.act("polarimeter", "record", v, state)
            self.assertEqual(len(state["channels"]), index)
        return state

    def test_equal_power_blind_beams_with_and_without_quarter_wave_plate(self):
        for sample in (0, 1, 5):  # left, unpolarized, right
            params = self.params | {"sample":sample}
            no_plate = lab.polarimeter(params)
            np.testing.assert_allclose(no_plate.trace.curves[0][1], .5)
            with_plate = lab.polarimeter(params | {"qwp":1})
            curve = with_plate.trace.curves[0][1]
            theta = np.deg2rad(with_plate.trace.x)
            sign = {0:-1, 1:0, 5:1}[sample]
            np.testing.assert_allclose(curve, (1+sign*np.sin(2*theta))/2, atol=1e-14)
            self.assertFalse(any("揭晓" in label for label, _ in with_plate.readings))

    def test_six_independent_records_recover_each_source_type_and_handedness(self):
        for sample, shape, p in ((0,"圆偏振 · 左旋",1), (1,"非偏振光",0), (2,"线偏振",1),
                                 (3,"椭圆偏振 · 右旋",1), (4,"部分偏振 · 右旋",.42),
                                 (5,"圆偏振 · 右旋",1)):
            with self.subTest(sample=sample):
                state = self.collect(sample)
                values = lab.reconstruct(state["channels"])
                kind, degree = lab.describe(values)
                self.assertAlmostEqual(values[0], 1)
                self.assertEqual(kind, shape)
                self.assertAlmostEqual(degree, p)
                if sample == 2:
                    t = np.deg2rad(2*28)
                    np.testing.assert_allclose(values, [1,np.cos(t),np.sin(t),0], atol=1e-14)
                self.assertIsNone(lab.reconstruct({k:v for k,v in state["channels"].items() if k != "R"}))

    def test_injected_detector_counts_control_inversion_and_replacing_one_shot(self):
        state = self.collect(2, [.55,.45,.7,.3,.8,.2])
        np.testing.assert_allclose(lab.reconstruct(state["channels"]), [1,.1,.4,-.6])
        params = self.params | {"setting":2, "_sensor":.1*lab.SPOT}
        updated = lab.act("polarimeter", "record", params, state)
        self.assertAlmostEqual(state["channels"]["V"], .45)
        np.testing.assert_allclose(lab.reconstruct(updated["channels"]), [.65,.45,.4,-.6])
        result = lab.polarimeter(self.params | {"_state":state})
        self.assertEqual(dict(result.readings)["重建 S₂ / S₃"], "0.400 / -0.600")
        self.assertEqual(lab.act("polarimeter", "clear", self.params, state), {})


class BabinetAndPlates(unittest.TestCase):
    def setUp(self):
        self.params = lab.EXPERIMENTS[1].defaults()

    def test_matched_quarter_wave_plates_pass_through_circular_to_rotated_linear(self):
        p = self.params
        fields = lab.train_fields(p)
        np.testing.assert_allclose(abs(fields[1]), np.sqrt(.5), atol=2e-14)
        self.assertAlmostEqual((fields[1][1]/fields[1][0]).imag, -1)
        np.testing.assert_allclose(abs(fields[2]), [0,1], atol=2e-14)
        self.assertAlmostEqual(lab.sensor_reading(lab.compensator(p).panels[0].data), 1)
        compensate = lab.train_fields(p | {"axis_b":135})
        np.testing.assert_allclose(abs(compensate[2]), [1,0], atol=2e-14)
        for w in (460, 650):
            result = lab.compensator(p | {"w":w})
            self.assertAlmostEqual(lab.sensor_reading(result.panels[0].data),
                                   np.sin(.5*np.pi*532/w)**2)

    def test_switched_nonparallel_plates_change_polarization(self):
        # QWP along x and HWP at 22.5°: forward yields diagonal linear;
        # reverse yields left circular. An analyzer at 45° separates them.
        p = self.params | {"axis_a":0, "axis_b":22.5, "plate_b":1, "analyzer":45}
        for order, power in ((0, 1), (1, .5)):
            result = lab.compensator(p | {"order":order})
            self.assertAlmostEqual(lab.sensor_reading(result.panels[0].data), power)
            first_label = "B" if order else "A"
            scene = _Layout(532)
            SCENES["compensator"](scene, p | {"order":order}, result)
            mounts = [part for part in scene.parts if part["kind"] == "waveplate"]
            self.assertTrue(mounts[0]["label"].startswith(first_label))

    def test_nulls_reject_light_and_determine_only_modulo_full_wave(self):
        for sample, x1, expected in ((0,-.20,72), (1,-1.90,225), (2,-.20,72)):
            p = self.params | {"mode":1, "sample":sample}
            wrong = lab.act("compensator", "null", p | {"position":1.60}, {})
            self.assertNotIn("x0", wrong)
            state = lab.act("compensator", "null", p | {"position":.6}, {})
            self.assertEqual(state["x0"], .6)
            for offset in (0., 4.):
                v = p | {"insert":1, "position":x1 + offset}
                result = lab.compensator(v)
                self.assertLess(result.panels[0].data.max(), 1e-13)
                marked = lab.act("compensator", "null", v, state)
                result = lab.compensator(v | {"_state":marked})
                self.assertEqual(dict(result.readings)["实测延迟 · 模 360°"], f"{expected:.1f}° + m×360°")
                self.assertEqual(len(result.trace.marks), 2)

    def test_wedges_move_with_the_scale_and_sample_holder(self):
        positions = []
        for v in (self.params | {"mode":1}, self.params | {"mode":1,"position":1.4,"insert":1}):
            scene = _Layout(v["w"])
            SCENES["compensator"](scene,v,lab.compensator(v))
            wedges = [p for p in scene.parts if p["kind"] == "prism"]
            self.assertEqual(len(wedges), 2)
            self.assertEqual(wedges[0]["pos"], wedges[1]["pos"])
            positions.append(wedges[0]["pos"][1])
            plate = next(p for p in scene.parts if p["kind"] == "waveplate")
            self.assertEqual(plate["pos"][1] == 0, bool(v["insert"]))
        self.assertGreater(positions[1],positions[0])
