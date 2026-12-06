"""Numerical measurements from independent signals, pupil response and detector output."""
import unittest

import numpy as np

from src.experiments import imaging_studio as lab
from src.lesson_notes import imaging_reading
from src.views.bench_scenes import _Layout
from src.views.imaging_benches import SCENES


def measured_peaks(result):
    """Locate prominent detector maxima on the central row without source wavelengths."""
    signal = result.panels[0].data[result.panels[0].data.shape[0]//2]
    indices = np.flatnonzero((signal[1:-1] > signal[:-2]) & (signal[1:-1] >= signal[2:]) &
                             (signal[1:-1] > .20*signal.max()))+1
    return result.trace.x[indices]


class ImagingStudio(unittest.TestCase):
    def setUp(self):
        self.q, self.f, self.g = [e.defaults() for e in lab.EXPERIMENTS]

    def test_equal_and_unequal_stars_produce_different_valleys_at_same_separation(self):
        equal = lab.imagequality(self.q | {'ratio':1, 'separation':1.15})
        dark = lab.imagequality(self.q | {'ratio':.08, 'separation':1.15})
        self.assertTrue(.68 < float(dict(equal.readings)['谷底 / 较弱峰']) < .80)
        self.assertGreater(float(dict(dark.readings)['谷底 / 较弱峰']), .95)
        self.assertEqual(dict(lab.imagequality(self.q | {'na':.1,'ratio':.08}).readings)['实测峰距'], '未见两个中心峰')
        np.testing.assert_allclose(dark.trace.curves[0][1], dark.panels[0].data[dark.panels[0].data.shape[0]//2])

    def test_mtf_agrees_with_analytic_circular_pupil_and_image_contrast(self):
        base = self.q | {'target':2,'frequency':625}
        for na in (.2,.3,.5):
            v = base | {'na':na}
            res = lab.imagequality(v)
            rho = v['frequency']/1000*(v['w']/1000)/(2*na)
            expected = 2/np.pi*(np.arccos(rho)-rho*np.sqrt(1-rho**2))
            signal = res.panels[0].data[0]
            measured = np.ptp(signal)/(signal.max()+signal.min())/.8
            self.assertAlmostEqual(measured, expected, delta=.014)
            self.assertAlmostEqual(measured, float(dict(res.readings)['正弦靶实测 MTF']), delta=.001)
        extreme = lab.imagequality(base | {'frequency':2900})
        self.assertAlmostEqual(np.ptp(extreme.panels[0].data),0, places=10)
        focus, offset = [lab.imagequality(base | {'defocus':z}).panels[0].data for z in (0,6)]
        self.assertLess(np.ptp(offset),np.ptp(focus)*.55)

    def test_line_target_contrast_changes_with_defocus_and_frequency(self):
        v = self.q | {'target':1, 'frequency':500}
        sharp = lab.imagequality(v)
        blurry = lab.imagequality(v | {'defocus':6})
        high = lab.imagequality(v | {'frequency':1650})
        self.assertGreater(float(dict(sharp.readings)['三线中央区对比度']),
                           float(dict(blurry.readings)['三线中央区对比度'])+.12)
        self.assertLess(float(dict(high.readings)['三线中央区对比度']), .16)
        np.testing.assert_allclose(sharp.trace.curves[0][1],sharp.panels[0].data[np.argmin(abs(lab.X-7))])

    def test_single_spectral_spot_is_traveling_wave_of_constant_intensity(self):
        phase = lab.fourierbench(self.f | {'mask':1,'mask_x':lab.ORDER_PITCH,'profile':1})
        A,B = (entry[1] for entry in phase.trace.curves)
        complex_row = A+1j*B
        np.testing.assert_allclose(np.angle(complex_row[1:]/complex_row[:-1]),2*np.pi/24,atol=1e-11)
        self.assertLess(np.ptp(phase.panels[0].data),1e-12)
        self.assertEqual(dict(phase.readings)['相机强度周期'],'无周期变化')
        off = lab.fourierbench(self.f | {'mask':1,'mask_x':lab.ORDER_PITCH,'mask_y':.2})
        self.assertLess(off.panels[0].data.max(),1e-20)

    def test_parity_masks_have_measured_field_and_intensity_periods(self):
        for mode, field_shift, intensity_shift in ((0,24,24),(4,12,12),(5,24,12)):
            r = lab.fourierbench(self.f | {'mask':mode,'profile':1})
            real,imag = [c[1] for c in r.trace.curves]
            field = real+1j*imag
            image = r.panels[0].data[0]
            for values,k,name in ((field,field_shift,'重建复场周期'),(image,intensity_shift,'相机强度周期')):
                for smaller in range(1,k):
                    self.assertGreater(np.max(abs(values-np.roll(values,smaller))), 1e-4)
                np.testing.assert_allclose(values,np.roll(values,k),atol=1e-12)
                self.assertEqual(dict(r.readings)[name],f'{k*lab.FDX:.3f} mm')
        blank = np.ones(76)*1e-4
        self.assertIsNone(lab.measured_period(blank,.011))

    def test_complementary_masks_restore_clean_image_only_when_both_sidebands_removed(self):
        v = self.f | {'object':1,'mask_x':lab.NOISE_CENTRE[0],'mask_y':lab.NOISE_CENTRE[1],'radius':.15}
        clean = lab.fourier_object(1)[0]**2
        rms = lambda u: np.sqrt(np.mean((u-clean)**2))
        raw = lab.fourierbench(v).panels[2].data
        single = lab.fourierbench(v | {'mask':2})
        dual = lab.fourierbench(v | {'mask':3})
        wrong = lab.fourierbench(v | {'mask':3,'mask_x':-.7})
        self.assertAlmostEqual(rms(single.panels[0].data)/rms(raw),.5,delta=.05)
        self.assertLess(rms(dual.panels[0].data),.015*rms(raw))
        self.assertGreater(rms(wrong.panels[0].data),.9*rms(raw))
        self.assertEqual((dual.panels[1].pick_x,dual.panels[1].pick_y),('mask_x','mask_y'))

    def test_unknown_wavelengths_are_measured_from_two_reference_peaks(self):
        for order, angle, blaze in ((1,5,10),(2,9,22)):
            v = self.g | {'order':order,'incidence':angle,'blaze':blaze,'grooves':3500}
            refs = measured_peaks(lab.gratingspec(v))
            unknown = measured_peaks(lab.gratingspec(v | {'cursor':2}))
            self.assertEqual((len(refs),len(unknown)),(2,2))
            read = v | dict(zip(lab.CURSORS,[*refs,*unknown])) | {'cursor':3}
            outcome = dict(lab.gratingspec(read).readings)
            self.assertNotIn('未知灯标称值',outcome)
            calculated = np.fromstring(outcome['未知双线实测波长'][:-3].replace('/',' '),sep=' ')
            np.testing.assert_allclose(calculated,lab.UNKNOWN,atol=.008)
            self.assertAlmostEqual(float(outcome['双线实测间隔'].split()[0]),.6,delta=.008)
            shifted = dict(lab.gratingspec(read | {'ref_a':refs[0]+.9}).readings)
            self.assertNotEqual(shifted['未知双线实测波长'],outcome['未知双线实测波长'])
            self.assertEqual(lab.gratingspec(read).panels[0].pick_x,'line_b')
        self.assertIsNone(lab.calibration(1500,1500))
        self.assertIsNone(lab.calibration(0,1500))

    def test_width_resolution_blaze_and_overlapping_orders(self):
        v = self.g | {'cursor':2}
        widths = []
        for n, expected in ((400,1),(2400,2)):
            r = lab.gratingspec(v | {'grooves':n})
            self.assertEqual(len(measured_peaks(r)),expected)
            widths.append(float(dict(r.readings)['标线 A 半高全宽'].split()[0]))
        self.assertAlmostEqual(widths[0]/widths[1],6,delta=.02)
        off = lab.gratingspec(v | {'blaze':25})
        self.assertLess(off.panels[0].data.max(),.09*lab.gratingspec(v).panels[0].data.max())
        uv = lab.gratingspec(v | {'uv':1})
        reference = lab.gratingspec(v)
        contribution = uv.trace.curves[1][1]
        np.testing.assert_allclose(uv.trace.curves[0][1]-reference.trace.curves[0][1],contribution,atol=1e-15)
        left,right = measured_peaks(reference)
        self.assertTrue(left < uv.trace.x[np.argmax(contribution)] < right)
        self.assertGreater(contribution.max(),.20)

    def test_calibrated_drag_axes_and_lesson_shape(self):
        for exp, v, keys in ((lab.EXPERIMENTS[0],self.q,('defocus','na','separation')),
                             (lab.EXPERIMENTS[1],self.f | {'mask':2},('mask_x','mask_y')),
                             (lab.EXPERIMENTS[2],self.g,('grooves','blaze'))):
            def anchors(vals):
                view = _Layout(vals.get('w'))
                SCENES[exp.key](view,vals,exp.solve(vals))
                self.assertTrue(any(p['kind']=='screen' for p in view.parts))
                return {key:(np.asarray(point),np.asarray(scale)) for key,point,scale in view.scene['handles']}
            before = anchors(v)
            for key in keys:
                step = next(k.step for k in exp.knobs if k.key==key)
                after = anchors(v | {key:v[key]+step})
                np.testing.assert_allclose(after[key][0]-before[key][0],before[key][1]*step,atol=1e-10)
            self.assertEqual(len(imaging_reading.SECTIONS[exp.key]),4)
            self.assertTrue(imaging_reading.LESSONS[exp.key][2])


if __name__ == '__main__':
    unittest.main()
