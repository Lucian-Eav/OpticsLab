"""Independent intensity, ring-position and calibration checks for spectroscopy labs."""
import unittest

import numpy as np

from src.experiments.spectral_workshop import EXPERIMENTS, PRESETS, SCAN_KEYS, white_light
from src.views.bench_scenes import _Layout
from src.views.spectral_benches import SCENES


MIC, FP = EXPERIMENTS


def centre(image):
    ny, nx = image.shape[:2]
    return image[ny//2, nx//2]


def solve(exp, **changes):
    return exp.solve(dict(exp.defaults(), **changes))


def extrema(x, y, low=False):
    if low:
        y = -y
    return x[1:-1][(y[1:-1] > y[:-2]) & (y[1:-1] > y[2:])]


class MichelsonReadout(unittest.TestCase):
    def test_fine_step_counts_ring_and_ring_radius_tracks_interference_order(self):
        initial = solve(MIC)
        dark = solve(MIC, fine=150)
        cycle = solve(MIC, fine=300)
        self.assertAlmostEqual(centre(initial.panels[0].data), 1)
        self.assertAlmostEqual(centre(dark.panels[0].data), 0)
        self.assertAlmostEqual(centre(cycle.panels[0].data), 1)
        # Follow the same ring m=499 while the central order goes 500 -> 501.
        for ref, order in [(initial, 500), (cycle, 501)]:
            panel = ref.panels[0]
            radial = panel.data[panel.data.shape[0]//2]
            slopes = np.linspace(*panel.xlim, radial.size)
            maxima = extrema(slopes, radial)
            predicted = 1000*np.sqrt((order/499)**2 - 1)
            self.assertLess(np.min(abs(maxima-predicted)), .4)
        self.assertEqual(SCAN_KEYS[MIC.key](MIC.defaults()), 'fine')

    def test_mirror_image_wedge_pitch_and_angular_washout(self):
        values = dict(coarse=0, tilt=.6)
        wedge = solve(MIC, plane=1, **values).panels[0].data
        x = np.linspace(-2, 2, wedge.shape[1])
        maxima = extrema(x, wedge[0])
        np.testing.assert_allclose(np.diff(maxima), .5, atol=.015)
        np.testing.assert_array_equal(wedge[0], wedge[-1])
        angle = solve(MIC, coarse=.15, tilt=.60).panels[0].data
        self.assertLess(np.ptp(angle), .01)
        self.assertGreater(np.ptp(wedge), .999)

    def test_broadband_colours_are_symmetric_and_shift_with_zero_path(self):
        values = dict(source=1, plane=1, coarse=0, tilt=.65)
        result = solve(MIC, fine=280, **values)
        pic = result.panels[0]
        self.assertEqual(pic.palette, 'rgb')
        x = np.linspace(*pic.xlim, pic.data.shape[1])
        # Zero OPD gives all channels near their common calibrated maximum.
        brightness = pic.data[0].sum(axis=1)
        self.assertLess(abs(x[brightness.argmax()] + .280/.65), .009)
        self.assertGreater(np.max(np.ptp(pic.data[0], axis=1)), .35)
        outside = solve(MIC, source=1, plane=1, tilt=.65, coarse=.03).panels[0].data
        np.testing.assert_allclose(np.ptp(outside, axis=1), 0, atol=1e-9)
        np.testing.assert_allclose(white_light([-371, 0, 371])[0], white_light(371))
        np.testing.assert_allclose(white_light(50000), white_light(0)/2)

    def test_visibility_is_envelope_of_measured_fine_interferogram(self):
        for dmm in [0, .07235, .14470, .2894, .4341]:
            result = solve(MIC, source=2, coarse=dmm)
            # Independently mix two monochromatic intensities over one local period.
            mirror = dmm*1e6 + np.linspace(-147.325, 147.325, 4001)
            local = (2+np.cos(4*np.pi*mirror/589.)+np.cos(4*np.pi*mirror/589.6))/4
            measured = (local.max()-local.min())/(local.max()+local.min())
            self.assertAlmostEqual(measured, float(dict(result.readings)['轴上 V']), delta=.002)
        measured = solve(MIC, source=2, a=.1447, b=.4341, pick=2)
        tr = measured.trace
        mins = extrema(tr.x, tr.curves[0][1], low=True)
        np.testing.assert_allclose(mins[:2], [.14470, .43409], atol=.00043)
        self.assertEqual(tr.pick_x, 'b')
        self.assertEqual(tr.marks, [('A', .1447), ('B', .4341)])
        self.assertEqual(dict(measured.readings)['由游标估算 Δλ'], '0.6000 nm')
        self.assertEqual(SCAN_KEYS[MIC.key](dict(MIC.defaults(), source=2)), 'coarse')


class FabryPerotReadout(unittest.TestCase):
    def test_line_profile_matches_sum_of_round_trip_fields(self):
        results = solve(FP, double=0, gap=1.5, r=.90)
        x, trans = results.trace.x, results.trace.curves[0][1]
        for index in (239, 488, 787, 1209, 1658):
            q = .90*np.exp(2j*np.pi*x[index]*1e9*(2*.0015)/299792458.)
            field = .10*np.sum(q**np.arange(450))
            self.assertAlmostEqual(abs(field)**2, trans[index], places=12)
        peaks = extrema(x, trans)
        np.testing.assert_allclose(peaks[:2], [0, 99.930819], atol=.001)

    def test_measured_half_height_and_width_scale_with_cavity_length(self):
        for length, expected in [(1.5, 3.3545), (3., 1.6773)]:
            r = solve(FP, gap=length, double=0, window=1, a=-1.68, b=1.68, pick=1)
            x, y = r.trace.x, r.trace.curves[0][1]
            left = x < 0
            width = -2*np.interp(.5, y[left], x[left])
            self.assertAlmostEqual(width, expected, delta=.001)
            self.assertEqual(r.trace.pick_x, 'a')
            self.assertEqual(dict(r.readings)['两游标 |B−A|'], '3.360 GHz')

    def test_resolved_merged_and_alias_pairs(self):
        sharp = solve(FP, r=.9, split=8)
        broad = solve(FP, r=.55, split=8)
        for res, expected_count in [(sharp, 2), (broad, 1)]:
            tr = res.trace
            peaks = extrema(tr.x, tr.curves[0][1]); peaks = peaks[(peaks > -2) & (peaks < 10)]
            self.assertEqual(len(peaks), expected_count)
            np.testing.assert_allclose(tr.curves[0][1], tr.curves[1][1] + tr.curves[2][1])
        for gap, predicted in ((1.5, 8.0692), (1., 41.8962)):
            res = solve(FP, gap=gap, split=108)
            x = res.trace.x
            peaks1 = extrema(x, res.trace.curves[1][1]); peaks2 = extrema(x, res.trace.curves[2][1])
            self.assertAlmostEqual(np.min(abs(peaks1[:, None]-peaks2[None, :])), predicted, delta=.001)

    def test_wavelength_calibration_and_zero_separation(self):
        tr = solve(FP, unit=1, pm=10).trace
        peaks = extrema(tr.x, tr.curves[2][1]); target = (299792458/.000000599990 - 299792458/.000000600000)/1e9
        self.assertLess(np.min(abs(peaks-target)), 1e-6)
        double = solve(FP, split=0)
        single = solve(FP, double=0)
        np.testing.assert_allclose(double.panels[0].data, single.panels[0].data)
        np.testing.assert_allclose(double.trace.curves[0][1], single.trace.curves[0][1])

    def test_camera_readout_and_drag_geometry_for_each_teaching_preset(self):
        for exp in EXPERIMENTS:
            for name, preset in PRESETS[exp.key]:
                with self.subTest(experiment=exp.key, preset=name):
                    values = exp.defaults() | preset
                    rr = exp.solve(values)
                    layout = _Layout(values['w'])
                    SCENES[exp.key](layout, values, rr)
                    head = next(p for p in layout.parts if p['kind'] == 'screen')
                    self.assertEqual(head['texture'].shape[-1], 3)
                    self.assertGreater(head['texture'].max(), 40)
                    for key, anchor, direction in layout.scene['handles']:
                        self.assertIn(key, values)
                        self.assertEqual(len(anchor), 3)
                        self.assertGreater(np.linalg.norm(direction), 0.)


if __name__ == '__main__':
    unittest.main()
