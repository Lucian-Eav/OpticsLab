"""Independent optical limits, calibrated records and electrode addressing."""
import unittest

import numpy as np

from src.experiments import active_polar as optics
from src.views.active_polar_benches import SCENES
from src.views.bench_scenes import _Layout


class Polarimeter(unittest.TestCase):
    def setUp(self):
        self.v = optics.EXPERIMENTS[0].defaults()

    def test_same_forward_angle_reciprocal_and_nonreciprocal_return(self):
        for sample, field, forward, returned in ((1, .5, 30, 0), (5, .5, 30, 60), (5, -.5, -30, -60)):
            with self.subTest(sample=sample, B=field):
                v = dict(self.v, sample=sample, field=field, mirror=1)
                np.testing.assert_allclose(optics.rotations(v), (forward, returned), atol=1e-12)
                dark = (92.4 + returned) % 180
                self.assertLess(optics.rotation(dict(v, analyzer=dark)).panels[0].data.max(), 1e-20)
                self.assertAlmostEqual(optics.polarimeter_power(v, dark + 90), 1)

    def test_blind_estimate_comes_from_three_manual_dial_readings(self):
        state = optics.act("rotation", "null", dict(self.v, analyzer=45), {})
        self.assertFalse(state.get("nulls"))
        for sample, dial in ((0, 92.4), (1, 122.4), (2, 110.7)):
            v = dict(self.v, sample=sample, analyzer=dial)
            if sample == 2:
                self.assertIn("待记录", dict(optics.rotation(v | {"_state": state}).readings)["实测盲样浓度"])
            state = optics.act("rotation", "null", v, state)
        v = self.v | {"sample": 2, "_state": state}
        self.assertEqual(dict(optics.rotation(v).readings)["实测盲样浓度"], "13.76 g/100 mL")
        # Two accepted but slightly different readings must yield different
        # concentrations. This catches substituting the sample's hidden truth.
        adjusted = optics.act("rotation", "null", v | {"analyzer": 110.5}, state)
        self.assertEqual(dict(optics.rotation(v | {"_state": adjusted}).readings)["实测盲样浓度"],
                         "13.61 g/100 mL")
        self.assertEqual(state["nulls"][2], 110.7)
        returned = dict(self.v, sample=5, mirror=1, analyzer=152.4)
        state = optics.act("rotation", "null", returned, state)
        self.assertEqual(dict(optics.rotation(returned | {"_state": state}).readings)["相对空白的实测旋角"],
                         "+60.0°")
        self.assertEqual(set(optics.RESET_KEYS["rotation"]), {"length"})


class LiquidCrystal(unittest.TestCase):
    def setUp(self):
        self.v = optics.EXPERIMENTS[1].defaults()

    def test_analytic_uniform_twist_at_zero_voltage(self):
        twist = np.pi / 2
        for thickness, wave in ((3.1, 630), (5.3, 550), (8.4, 460)):
            with self.subTest(thickness=thickness, wave=wave):
                v = dict(self.v, thickness=thickness, w=wave)
                g = np.pi * (optics.N_E - optics.N_O) * thickness * 1000 / wave
                omega = np.hypot(g, twist)
                expected = 1 - (twist * np.sin(omega) / omega)**2
                self.assertAlmostEqual(optics.transmittance(v, 0), expected, delta=.0003)

    def test_lossless_layers_complementary_polarizers_and_anchoring(self):
        for voltage in (0., 1.2, 1.7, 3., 6.):
            v = self.v
            states = optics.lcd_layers(voltage, v["w"], v["thickness"])
            np.testing.assert_allclose(np.sum(abs(states)**2, axis=1), 1., atol=1e-12)
            camera = optics.lcdpixel(dict(v, voltage=voltage)).panels[0].data
            other = optics.lcdpixel(dict(v, voltage=voltage, analyzer=1)).panels[0].data
            np.testing.assert_allclose((camera+other)[1:-1, 1:-1], 1., atol=1e-12)
            np.testing.assert_allclose(optics.director(np.array([0., 1.]), voltage)[1], 0., atol=1e-12)
        self.assertGreater(optics.transmittance(self.v, 0), .99)
        self.assertLess(optics.transmittance(self.v, 5), .02)

    def test_local_write_sweep_restore_and_opposite_scan(self):
        v = dict(self.v, pattern=1, row=1, column=2, voltage=1.7)
        initial = optics.lcdpixel(v).panels[0].data.copy()
        state = optics.act("lcdpixel", "write", v, {})
        after = optics.lcdpixel(v | {"_state": state}).panels[0].data.copy()
        changed = np.zeros_like(initial, dtype=bool)
        n = optics.PITCH
        changed[n+1:2*n-1, 2*n+1:3*n-1] = True
        np.testing.assert_array_equal(abs(initial - after) > 1e-10, changed)
        state = optics.act("lcdpixel", "record", v, state)
        self.assertIn("1.70 V / 0.5876", dict(optics.lcdpixel(v | {"_state": state}).readings).values())
        state = optics.act("lcdpixel", "sweep", v, state)
        read = optics.lcdpixel(v | {"_state": state})
        np.testing.assert_array_equal(read.panels[0].data, after)
        self.assertEqual(len(read.trace.curves[0][1]), 25)
        self.assertAlmostEqual(read.trace.curves[0][1][20], optics.transmittance(v, 5))
        other = v | {"analyzer": 1}
        state = optics.act("lcdpixel", "sweep", other, state)
        curves = optics.lcdpixel(other | {"_state": state}).trace.curves
        self.assertEqual([c[0] for c in curves], ["本方向实测", "另一方向实测"])
        np.testing.assert_allclose(np.sum([c[1] for c in curves], axis=0), 1., atol=1e-12)
        self.assertEqual(optics.pixel_voltages(v, state)[1, 2], 1.7)
        self.assertEqual(dict(optics.lcdpixel(v | {"w": 630, "_state": state}).readings)["本方向扫描"], "未采集")

    def test_presets_build_camera_scenes_and_swap_return_geometry(self):
        for experiment in optics.EXPERIMENTS:
            for name, preset in optics.PRESETS[experiment.key]:
                with self.subTest(preset=name):
                    v = experiment.defaults() | preset
                    result = experiment.solve(v)
                    scene = _Layout(v.get("w"))
                    SCENES[experiment.key](scene, v, result)
                    screen = next(p for p in scene.parts if p["kind"] == "screen")
                    self.assertEqual(screen["texture"].ndim, 3)
                    self.assertTrue(np.isfinite(result.panels[0].data).all())
                    if experiment.key == "rotation":
                        self.assertEqual(bool(v["mirror"]), any(p["kind"] == "mirror" for p in scene.parts))
                        self.assertEqual(scene.scene["wavelength"], 589)
                    else:
                        self.assertIn("depth", [key for key, _, _ in scene.scene["handles"]])


if __name__ == "__main__":
    unittest.main()
