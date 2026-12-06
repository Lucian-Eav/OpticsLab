"""Tests for measurements obtained from dark-fringe positions and sampled white-light signals."""
import unittest

import numpy as np

from src.experiments import surface_workshop as lab
from src.views.bench_scenes import _Layout
from src.views.surface_benches import SCENES


def dark_pixels(line):
    return np.flatnonzero((line[1:-1] < line[:-2]) & (line[1:-1] <= line[2:])) + 1


class SurfaceWorkshop(unittest.TestCase):
    def setUp(self):
        self.wedge, self.white = [exp.defaults() for exp in lab.EXPERIMENTS]

    def test_wire_is_measured_from_counted_fringe_positions(self):
        for index, (sample, length) in enumerate(((0, 45), (1, 30), (2, 65))):
            v = self.wedge | {"sample": sample, "length": length}
            image = lab.wedge(v).panels[0]
            x = np.linspace(*image.xlim, image.data.shape[1])
            dark = dark_pixels(image.data[100])
            n = 7
            v.update(a=x[dark[1]], b=x[dark[1+n]], intervals=n)
            blind = dict(lab.wedge(v).readings)
            measured = float(blind["细丝实测直径"].split()[0])
            # Picking the nearest dark pixel at each end gives at most one
            # image pitch of span error, plus the displayed rounding.
            tolerance = lab.WIRES_UM[index]*(x[1]-x[0])/(v["b"]-v["a"]) + .005
            self.assertAlmostEqual(measured, lab.WIRES_UM[index], delta=tolerance)
            self.assertNotIn("细丝标称直径", blind)
            self.assertIn("细丝标称直径", dict(lab.wedge(v | {"reveal": 1}).readings))
            # Miscounting one interval changes the inferred diameter proportionally.
            wrong = dict(lab.wedge(v | {"intervals": n+1}).readings)
            self.assertAlmostEqual(float(wrong["细丝实测直径"].split()[0]), measured*(n+1)/n, delta=.02)

    def test_downward_gap_change_displaces_dark_fringe_towards_thicker_side(self):
        v = self.wedge | {"mode": 1, "bump": 0}
        flat = lab.wedge(v).panels[0].data
        bumped = lab.wedge(v | {"bump": 100}).panels[0].data
        centre = len(flat)//2
        original = dark_pixels(flat[centre])
        m = np.argmin(abs(original - flat.shape[1]//2))
        bend = dark_pixels(bumped[centre])[m] - original[m]
        self.assertGreater(bend, 5)
        self.assertLessEqual(abs(dark_pixels(bumped[-1])[m] - original[m]), 1)

    def test_newton_fit_uses_measured_ring_diameters_and_replacement(self):
        v = self.wedge | {"mode": 2, "sample": 1}
        result = lab.wedge(v)
        x, line = result.trace.x, result.trace.curves[0][1]
        positive = [i for i in dark_pixels(line) if x[i] > 0.02]
        records = ()
        for order in (3, 6, 10, 14):
            right = x[positive[order-1]]
            v.update(order=order, a=-right, b=right)
            records = lab.record_ring(v, records)
        radius, offset, residual = lab.fit_rings(records, v["w"])
        self.assertAlmostEqual(radius, 925., delta=8)
        self.assertLess(abs(offset), .15)
        self.assertLess(residual, .11)
        trace = lab.wedge(v | {"_rings": records, "ringplot": 1}).trace
        np.testing.assert_array_equal(trace.x, [3, 6, 10, 14])
        # Remeasuring order 14 incorrectly must move the fit, without adding a row.
        altered = lab.record_ring(v | {"b": v["b"]+.25}, records)
        self.assertEqual(len(altered), len(records))
        self.assertGreater(lab.fit_rings(altered, v["w"])[0], radius+55)
        with self.assertRaises(ValueError):
            lab.record_ring(v | {"a": 1.})

    def test_acquired_signals_match_actual_camera_pixels_and_recover_step(self):
        v = self.white
        self.assertEqual(len(lab.whitescan(v).panels), 1)
        scan = lab.acquire_whitescan(v)
        v = v | {"_white_scan": scan, "z": float(scan.z[107]), "active": 0,
                 "ax": -8.5, "ay": 7., "bx": 13.5, "by": -12.}
        result = lab.whitescan(v)
        camera, heights = result.panels
        self.assertEqual((heights.palette, heights.xunit, heights.yunit), ("height", "μm", "μm"))
        self.assertEqual((camera.pick_x, camera.pick_y), ("ax", "ay"))
        self.assertEqual(camera.probes, [("A", -8.5, 7.), ("B", 13.5, -12.)])
        np.testing.assert_allclose(scan.frames[107], camera.data, atol=5e-8)
        self.assertIn(("两点高度差 B−A", "+1.670 μm"), result.readings)
        for i, (_, x, y) in enumerate(camera.probes):
            iy, ix = np.where(lab.CY == y)[0][0], np.where(lab.CX == x)[0][0]
            raw = result.trace.curves[i][1]
            np.testing.assert_array_equal(raw, scan.frames[:, iy, ix])
            self.assertAlmostEqual(heights.data[iy, ix], (-.82, .85)[i], delta=.001)
            self.assertGreater(abs(scan.z[np.argmax(raw)] - heights.data[iy, ix]), .006)
        next_point = lab.whitescan(v | {"bx": -3, "by": 11.5})
        self.assertIn(("两点高度差 B−A", "+0.000 μm"), next_point.readings)
        self.assertEqual(len(lab.whitescan(v | {"band": 65}).panels), 1)

    def test_reconstruction_follows_external_stack_and_ignores_carrier_phase(self):
        z = lab.Z
        h = np.array([[-1.053, -.426], [.702, 1.603]])
        phase = np.array([[1.6, -.8], [2.2, -1.4]])
        dz = z[:, None, None] - h
        frames = 1.9 + .28 * np.exp(-dz**2/.5) * np.cos(2*np.pi*dz/.27 + phase)
        np.testing.assert_allclose(lab.reconstruct_heights(z, frames), h, atol=.0002)
        np.testing.assert_allclose(lab.reconstruct_heights(z, frames[::-1]), -h, atol=.0002)

    def test_slopes_and_coherence_width_from_real_measurements(self):
        widths = []
        for band in (65, 140):
            v = self.white | {"sample": 1, "band": band, "traceview": 1}
            scan = lab.acquire_whitescan(v)
            result = lab.whitescan(v | {"_white_scan": scan})
            signal = result.trace.curves[0][1]
            above_half = scan.z[signal > .5*signal.max()]
            widths.append(np.ptp(above_half))
            self.assertIn(("两点高度差 B−A", "+1.080 μm"), result.readings)
            h = result.panels[1].data
            self.assertAlmostEqual((h[36,72]-h[36,24])/24, .054, places=4)
            self.assertAlmostEqual((h[54,48]-h[18,48])/18, -.035, places=4)
        self.assertGreater(widths[0], 1.8*widths[1])

    def test_stage_and_cursor_handles_follow_their_physical_controls(self):
        for exp in lab.EXPERIMENTS:
            for _, preset in lab.PRESETS[exp.key]:
                v = exp.defaults() | preset
                def scene(values):
                    table = _Layout(values.get("w"))
                    SCENES[exp.key](table, values, exp.solve(values))
                    self.assertTrue(any(p["kind"] == "screen" for p in table.parts))
                    return {name: (np.asarray(point), np.asarray(scale))
                            for name, point, scale in table.scene["handles"]}
                before = scene(v)
                key = "z" if exp.key == "whitescan" else "b"
                after = scene(v | {key: v[key]+1})
                np.testing.assert_allclose(after[key][0]-before[key][0], before[key][1], atol=1e-9)


if __name__ == "__main__":
    unittest.main()
