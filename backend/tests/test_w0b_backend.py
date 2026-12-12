import struct
import unittest
from unittest.mock import patch

import numpy as np
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from src.backend.protocol import pack_binary_frame, unpack_binary_frame
from src.backend.server import REGISTRY, create_app
from src.experiment_session import ExperimentSession
from src.lessons import LESSONS


class ProtocolTests(unittest.TestCase):
    def test_aligned_views(self):
        data = np.array([0.25, -19.5, 42], dtype='<f4')
        for n in range(4):
            raw = pack_binary_frame({'label': '测' + 'X' * n}, [('odd', b'abc'), ('y', data.tobytes())])
            header, blobs = unpack_binary_frame(raw)
            body = (struct.unpack_from('<I', raw)[0] + 7) & ~3
            offset, size = header['_blobs']['y']
            self.assertEqual((offset, size), (4, data.nbytes))
            np.testing.assert_array_equal(np.frombuffer(raw, '<f4', data.size, body + offset), data)
            self.assertEqual(blobs, {'odd': b'abc', 'y': data.tobytes()})
            with self.assertRaises(ValueError):
                unpack_binary_frame(raw[:-1])


class BackendTests(unittest.TestCase):
    def setUp(self):
        self.client = self.enterContext(TestClient(create_app('lab'))) if hasattr(self, 'enterContext') else TestClient(create_app('lab'))

    def test_access_catalog_and_assets(self):
        c = self.client
        health = c.get('/api/health').json()
        self.assertEqual((health['experiments'], health['total_experiments']), (99, 104))
        for suffix in ('', '?token=bad'):
            self.assertEqual(c.get('/api/catalog' + suffix).status_code, 401)
            with self.assertRaises(WebSocketDisconnect) as rejected:
                with c.websocket_connect('/ws/session' + suffix) as ws:
                    ws.receive_json()
            self.assertEqual(rejected.exception.code, 4401)
        cat = c.get('/api/catalog', headers={'X-OpticsLab-Token': 'lab'}).json()
        self.assertEqual(len(cat['domains']), 8)
        self.assertEqual(len(cat['experiments']), 99)
        knobs = [k for e in cat['experiments'] for k in e['knobs']]
        self.assertEqual(len(knobs), 596)
        for knob in knobs:
            self.assertRegex(knob['hint'], '[\u3400-\u9fff]')
        png = c.get('/assets/domains/geometric.png')
        self.assertEqual(png.status_code, 200)
        self.assertEqual(png.content[:8], b'\x89PNG\r\n\x1a\n')

    def test_rest_lesson_and_action(self):
        c = self.client
        snapshot = c.post('/api/session/select?token=lab', json={'key': 'double'}).json()
        lesson = c.get('/api/lessons/double?token=lab').json()
        self.assertEqual(lesson['formulas'], list(map(list, LESSONS['double'].formulas)))
        for field in ('name', 'equation', 'assumption', 'lead', 'mechanism', 'formulas', 'takeaway'):
            self.assertTrue(lesson[field])
        self.assertEqual(lesson['readings'], snapshot['readings'])
        selected = c.post('/api/session/select?token=lab', json={'key': 'wedge'}).json()
        updated = c.post('/api/session/action?token=lab', json={'action': 'clear_rings'}).json()
        self.assertEqual(updated['revision'], selected['revision'] + 1)

    def check_frame(self, ws, message, reference):
        ws.send_json(message)
        header, blobs = unpack_binary_frame(ws.receive_bytes())
        result = reference.result
        self.assertEqual(header['seq'], message['seq'])
        self.assertEqual(header['revision'], reference.revision)
        self.assertEqual(header['readings'], list(map(list, result.readings)))
        trace = header['trace']

        def compare(blob, expected):
            actual = np.frombuffer(blobs[blob], '<f4').reshape(np.shape(expected))
            np.testing.assert_allclose(actual, expected, rtol=1e-5, atol=1e-5)

        compare(trace['x_blob'], result.trace.x)
        self.assertEqual(len(trace['curves']), len(result.trace.curves))
        for curve, (name, y) in zip(trace['curves'], result.trace.curves):
            self.assertEqual(curve['name'], name)
            compare(curve['blob'], y)
        self.assertEqual(len(header['panels']), len(result.panels))
        for field, panel in zip(header['panels'], result.panels):
            self.assertEqual(tuple(field['shape']), panel.data.shape)
            compare(field['blob'], panel.data)
        return header, blobs

    def test_binary_session(self):
        ref = ExperimentSession()
        with self.client.websocket_connect('/ws/session?token=lab') as ws:
            ws.send_json({'type': 'ping'})
            self.assertEqual(ws.receive_json(), {'type': 'pong'})
            ref.select(*REGISTRY['double'])
            ref.solve()
            first, _ = self.check_frame(ws, dict(type='select', key='double', seq=1), ref)
            self.assertTrue(first['bench3d']['meshes'])
            self.assertTrue(all('positions' in m for m in first['bench3d']['meshes']))
            ref.adjust('d', .35)
            ref.solve()
            adjusted, before = self.check_frame(ws, dict(type='adjust', key='d', value=.35, seq=2), ref)
            self.assertTrue(any(set(m) == {'id'} for m in adjusted['bench3d']['meshes']))
            with patch.object(ExperimentSession, 'solve', side_effect=AssertionError('Exposure solved again')):
                exposed, after = self.check_frame(ws, dict(type='exposure', ev=1., noise=False, seq=3), ref)
            self.assertEqual(exposed['ev'], 1.)
            self.assertFalse(exposed['sensor_noise'])
            self.assertNotEqual(before['camera'], after['camera'])
            self.assertEqual(len(after['camera']), np.prod(exposed['camera']['shape']))
            ref.select(*REGISTRY['wedge'])
            ref.solve()
            self.check_frame(ws, dict(type='select', key='wedge', seq=4), ref)
            ref.adjust('mode', 2)
            ref.solve()
            self.check_frame(ws, dict(type='adjust', key='mode', value=2, seq=5), ref)
            ref.record_ring()
            ref.solve()
            recorded, _ = self.check_frame(ws, dict(type='action', action='record_ring', seq=6), ref)
            self.assertEqual(recorded['acquisition_status'], list(ref.acquisition_status()))
            self.assertIn('已记录 1', recorded['acquisition_status'][1])
