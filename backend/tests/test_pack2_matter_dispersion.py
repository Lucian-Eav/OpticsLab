import unittest
import base64
import re
import numpy as np
from fastapi.testclient import TestClient

from src.catalog_index import CATALOG, ACTIVE_COUNT, domain_counts
from src.experiment_session import ExperimentSession
from src.experiments import THEMES
from src.experiments.dispersion_pack2 import abbe
from src.lessons import LESSONS
from src.param_hints import hint_for
from src.views.bench_scenes import scene_for
from src.backend.server import create_app, REGISTRY
from src.backend.protocol import unpack_binary_frame

PACK2 = ('beer_lambert','drude_metal','rabi_saturation','mie_scattering','blackbody_planck','photoelectric','spr_kretschmann','shg_phase_match','prism_sellmeier','achromatic_doublet','fts_spectrometer','voigt_broadening')


def solve(key, **values):
    for theme in THEMES:
        for exp in theme.experiments:
            if exp.key == key:
                return exp.solve(exp.defaults() | values)
    raise KeyError(key)


class Pack2Physics(unittest.TestCase):
    def test_catalog_and_physics(self):
        self.assertEqual(ACTIVE_COUNT, 99)
        self.assertEqual(len(CATALOG), 104)
        self.assertEqual(domain_counts(THEMES), (12, 17, 12, 11, 12, 12, 11, 12))
        r = solve('beer_lambert', c1=1.8, c2=1.2, stray=0)
        recovered = [float(x) for x in dict(r.readings)['双波长反演 c1 / c2'].replace(' mmol/L','').split(' / ')]
        np.testing.assert_allclose(recovered, [1.8, 1.2], atol=5e-5)
        clean = solve('beer_lambert', c1=4.2, c2=3.8, stray=0)
        dirty = solve('beer_lambert', c1=4.2, c2=3.8, stray=5)
        peak = clean.trace.curves[0][1].argmax()
        absorbance = clean.trace.curves[0][1][peak]
        self.assertGreater(absorbance, 7)
        self.assertAlmostEqual(dirty.trace.curves[0][1][peak], -np.log10(.05 + .95*10**(-absorbance)))
        self.assertGreater(float(dict(solve('drude_metal', metal=3, wp=9, energy=2.5).readings)['法向反射率 R']), .85)
        self.assertLess(float(dict(solve('drude_metal', metal=3, wp=9, energy=11).readings)['法向反射率 R']), .2)
        for temp in (3000, 6000):
            peak_nm = float(dict(solve('blackbody_planck', T=temp).readings)['峰值波长 λmax'].split()[0])
            self.assertAlmostEqual(peak_nm, 2.897771955e6/temp, delta=.0005)
        self.assertAlmostEqual(float(dict(solve('photoelectric', cathode=0, w=365).readings)['遏止电压 Vs'].split()[0]), 1239.841984/365-2.14, places=5)
        self.assertGreater(float(dict(solve('mie_scattering', radius=.8).readings)['不对称因子 g']), .5)
        self.assertAlmostEqual(float(dict(solve('shg_phase_match', dk=0, L=10).readings)['相位匹配因子 sinc²']), 1, places=12)
        self.assertAlmostEqual(solve('photoelectric', w=700).trace.curves[0][1].max(), 0)

    def test_shg_first_null_and_signed_qpm_recovery(self):
        def output(**params):
            return solve('shg_phase_match', L=4, **params).trace.curves[0][1][-1]

        peak = output(dk=0)
        self.assertGreater(peak, output(dk=np.pi/4))
        for dk in (-np.pi/2, np.pi/2):
            self.assertLess(output(dk=dk), 1e-20)
            self.assertAlmostEqual(output(dk=dk, qpm=1, period=2*np.pi/abs(dk)), peak)

    def test_rabi_mie_planck_photoelectric_and_spr_invariants(self):
        rb = solve('rabi_saturation', rabi=2, detune=0)
        reads = dict(rb.readings)
        saturation = 2 * 2**2
        self.assertAlmostEqual(float(reads['稳态布居 ρee_ss']), (saturation/2)/(1+saturation), places=6)
        self.assertAlmostEqual(float(reads['功率展宽 Γpb/Γ']), np.sqrt(1+saturation), places=6)
        small = solve('mie_scattering', radius=.02, w=532, n_rel=1.333)
        x = 2*np.pi*.02*1000/532
        m = 1.333
        rayleigh = 8/3*x**4*abs((m*m-1)/(m*m+2))**2
        qsca = float(dict(small.readings)['散射效率 Qsca'])
        self.assertAlmostEqual(qsca/rayleigh, 1, delta=.03)
        self.assertLess(abs(float(dict(small.readings)['不对称因子 g'])), .03)
        temperatures = [float(dict(solve('blackbody_planck', T=t).readings)['总辐出度 σT⁴'].split()[0]) for t in (3000,6000)]
        self.assertAlmostEqual(temperatures[1]/temperatures[0], 16, delta=.01)
        photo = solve('photoelectric', cathode=0, w=365)
        shifted = solve('photoelectric', cathode=0, w=365, intensity=2.5)
        self.assertEqual(dict(photo.readings)['遏止电压 Vs'], dict(shifted.readings)['遏止电压 Vs'])
        trace = solve('spr_kretschmann', n_sample=1.333).trace
        rp, rs = [y for _, y in trace.curves]
        dip = np.argmin(rp)
        base_dip = trace.x[dip]
        self.assertGreater(base_dip, np.degrees(np.arcsin(1.333/1.72)))
        self.assertLess(rp[dip], .25)
        self.assertGreater(rs[dip], .85)
        high_dip = float(dict(solve('spr_kretschmann', n_sample=1.40).readings)['共振角 θSPR'].rstrip('°'))
        self.assertGreater(high_dip, base_dip)

    def test_dispersion_doublet_fts_and_voigt_limits(self):
        dispersions = {e.key:e for t in THEMES for e in t.experiments}
        prism = dispersions['prism_sellmeier']
        nd = 1.5168
        apex = np.deg2rad(prism.defaults()['apex'])
        expected = np.rad2deg(2*np.arcsin(nd*np.sin(apex/2))-apex)
        self.assertAlmostEqual(float(dict(prism.solve(prism.defaults()).readings)['最小偏向角 δmin'].split()[0]), expected, delta=.003)
        doublet = dispersions['achromatic_doublet']
        d = doublet.solve(doublet.defaults())
        self.assertLess(abs(float(dict(d.readings)['F–C 纵向色差'].split()[0])), 1e-4)
        singlet = doublet.solve(doublet.defaults() | {'mode':1})
        self.assertGreater(abs(float(dict(singlet.readings)['F–C 纵向色差'].split()[0])), 0.1)
        for opd, peaks in ((1.2, [589., 589.6]), (.2, [589.3])):
            result = solve('fts_spectrometer', source=0, opd_max=opd, apod=1)
            spectrum = result.trace.curves[0][1]
            mid = spectrum[1:-1]
            maxima = (mid > spectrum[:-2]) & (mid > spectrum[2:]) & (mid > .3)
            np.testing.assert_allclose(result.trace.x[1:-1][maxima], peaks, atol=.1)
            self.assertEqual(dict(result.readings)['钠双线分辨状态'], '已分辨' if len(peaks)==2 else '未分辨')
        voigt = dispersions['voigt_broadening']
        low = voigt.solve(voigt.defaults() | {'temp':3000,'pressure':.1})
        high = voigt.solve(voigt.defaults() | {'temp':50,'pressure':200})
        for result in (low,high):
            area = np.trapezoid(result.trace.curves[0][1], result.trace.x)
            self.assertAlmostEqual(area, 1, delta=.04)
        self.assertLess(np.max(abs(low.trace.curves[0][1]-low.trace.curves[1][1])), .02)
        self.assertLess(np.max(abs(high.trace.curves[0][1]-high.trace.curves[2][1])), .02)

    def test_sellmeier_and_closure(self):
        nd, vd = abbe('N-BK7 冕牌玻璃')
        self.assertAlmostEqual(nd, 1.5168, places=3)
        self.assertAlmostEqual(vd, 64.17, delta=.2)
        self.assertEqual(set(PACK2), set(CATALOG) & set(PACK2))
        entries = {e.key:e for t in THEMES for e in t.experiments}
        for key in PACK2:
            with self.subTest(key=key):
                exp = entries[key]
                result = exp.solve(exp.defaults())
                scene = scene_for(key, exp.defaults(), result)
                self.assertTrue(scene['parts'])
                self.assertTrue(all(np.asarray(p.get('texture', np.zeros((1,)))).ndim in (1, 2, 3) for p in scene['parts']))
                self.assertIn(key, LESSONS)
                for knob in exp.knobs:
                    self.assertGreaterEqual(len(hint_for(key, knob).strip()), 12)

    def test_binary_backend_payload_lesson_hints_and_native_benches(self):
        token = 'pack2-closure'
        with TestClient(create_app(token), headers={'X-OpticsLab-Token': token}) as client, \
                client.websocket_connect(f'/ws/session?token={token}') as ws:
            seq = 0
            for key in PACK2:
                with self.subTest(key=key):
                    theme, exp = REGISTRY[key]
                    reference = ExperimentSession()
                    reference.select(theme, exp)
                    reference.solve()
                    seq += 1
                    ws.send_json({'type':'select','key':key,'seq':seq})
                    frame, blobs = unpack_binary_frame(ws.receive_bytes())
                    self.assertEqual((frame['key'],frame['seq']),(key,seq))
                    self.assertTrue(blobs)
                    self.assertEqual(frame['readings'], list(map(list,reference.result.readings)))
                    bench = frame['bench3d']
                    self.assertTrue(bench['meshes'] and bench['screens'])
                    for mesh in bench['meshes']:
                        triangles = np.asarray(mesh['positions']).reshape(-1, 3, 3)
                        self.assertTrue(len(triangles) and np.isfinite(triangles).all())
                    for screen in bench['screens']:
                        raw = base64.b64decode(screen['data_url'].split(',',1)[1], validate=True)
                        self.assertTrue(raw.startswith(b'\x89PNG\r\n\x1a\n'))
                    lesson = client.get(f'/api/lessons/{key}')
                    lesson.raise_for_status()
                    self.assertTrue(lesson.json()['formulas'])
                    entry = next(e for e in client.get('/api/catalog').json()['experiments'] if e['key']==key)
                    self.assertTrue(all(len(re.findall(r'[\u3400-\u9fff]', knob['hint'])) >= 12 for knob in entry['knobs']))

