"""Physics and readout checks for the three Chapter 6 aperture experiments."""
import unittest

import numpy as np

from src.experiments import aperture_studio as lab
from src.views.aperture_benches import SCENES
from src.views.bench_scenes import _Layout


class ApertureStudio(unittest.TestCase):
    def setUp(self):
        self.pinhole, self.babinet, self.zones = (exp.defaults() for exp in lab.EXPERIMENTS)

    def test_pinhole_fixed_exposure_inversion_and_blur(self):
        positive = lab.pinhole(self.pinhole)
        tiny = lab.pinhole(self.pinhole | {'d': .10})
        wide = lab.pinhole(self.pinhole | {'d': 1.0})
        def value(result, key):
            return float(dict(result.readings)[key].split()[0])
        central = value(positive, '点像半能量直径')
        self.assertLess(central, value(tiny, '点像半能量直径')/2)
        self.assertLess(central, value(wide, '点像半能量直径')/2)
        self.assertLess(tiny.panels[0].data.max(), positive.panels[0].data.max()/5)
        self.assertGreater(wide.panels[0].data.mean(), positive.panels[0].data.mean()*8)
        # The physical line target is at +x. Its three projected peaks are on -x.
        image = positive.panels[0]
        x = np.linspace(*image.xlim, image.data.shape[1])
        row = image.data[image.data.shape[0]//2]
        peaks = np.flatnonzero((row[:-2]<row[1:-1]) & (row[1:-1]>row[2:])) + 1
        observed = x[peaks[(x[peaks]>-1.7) & (x[peaks]<-.22)]]
        predicted = -.2*np.array([6.6,4.2,1.8])
        np.testing.assert_allclose(observed, predicted, atol=.035)

    def test_circle_centre_and_poisson_surrounding_dark_region(self):
        for radius, distance, wave in ((.57,160,532), (.8,70,420), (.32,320,650)):
            v = self.babinet | {'radius':radius, 'z':distance, 'w':wave}
            disk = lab.babinet(v)
            hole = lab.babinet(v | {'mode':1})
            line = disk.trace.curves[0][1]
            self.assertAlmostEqual(line[len(line)//2], 1., places=10)
            expected = 4*np.sin(np.pi*radius**2/(2*wave*1e-6*distance))**2
            np.testing.assert_allclose(hole.panels[0].data[210,210]*4, expected, atol=1.e-10)
            if radius > .5:
                self.assertLess(line[(abs(disk.trace.x)<radius)].min(), .12)

    def test_blind_width_from_observed_dark_fringe_coordinates(self):
        for sample, width in enumerate(lab.WIRES_UM):
            v = self.babinet | {'mode':3, 'sample':sample, 'order':2}
            result = lab.babinet(v)
            xx = result.trace.x
            line = result.panels[0].data[0]
            dips = np.flatnonzero((line[:-2]>line[1:-1]) & (line[1:-1]<line[2:]))+1
            right = dips[xx[dips]>.1][1]
            left = dips[xx[dips]<-.1][-2]
            values = v | {'a':xx[left], 'b':xx[right]}
            measured = dict(lab.babinet(values).readings)
            self.assertAlmostEqual(float(measured['游标实测宽度'].split()[0]), width, delta=.5)
            self.assertNotIn('试样标称宽度', measured)
            self.assertIn('试样标称宽度', dict(lab.babinet(values|{'reveal':1}).readings))
            wrong = dict(lab.babinet(values | {'order':1}).readings)
            self.assertAlmostEqual(float(wrong['游标实测宽度'].split()[0]),width/2,delta=.3)
        # Complementarity extends through the direct-beam region at the level of fields.
        x, slit, wire = lab._slit_wire_lines(.092, 220, 532)
        incident = np.sqrt(2*np.pi)*1.6/.092*np.exp(-2*(np.pi*1.6*x/(.000532*220))**2)
        np.testing.assert_allclose(slit+wire, incident, atol=1.e-13)

    def test_independent_zones_and_off_axis_camera_match_axial_integral(self):
        for opened in ([0]*8, [1,0,0,0,0,0,0,0], [1,1,0,0,0,0,0,0],
                       [1,0,1,0,1,0,1,0], [0,1,0,1,0,1,0,1], [1]*8):
            result = lab.zones(self.zones | dict(zip(lab.ZONE_KEYS, opened)))
            expected = (2*sum(np.array(opened)*(-1)**np.arange(8)))**2
            self.assertAlmostEqual(result.panels[0].data[125,125]*64, expected, places=8)
        for pattern, parity in ((1,1), (2,0)):
            selected = lab.open_zones(self.zones | {'pattern':pattern, 'focus':200})
            np.testing.assert_array_equal(selected, np.arange(1,9)%2==parity)
        # The default plate peaks at f and f/3 when scanned, then moves with wavelength.
        result = lab.zones(self.zones | {'illum':1})
        for w, (_, ys) in zip(lab.RGB_WAVES, result.trace.curves):
            zz = result.trace.x
            for order in (1,3):
                theory = self.zones['focus']*self.zones['design']/w/order
                region = abs(zz-theory)<theory*.08
                measured = zz[region][np.argmax(ys[region])]
                self.assertAlmostEqual(measured, theory, delta=(zz[1]-zz[0]))
        other = lab.zones(self.zones | {'illum':1, 'z':self.zones['focus']*self.zones['design']/630})
        self.assertEqual(np.argmax(other.panels[0].data[125,125]),0)
        np.testing.assert_allclose(lab.zone_radii(532,180), np.sqrt(2)*lab.zone_radii(532,90))

    def test_receiver_and_draggable_controls_for_every_preset(self):
        for exp in lab.EXPERIMENTS:
            for _, changes in lab.PRESETS[exp.key]:
                v = exp.defaults() | changes
                def scene(values):
                    s = _Layout(values['w'])
                    r = exp.solve(values)
                    SCENES[exp.key](s, values, r)
                    self.assertTrue(all(np.all(np.isfinite(p.data)) for p in r.panels))
                    screens = [p for p in s.parts if p['kind']=='screen']
                    self.assertGreater(np.ptp(screens[-1]['texture']), 0)
                    return {key:(np.asarray(p), np.asarray(scale)) for key,p,scale in s.scene['handles']}
                before = scene(v)
                key = lab.SCAN_KEYS[exp.key]
                if callable(key):
                    key = key(v)
                knob = next(k for k in exp.knobs if k.key==key)
                after = scene(v | {key:v[key]+knob.step})
                np.testing.assert_allclose(after[key][0]-before[key][0], knob.step*before[key][1], atol=1e-12)


if __name__ == '__main__':
    unittest.main()
