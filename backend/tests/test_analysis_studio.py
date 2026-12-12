import math
import subprocess
import sys
import unittest
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient
from scipy.special import wofz

from src.backend.server import create_app


class AnalysisStudio(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(create_app('test-token'))
        cls.addClassCleanup(cls.client.close)
        cls.client.headers['X-OpticsLab-Token'] = 'test-token'

    def post(self, path, **body):
        r = self.client.post('/api/analysis/' + path, json=body)
        self.assertEqual(r.status_code, 200, r.text[:300])
        return r.json()

    def test_no_qt(self):
        subprocess.run([sys.executable, '-c', 'import sys, src.backend.analysis_studio; '
                        'assert not any(m.startswith("PyQt5") for m in sys.modules)'],
                       cwd=Path(__file__).resolve().parents[1], check=True)

    def test_auth(self):
        r = self.client.get('/api/analysis/materials', headers={'X-OpticsLab-Token': 'bad'})
        self.assertEqual(r.status_code, 401)

    def test_models(self):
        x = np.linspace(8, -6, 401)
        t = x - 1.3
        v = lambda u: wofz((u + .3j)/(.7*np.sqrt(2))).real
        for model, y, expected in [
            ('linear', 2*x+.4, [2,.4]),
            ('gaussian', 2*np.exp(-t*t/.98)+.4, [2,1.3,.7,.4]),
            ('lorentzian', 2/(1+(t/.7)**2)+.4, [2,1.3,.7,.4]),
            ('voigt', 2*v(t)/v(0)+.4, [2,1.3,.7,.3,.4]),
            ('exp_decay', 2*np.exp(-(x+6)/2.3)+.4, [2,2.3,.4]),
            ('sine', 2*np.sin(2*np.pi*x/2.6-2.7)+.4, [2,2.6,-2.7,.4]),
        ]:
            with self.subTest(model=model):
                r = self.post('fit', model=model, x=x.tolist(), y=y.tolist())
                np.testing.assert_allclose([p['value'] for p in r['params']], expected, atol=.001)
                self.assertTrue(all(0 <= p['stderr'] < .001 for p in r['params']))
                self.assertGreater(r['r2'], .9999)
                self.assertLess(r['rmse'], 1e-5)
                np.testing.assert_allclose(np.array(r['residuals']) + r['y_fit'], y, atol=1e-10)
                self.assertTrue(r['derived'])

    def test_invalid(self):
        for path, body in [('fit', dict(model='linear', x=[1]*4, y=[2]*4)),
                           ('fit', dict(model='linear', x=list(range(5)), y=[1,2,3,4,None])),
                           ('fit', dict(model='linear', x=list(range(6)), y=[0]*5)),
                           ('compare', dict(curves=[])), ('materials/eval', dict(keys=['bad'])),
                           ('photonics', dict(mode='spectral', input_kind='energy_ev', value=0)),
                           ('abcd-cascade', dict(elements=[dict(kind='thin_lens', f_mm=0)]))]:
            with self.subTest(path=path):
                self.assertEqual(self.client.post('/api/analysis/'+path, json=body).status_code, 400)

    def test_compare(self):
        x = np.linspace(8,-8,1601)
        curves = [dict(id=str(i), label=str(i), x=x.tolist(), y=np.exp(-.5*(x-i)**2).tolist())
                  for i in range(2)]
        r = self.post('compare', curves=curves)
        a, pair = r['metrics'][0], r['pair']
        self.assertAlmostEqual(a['fwhm'], 2.35482, places=4)
        self.assertAlmostEqual(a['area'], math.sqrt(2*math.pi))
        self.assertAlmostEqual(pair['peak_shift'], 1)
        u = np.linspace(-8,8,400)
        y, z = np.exp(-u*u/2), np.exp(-(u-1)**2/2)
        self.assertAlmostEqual(pair['rms_diff'], np.linalg.norm(y-z)/20, delta=1e-5)
        self.assertAlmostEqual(pair['correlation'], np.corrcoef(y,z)[0,1], delta=1e-5)
        curves[1]['x'] = (x+20).tolist()
        self.assertFalse(self.post('compare', curves=curves)['pair']['has_overlap'])

    def materials(self, probe, *keys):
        return self.post('materials/eval', keys=keys, w_min_nm=450, w_max_nm=1800, probe_nm=probe)

    def test_glass(self):
        catalog = self.client.get('/api/analysis/materials').json()
        self.assertEqual(len(catalog), 12)
        r = self.materials(587.56, 'nbk7', 'nsf11')
        a,b = [row['probe'] for row in r['materials']]
        self.assertAlmostEqual(a['n'], 1.5168, places=4)
        self.assertAlmostEqual(a['vd'], 64.17, delta=.02)
        self.assertAlmostEqual(a['brewster_deg'], math.degrees(math.atan(a['n'])))
        d = r['doublet_pair']
        self.assertAlmostEqual(1/d['f1_mm']+1/d['f2_mm'], .01)
        self.assertAlmostEqual(1/d['f1_mm']/a['vd']+1/d['f2_mm']/b['vd'], 0)

    def test_dispersion(self):
        for w, expected in [(800,36.16),(1270,0),(1550,-27.95)]:
            row = self.materials(w, 'fused_silica')['materials'][0]
            self.assertEqual(len(row['n']),240)
            self.assertAlmostEqual(row['probe']['gvd_fs2_mm'], expected, delta=.5)
        au = self.materials(1550, 'gold')['materials'][0]['probe']
        self.assertTrue(0 < au['n'] < 1 and au['kappa'] > 9)
        self.assertGreater(au['reflectance'], .95)
        self.assertAlmostEqual(au['skin_depth_nm'],1550/(2*math.pi*au['kappa']))

    def test_spectral(self):
        for kind, value in [('frequency_thz',299792.458/532), ('wavenumber_cm1',1e7/532),
                            ('energy_ev',1239.841984332/532), ('wavelength_nm',532)]:
            r = self.post('photonics', mode='spectral', input_kind=kind, value=value)
            self.assertAlmostEqual(r['wavelength_nm'],532)
            self.assertAlmostEqual(r[kind],value)
            self.assertAlmostEqual(r['bandwidth_ghz']*r['pulse_fwhm_fs']*1e-6,.4413)

    def test_link(self):
        r = self.post('photonics', mode='gaussian_link', wavelength_nm=532, waist_mm=.5, power_mw=10)
        self.assertAlmostEqual(r['rayleigh_mm'], math.pi*.25/.000532)
        self.assertAlmostEqual(r['peak_irradiance_w_cm2'], 8/math.pi)

    def test_attenuation(self):
        for k,v in [('od',2),('transmittance_pct',1),('loss_db',20)]:
            r = self.post('photonics', mode='attenuation', input_kind=k, value=v)
            np.testing.assert_allclose([r['od'],r['transmittance_pct'],r['loss_db'],r['amplitude_ratio']], [2,1,20,.1])
        for k,v in [('power_mw',1),('power_dbm',0)]:
            r = self.post('photonics', mode='attenuation', input_kind=k, value=v)
            self.assertEqual((r['power_mw'],r['power_dbm']), (1,0))

    def test_imaging(self):
        r = self.post('abcd-cascade', elements=[dict(kind='space',d_mm=150),dict(kind='thin_lens',f_mm=100),
                                                dict(kind='space',d_mm=300)], ray=dict(y0_mm=5))
        np.testing.assert_allclose(r['matrix'],[[-2,0],[-.01,-.5]],atol=1e-12)
        self.assertAlmostEqual(r['det'],1)
        self.assertAlmostEqual(r['steps'][-1]['y_mm'],-10)

    def test_gullstrand(self):
        r = self.post('abcd-cascade', elements=[dict(kind='curved_interface',R_mm=50,n1=1,n2=1.5),
                      dict(kind='space',d_mm=6),dict(kind='curved_interface',R_mm=-50,n1=1.5,n2=1)])
        self.assertAlmostEqual(r['efl_mm'],1/(.02-4*.01**2))
        self.assertAlmostEqual(r['det'],1)

    def test_fourier_waist(self):
        r = self.post('abcd-cascade', gaussian=dict(w0_mm=.5,wavelength_nm=532), elements=[
            dict(kind='space',d_mm=100),dict(kind='thin_lens',f_mm=100),dict(kind='space',d_mm=100)])
        self.assertAlmostEqual(r['steps'][-1]['w_mm'], .000532*100/(math.pi*.5))


if __name__ == '__main__':
    unittest.main()
