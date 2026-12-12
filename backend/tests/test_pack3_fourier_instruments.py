import base64
import re
import unittest

import numpy as np
from fastapi.testclient import TestClient

from src.backend.protocol import unpack_binary_frame
from src.backend.server import REGISTRY, create_app
from src.experiment_session import ExperimentSession


PACK3 = ('fourier_props', 'speckle_polygon', 'zernike_psf', 'phase_contrast',
         'gs_cgh', 'optical_correlator', 'poincare_mueller', 'psi_unwrap',
         'step_fiber', 'telescope_microscope', 'shack_hartmann', 'oct_tomography')


def solve(key, **params):
    exp = REGISTRY[key][1]
    return exp.solve(exp.defaults() | params)


def number(result, label):
    return float(dict(result.readings)[label].split()[0])


class Pack3Physics(unittest.TestCase):
    def test_parseval_and_gaussian_scaling(self):
        widths = []
        for scale in (.7, 1.4):
            result = solve('fourier_props', shape=2, rot=0, scale=scale, shift=.3)
            self.assertEqual(number(result, 'Parseval 能量比'), 1)
            power = result.trace.curves[0][1] ** 2
            widths.append(np.sqrt(np.average(result.trace.x ** 2, weights=power)))
        self.assertAlmostEqual(widths[0] / widths[1], 2, delta=.01)

    def test_speckle_and_spikes(self):
        for n, spikes in ((5, 10), (6, 6)):
            self.assertEqual(number(solve('speckle_polygon', sides=n), '衍射星芒数'), spikes)
        c = number(solve('speckle_polygon', mode=1, rough=2), '散斑对比度 C')
        self.assertAlmostEqual(c, 1, delta=.25)

    def test_strehl(self):
        label = '斯特列尔比 Strehl'
        self.assertEqual(number(solve('zernike_psf', astig=0, coma=0), label), 1)
        self.assertLess(number(solve('zernike_psf', astig=.4, coma=0), label), .8)

    def test_phase_contrast(self):
        bright, positive, negative = [number(solve('phase_contrast', method=m, phi_obj=.6),
                                             'Michelson 对比度') for m in range(3)]
        self.assertLess(bright, .05)
        self.assertGreater(min(positive, negative), .3)

    def test_gs_convergence(self):
        first, last = [number(solve('gs_cgh', iters=n), '重建振幅相关系数') for n in (1, 20)]
        self.assertGreater(last, first)

    def test_horizontal_correlation(self):
        for shift, x in ((-.5, 28), (.5, 48)):
            cmf, pof = [solve('optical_correlator', shift_x=shift, filter_type=f, noise=0)
                        for f in (0, 1)]
            for result in (cmf, pof):
                self.assertEqual(dict(result.readings)['检出峰位'], f'({x},64)')
                self.assertEqual(np.argmax(result.trace.curves[0][1]), x)
                self.assertEqual(number(result, '定位误差'), 0)
            self.assertGreater(number(pof, '峰旁瓣比 PSR'), number(cmf, '峰旁瓣比 PSR'))

    def test_mueller(self):
        plate = solve('poincare_mueller', elem=0, angle=37, param=120)
        self.assertEqual(number(plate, '出射偏振度 DoP'), 1)
        self.assertEqual(number(plate, '功率透过率'), 1)
        for angle in (0, 30, 60, 90):
            pol = solve('poincare_mueller', elem=1, angle=angle)
            self.assertAlmostEqual(number(pol, '功率透过率'), np.cos(np.deg2rad(angle))**2)
        dep = solve('poincare_mueller', elem=3, dop_in=.8, param=90)
        self.assertAlmostEqual(number(dep, '出射偏振度 DoP'), .6)

    def test_phase_step_error(self):
        ideal, ripple = [number(solve('psi_unwrap', step_err=e), '重建 RMS 误差') for e in (0, 3)]
        self.assertLess(ideal, 1e-4)
        self.assertGreater(ripple, .01)

    def test_fiber_cutoff(self):
        fundamental = solve('step_fiber', radius=4.5, w=1550, n1=1.468, delta=.35)
        n2 = 1.468 * .9965
        self.assertTrue(n2 < number(fundamental, '模式有效折射率') < 1.468)
        vc = 2*np.pi*4500*np.sqrt(1.468**2 - n2**2) / number(fundamental, '单模截止波长')
        self.assertAlmostEqual(vc, 2.4048256, delta=1e-7)
        higher = solve('step_fiber', mode_sel=1)
        self.assertLess(number(higher, '归一化频率 V'), vc)
        self.assertIn('截止', dict(higher.readings)['模式有效折射率'])

    def test_visual_magnification(self):
        # Microscope mode uses a 16 mm objective at the 160 setting.
        for inst, expected in enumerate((-160/20, 160/20, -180/16*250/20)):
            r = solve('telescope_microscope', inst=inst, fo=160, fe=20, tube=180)
            self.assertAlmostEqual(number(r, '视觉/角放大率 M'), expected)

    def test_centroid_reconstruction(self):
        r = solve('shack_hartmann', coma=-.3, astig=.6, defocus=.7)
        self.assertGreater(number(r, '最大光斑质心偏移'), 0)
        self.assertLess(number(r, '波前重建残差'), .05)
        np.testing.assert_allclose(r.trace.curves[0][1], r.trace.curves[1][1], atol=.05)

    def test_oct_resolution(self):
        widths = [number(solve('oct_tomography', w0=840, bw=b), '空气轴向分辨率') for b in (40, 80)]
        self.assertAlmostEqual(widths[0], 2*np.log(2)/np.pi * 840**2/40/1000)
        self.assertAlmostEqual(widths[0]/widths[1], 2)

    def test_binary_benches_and_lessons(self):
        token = 'pack3-closure'
        with TestClient(create_app(token), headers={'X-OpticsLab-Token': token}) as client, \
                client.websocket_connect(f'/ws/session?token={token}') as ws:
            entries = {e['key']: e for e in client.get('/api/catalog').json()['experiments']}
            for seq, key in enumerate(PACK3, 1):
                with self.subTest(key=key):
                    self.assertIn(key, entries)
                    session = ExperimentSession()
                    session.select(*REGISTRY[key])
                    session.solve()
                    ws.send_json({'type': 'select', 'key': key, 'seq': seq})
                    frame, blobs = unpack_binary_frame(ws.receive_bytes())
                    self.assertEqual((frame['key'], frame['seq']), (key, seq))
                    self.assertTrue(blobs)
                    self.assertEqual(frame['readings'], list(map(list, session.result.readings)))
                    bench = frame['bench3d']
                    self.assertTrue(bench['meshes'] and bench['screens'])
                    for mesh in bench['meshes']:
                        triangles = np.asarray(mesh['positions']).reshape(-1, 3, 3)
                        self.assertTrue(len(triangles) and np.isfinite(triangles).all())
                    for screen in bench['screens']:
                        data = base64.b64decode(screen['data_url'].split(',', 1)[1], validate=True)
                        self.assertTrue(data.startswith(b'\x89PNG\r\n\x1a\n'))
                    lesson = client.get(f'/api/lessons/{key}')
                    lesson.raise_for_status()
                    self.assertTrue(lesson.json()['formulas'])
                    self.assertEqual(len(entries[key]['knobs']), len(REGISTRY[key][1].knobs))
                    for knob in entries[key]['knobs']:
                        self.assertGreaterEqual(len(re.findall(r'[\u3400-\u9fff]', knob['hint'])), 12)
