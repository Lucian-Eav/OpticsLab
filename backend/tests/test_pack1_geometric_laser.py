import base64
import math
import unittest

import numpy as np
from fastapi.testclient import TestClient

from src.backend.protocol import unpack_binary_frame
from src.backend.server import create_app
from src.experiment_session import ExperimentSession
from src.experiments import THEMES


REGISTRY = {e.key: (t, e) for t in THEMES for e in t.experiments}
GROUPS = {
    '基本定律与成像': 'snell_depth fermat_path thin_lens thick_lens mirror_caustic',
    '经典像差': 'spherical_aberration coma_astigmatism field_distortion',
    '光学系统与光阑': 'stops_pupils grin_mirage tir_prisms',
    '高斯光束与横模': 'gaussian_beam gaussian_lens hermite_gauss laguerre_gauss beam_m2',
    '光学谐振腔': 'cavity_stability',
    '激光动力学': 'laser_rates qswitch_modelock',
}


def solve(key, **params):
    exp = REGISTRY[key][1]
    return exp.solve(exp.defaults() | params)


def number(result, label):
    return float(dict(result.readings)[label].split()[0].rstrip('°%'))


class GeometricOptics(unittest.TestCase):
    def test_snell_and_critical_angle(self):
        critical = math.degrees(math.asin(1 / 1.5))
        for angle in (25, critical - .01):
            r = solve('snell_depth', n1=1.5, n2=1, angle=angle)
            self.assertAlmostEqual(number(r, '临界角'), critical, delta=.0005)
            self.assertAlmostEqual(math.sin(math.radians(number(r, '折射角'))),
                                   1.5 * math.sin(math.radians(angle)), delta=1e-5)
        r = solve('snell_depth', n1=1.5, n2=1, angle=critical + .01)
        self.assertEqual(dict(r.readings)['折射角'], '全反射')

    def test_fermat_stationary_minimum(self):
        r = solve('fermat_path', n1=1.2, n2=1.7, xB=60)
        x = r.trace.marks[0][1]
        def lengths(hit):
            return np.hypot(hit + 50, 50), np.hypot(60 - hit, 50)
        left, right = lengths(x)
        self.assertLess(abs(1.2*(x+50)/left - 1.7*(60-x)/right), 1e-6)
        for offset in (-20, -.1, .1, 20):
            a, b = lengths(x + offset)
            self.assertLess(1.2*left + 1.7*right, 1.2*a + 1.7*b)

    def test_thin_lens_signed_conjugates(self):
        for mode, f in enumerate((60, -60)):
            r = solve('thin_lens', mode=mode, f_abs=60, s=120)
            image = number(r, '像距')
            self.assertAlmostEqual(1/120 + 1/image, 1/f)
            self.assertAlmostEqual((120-f)*(image-f)/f**2, 1)
            self.assertEqual(number(r, '牛顿积 / f²'), 1)

    def test_thick_lens_gullstrand(self):
        r = solve('thick_lens', r1=80, r2_abs=100, n=1.5, d=24, shape=0)
        front, rear = .5/80, .5/100
        self.assertAlmostEqual(number(r, '有效焦距'), 1/(front+rear-16*front*rear), delta=.00005)
        self.assertAlmostEqual(number(r, 'det M'), 1, delta=1e-9)

    def test_mirror_paraxial_and_marginal_focus(self):
        r = solve('mirror_caustic', R=100, ap=40, angle=0)
        self.assertEqual(number(r, '近轴焦距'), 50)
        self.assertLess(number(r, '正边缘交轴'), 50)
        h = r.trace.x
        np.testing.assert_allclose(r.trace.curves[0][1], 100 - 50/np.sqrt(1-(h/100)**2))

    def test_plane_first_hyperboloid_removes_spherical_aberration(self):
        def aberration(k):
            r = solve('spherical_aberration', n=1.5, orient=1, conic=k)
            return max(abs(r.trace.curves[0][1]))
        sphere = aberration(0)
        self.assertGreater(sphere, 1)
        self.assertLess(aberration(-1.5**2), sphere * 1e-5)

    def test_off_axis_astigmatic_foci(self):
        r = solve('coma_astigmatism', field=12)
        foci = [r.trace.x[np.argmin(width)] for _, width in r.trace.curves]
        self.assertGreater(abs(foci[0]-foci[1]), .5)
        np.testing.assert_allclose(foci, [number(r, '子午焦移'), number(r, '弧矢焦移')], atol=.1)

    def test_front_and_rear_stop_distortion(self):
        for z, sign in [(-30, -1), (40, 1)]:
            r = solve('field_distortion', stop_z=z)
            self.assertGreater(sign * r.trace.curves[0][1][-1], 0)

    def test_pupil_conjugates_and_vignetting(self):
        r = solve('stops_pupils', stop_z=140, stop_r=10, lens_r=30)
        readings = dict(r.readings)
        self.assertEqual(readings['入瞳位置 / 直径'], '180.000 / 40.000 mm')
        self.assertEqual(readings['出瞳位置 / 直径'], '140.000 / 20.000 mm')
        eta = r.trace.curves[0][1]
        self.assertEqual(eta[0], 1)
        self.assertLess(eta[-1], .8)
        self.assertTrue(np.all(np.diff(eta) <= 1e-12))

    def test_grin_pitch_and_mirage_bending(self):
        r = solve('grin_mirage', grad=.8, angle=0, y0=4)
        pitch = 2*np.pi/(.035*.8)
        self.assertAlmostEqual(number(r, '节距'), pitch, delta=.00005)
        np.testing.assert_allclose(np.interp([0, pitch/2, pitch], r.trace.x, r.trace.curves[0][1]),
                                   [4, -4, 4], atol=1e-6)
        for mode, sign in [(1, 1), (2, -1)]:
            heights = solve('grin_mirage', mode=mode, angle=0).trace.curves[0][1]
            self.assertGreater(sign*(heights[-1]-heights[0]), 0)

    def test_prism_design_paths(self):
        for angle in (-17, 23):
            r = solve('tir_prisms', prism=0, rot=angle)
            self.assertEqual(number(r, '相对零滚转的像转角'), 2*angle)
        for prism, deviation in [(1, 90), (2, 180)]:
            for angle in (-1, 0, 1):
                r = solve('tir_prisms', prism=prism, rot=angle)
                self.assertEqual(number(r, '总偏向角'), deviation)


class GaussianOptics(unittest.TestCase):
    def test_rayleigh_plane(self):
        zr = np.pi*.2**2/.000532
        r = solve('gaussian_beam', w=532, w0=.2, z=zr)
        np.testing.assert_allclose([number(r, k) for k in ('瑞利长度', '光斑半径', '波前曲率半径', '古依相移')],
                                   [zr, np.sqrt(2)*.2, 2*zr, 45], rtol=5e-4)

    def test_lens_waist_at_and_away_from_focal_plane(self):
        f, waist = 80, .2
        zr = np.pi*waist**2/.000532
        for s in (80, 180):
            r = solve('gaussian_lens', f=f, s=s, w0=waist, w=532)
            d = (s-f)**2 + zr**2
            np.testing.assert_allclose([number(r, '出射束腰位置'), number(r, '出射束腰半径')],
                                       [f+(s-f)*f*f/d, waist*f/np.sqrt(d)], rtol=5e-5)
            if s == f:
                self.assertIn('无穷远', dict(r.readings)['几何共轭像距'])

    def test_hermite_modes(self):
        r = solve('hermite_gauss', m=3, n=2)
        self.assertEqual(dict(r.readings)['M²x / M²y'], '7 / 5')
        image = r.panels[0].data
        self.assertGreater(image.max(), 0)
        np.testing.assert_allclose(image[:, image.shape[1]//2], 0, atol=1e-20)

    def test_laguerre_ring_and_winding(self):
        for ell in (-3, 2):
            r = solve('laguerre_gauss', p=0, l=ell, w0=.5, view=0)
            intensity, phase = (p.data for p in r.panels)
            c = len(phase)//2
            self.assertEqual(intensity[c, c], 0)
            peak = r.trace.x[np.argmax(r.trace.curves[0][1])]
            self.assertAlmostEqual(peak, .5*np.sqrt(abs(ell)/2), delta=.0025)
            theta = np.linspace(0, 2*np.pi, 257)
            rows = c + np.rint(64*np.sin(theta)).astype(int)
            cols = c + np.rint(64*np.cos(theta)).astype(int)
            winding = np.unwrap(phase[rows, cols])
            self.assertAlmostEqual(winding[-1]-winding[0], 2*np.pi*ell)

    def test_noiseless_m2_fit(self):
        for quality in (1, 2.7, 5):
            r = solve('beam_m2', noise=0, m2=quality)
            self.assertAlmostEqual(number(r, 'ISO 拟合 M²'), quality, delta=.01*quality)

    def test_cavity_stability_regions(self):
        for curvature, product, state in [(3, .16, '稳腔'), (5, 0, '临界'), (8, -.24, '非稳腔')]:
            r = solve('cavity_stability', L=200, inv_r1=3, inv_r2=curvature)
            self.assertAlmostEqual(number(r, '乘积 g₁g₂'), product)
            self.assertEqual(dict(r.readings)['腔型判定'], state)
            if state == '稳腔':
                self.assertTrue(0 < number(r, '腔内束腰') < np.inf)

    def test_pump_threshold_steady_state(self):
        for pump in (.6, 2.4):
            r = solve('laser_rates', pump=pump, tau_f=5, tau_c=20)
            photons, inversion = (arr[-1] for _, arr in r.trace.curves)
            self.assertAlmostEqual(photons, max(0, pump-1), delta=1e-5)
            self.assertAlmostEqual(inversion, min(1, pump), delta=1e-5)

    def test_q_switch_and_coherent_mode_lock_peaks(self):
        r = solve('qswitch_modelock', mode=0, r=3)
        self.assertAlmostEqual(max(r.trace.curves[0][1]), 2-math.log(3), delta=5e-5)
        r = solve('qswitch_modelock', mode=1, N_modes=13, phase_jitter=0)
        self.assertAlmostEqual(max(r.trace.curves[0][1]), 13**2)


class PackWebIntegration(unittest.TestCase):
    def test_pack_catalog_lessons_and_binary_benches(self):
        with TestClient(create_app('pack1'), headers={'X-OpticsLab-Token': 'pack1'}) as client, \
                client.websocket_connect('/ws/session?token=pack1') as ws:
            entries = {e['key']: e for e in client.get('/api/catalog').json()['experiments']}
            ref = ExperimentSession()
            seq = 0
            for group, keys in GROUPS.items():
                for key in keys.split():
                    with self.subTest(key=key):
                        self.assertIn(key, entries)
                        entry = entries[key]
                        self.assertEqual(entry['sub_category'], group)
                        self.assertTrue(entry['presets'])
                        theme, exp = REGISTRY[key]
                        hints = {k['key']: k['hint'].strip() for k in entry['knobs']}
                        self.assertCountEqual(hints, [k.key for k in exp.knobs])
                        self.assertTrue(all(hints.values()))
                        ref.select(theme, exp)
                        ref.solve()
                        seq += 1
                        ws.send_json(dict(type='select', key=key, seq=seq))
                        frame, blobs = unpack_binary_frame(ws.receive_bytes())
                        self.assertEqual((frame['key'], frame['seq']), (key, seq))
                        self.assertTrue(blobs)
                        self.assertEqual(frame['readings'], list(map(list, ref.result.readings)))
                        scene = frame['bench3d']
                        self.assertTrue(scene['meshes'] and scene['screens'])
                        self.assertTrue(scene['paths'] or scene['beams'])
                        for mesh in scene['meshes']:
                            xyz = np.array(mesh['positions']).reshape(-1, 3, 3)
                            self.assertTrue(len(xyz) and np.isfinite(xyz).all())
                        for path in scene['paths']:
                            points = np.asarray(path['points'])
                            self.assertEqual(points.shape[1], 3)
                            self.assertTrue(len(points) >= 2 and np.isfinite(points).all())
                        for screen in scene['screens']:
                            png = base64.b64decode(screen['data_url'].split(',', 1)[1], validate=True)
                            self.assertTrue(png.startswith(b'\x89PNG\r\n\x1a\n'))
                        response = client.get('/api/lessons/' + key)
                        response.raise_for_status()
                        lesson = response.json()
                        self.assertTrue(all(lesson[k].strip() for k in ('lead', 'mechanism', 'takeaway')))
                        self.assertTrue(lesson['formulas'])
                        for equation, explanation in lesson['formulas']:
                            self.assertTrue(equation.strip() and explanation.strip())
