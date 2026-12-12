import unittest
from contextlib import ExitStack
from unittest.mock import patch

import numpy as np
from fastapi.testclient import TestClient

from src.backend.protocol import unpack_binary_frame
from src.backend.server import create_app
from src.experiment_session import ExperimentSession
from src.experiments import THEMES
from src.experiments.propagation_studio import default_paint_mask
from src.views.camera import expose


class WebClosureTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.client = stack.enter_context(TestClient(create_app('w1'), headers={'X-OpticsLab-Token': 'w1'}))
        self.ws = stack.enter_context(self.client.websocket_connect('/ws/session?token=w1'))
        self.ref = ExperimentSession()
        self.catalog = {e.key: (t, e) for t in THEMES for e in t.experiments}
        self.seq = 0

    def frame(self, kind, *, next_view=None, invalidated=(), **fields):
        s = self.ref
        if kind != 'exposure':
            s.solve()
        self.seq += 1
        self.ws.send_json(dict(type=kind, seq=self.seq, **fields))
        header, blobs = unpack_binary_frame(self.ws.receive_bytes())
        self.assertEqual(header['seq'], self.seq)
        self.assertEqual(header['revision'], s.revision)
        self.assertEqual(header['key'], s.current.key)
        self.assertEqual(header['params'], s.params)
        self.assertEqual(header['next_view'], next_view)
        self.assertEqual(header['invalidated'], list(invalidated))
        self.assertEqual(header['ring_count'], len(s.ring_records))
        self.assertEqual(header['hologram_slots'], sorted(s.holograms))
        self.assertIs(header['white_scan_ready'], s.white_scan is not None)
        status = s.acquisition_status()
        self.assertEqual(header['acquisition_status'], list(status) if status else None)
        self.assertEqual(header['polar_feedback'], s.polar_feedback())
        self.assertTrue(header['readings'])
        self.assertEqual(header['readings'], list(map(list, s.result.readings)))

        def compare(blob, expected):
            values = np.frombuffer(blobs[blob], '<f4').reshape(np.shape(expected))
            np.testing.assert_allclose(values, expected, rtol=1e-5, atol=1e-5, err_msg=blob)

        trace = header['trace']
        compare(trace['x_blob'], s.result.trace.x)
        for curve, (name, y) in zip(trace['curves'], s.result.trace.curves, strict=True):
            self.assertEqual(curve['name'], name)
            compare(curve['blob'], y)
        for panel, expected in zip(header['panels'], s.result.panels, strict=True):
            self.assertEqual(panel['palette'], expected.palette)
            self.assertEqual(tuple(panel['shape']), expected.data.shape)
            compare(panel['blob'], expected.data)
        return header

    def select(self, key):
        self.ref.select(*self.catalog[key])
        return self.frame('select', key=key)

    def adjust(self, key, value):
        outcome = self.ref.adjust(key, value)
        return self.frame('adjust', key=key, value=value, next_view=outcome.next_view,
                          invalidated=outcome.invalidated)

    def polar(self, action):
        self.ref.record_polar_action(action)
        return self.frame('action', action='polar', polar_action=action)['acquisition_status'][1]

    def test_full_catalog_binary_and_lessons(self):
        cat = self.client.get('/api/catalog').json()
        keys = [e['key'] for e in cat['experiments'] + cat['archived_experiments']]
        self.assertCountEqual(keys, list(self.catalog))
        self.assertEqual(len(keys), 104)
        self.assertEqual(len(set(keys)), 104)
        for key in keys:
            with self.subTest(key=key):
                scene = self.select(key)['bench3d']
                if key == 'rect_cavity':
                    self.assertEqual(len(scene['paths']), 12)
                else:
                    self.assertTrue(scene['meshes'])
                self.assertTrue(all(m['positions'] for m in scene['meshes']))
                lesson = self.client.get('/api/lessons/' + key)
                self.assertEqual(lesson.status_code, 200)
                self.assertTrue(lesson.json()['lead'])
                self.assertTrue(lesson.json()['formulas'])

    def test_acquisitions(self):
        s = self.ref
        self.select('wedge')
        self.adjust('mode', 2)
        s.record_ring()
        self.assertEqual(self.frame('action', action='record_ring')['ring_count'], 1)
        self.assertEqual(self.adjust('w', s.params['w'] + 1)['ring_count'], 0)

        self.select('aperturefield')
        mask = [[-1, .25, 2], [1, 0, 0]]
        freehand = next(k for k in s.current.knobs if k.key == 'shape').choices.index('自由绘制')
        s.set_painted_mask(np.clip(mask, 0., 1.))
        s.adjust('shape', freehand)
        h = self.frame('action', action='set_painted_mask', mask=mask)
        self.assertIn('已载入', h['acquisition_status'][1])

        self.select('hologram')
        s.record_hologram(expose)
        self.frame('action', action='record_hologram')
        h = self.adjust('stage', 1)
        self.assertEqual((h['next_view'], h['hologram_slots']), ('analysis', [0]))
        self.assertEqual(self.adjust('stage', 2)['next_view'], 'camera')

        self.select('whitescan')
        s.acquire_white_scan()
        h = self.frame('action', action='acquire_white_scan')
        self.assertTrue(h['white_scan_ready'])
        self.assertIn('height', [p['palette'] for p in h['panels']])
        self.adjust('z', s.params['z'] + .1)
        h = self.adjust('sample', 1)
        self.assertFalse(h['white_scan_ready'])
        self.assertEqual(h['invalidated'], ['white_scan'])

        self.select('polarimeter')
        self.adjust('setting', 1)
        self.assertIn('1/6', self.polar('record'))
        self.assertIn('0/6', self.adjust('sample', (s.params['sample'] + 1) % 3)['acquisition_status'][1])

        self.select('compensator')
        self.adjust('mode', 1)
        self.adjust('position', .60)
        self.assertIn('空架 +0.60', self.polar('null'))
        self.assertIn('未记录', self.adjust('w', s.params['w'] + 1)['acquisition_status'][1])

        self.select('rotation')
        self.adjust('analyzer', 92.4)
        self.assertIn('已记录 1 组', self.polar('null'))
        self.assertIn('尚未记录', self.adjust('length', s.params['length'] - .1)['acquisition_status'][1])

        self.select('lcdpixel')
        self.polar('sweep')
        self.polar('record')
        self.adjust('pattern', 1)
        status = self.polar('write')
        self.assertEqual(status, '扫描曲线 1 条 · 单点 1 处 · 写入像素 1 个')
        self.select('aperturefield')
        self.assertEqual(self.select('lcdpixel')['acquisition_status'][1], status)

    def test_rest_mask_initialization_and_flat_upload(self):
        default = self.client.get('/api/aperture/default-mask').json()
        np.testing.assert_array_equal(np.array(default['mask']).reshape(default['shape']), default_paint_mask())
        selected = self.client.post('/api/session/select', json={'key': 'aperturefield'}).json()
        url = '/api/session/action'
        body = dict(action='set_painted_mask', mask=[0, .3, 1, 0], shape=[2, 2], select_freehand=False)
        self.assertEqual(self.client.post(url, json=dict(body, shape=[2, 3])).status_code, 422)
        snapshot = self.client.post(url, json=body).json()
        self.assertEqual(snapshot['params'], selected['params'])
        self.assertIn('已载入', snapshot['acquisition_status'][1])

    def test_fine_adjustments_and_exposure(self):
        self.select('double')
        h = self.adjust('d', .2425)
        self.assertEqual(h['params']['d'], .2425)
        with patch.object(ExperimentSession, 'solve', side_effect=AssertionError('exposure called solve')):
            exposed = self.frame('exposure', ev=1., noise=False)
        self.assertEqual(exposed['revision'], h['revision'])
        self.select('fdtd')
        for value in (1, 1.125):
            self.assertEqual(self.adjust('time', value)['params']['time'], value)
