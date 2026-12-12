import base64
import json
import unittest
from dataclasses import replace
from unittest.mock import patch

import numpy as np
from fastapi.testclient import TestClient

from src import (assistant_bench, assistant_optics, axis_backends, axis_model, axis_paraxial,
                 axis_wave, local_model, ray_model, ray_trace, space_model, space_solver)
from src.backend.server import create_app
from src.experiments import THEMES
from src.views.ray_workbench import TIPS
from src.views.space_catalog import chapter_presets


def document(model):
    return json.loads(model.to_json())


class WorkbenchTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(create_app('test-token'))
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)
        self.client.headers['X-OpticsLab-Token'] = 'test-token'

    def post(self, path, **body):
        response = self.client.post('/api/' + path, json=body)
        self.assertEqual(response.status_code, 200, response.text[:500])
        return response.json()

    def test_metadata(self):
        response = self.client.get('/api/workbenches/meta')
        self.assertEqual(response.status_code, 200)
        meta = response.json()
        space = meta['space']
        self.assertEqual(len(space['shelves']), 4)
        self.assertCountEqual([k for s in space['shelves'] for k in s['kinds']], space_model.LABELS)
        self.assertEqual(len(space['labels']), 24)
        self.assertEqual(len(meta['axis']['labels']), 10)
        self.assertEqual(len(meta['ray']['kinds']), 8)
        self.assertEqual(meta['ray']['tips'], TIPS)
        self.assertEqual(space['chapter_presets'], [dict(key=t.key, name=t.name,
                         presets=list(chapter_presets(t))) for t in THEMES])
        self.assertEqual(len(space['coverage']), 104)
        self.assertCountEqual(space['coverage'], [e.key for t in THEMES for e in t.experiments])
        self.assertCountEqual([b['key'] for b in meta['analysis']], ['abcd', 'zemax'])
        self.assertEqual(meta['assistant'], self.client.get('/api/assistant/status').json())
        del self.client.headers['X-OpticsLab-Token']
        self.assertEqual(self.client.get('/api/workbenches/meta').status_code, 401)

    def test_native_documents(self):
        documents = [('space', 'scene', 'preset/折转成像', space_model.Scene),
                     ('axis', 'bench', 'preset/单透镜成像', axis_model.Bench),
                     ('ray', 'scene', 'example/prism', ray_model.Scene)]
        for kind, field, preset, model in documents:
            with self.subTest(kind=kind):
                response = self.client.get(f'/api/{kind}/{preset}')
                self.assertEqual(response.status_code, 200)
                item = response.json()
                native = model.from_json(item['json_text'])
                imported = self.post(f'{kind}/import', json_text=native.to_json())
                self.assertEqual(imported[field], item[field])
                self.assertEqual(self.post(f'{kind}/export', **{field: imported[field]})['json_text'],
                                 native.to_json())
                for other, other_field, _, _ in documents:
                    if other != kind:
                        for action, body in [('import', {'json_text': native.to_json()}),
                                             ('export', {other_field: item[field]})]:
                            self.assertEqual(self.client.post(f'/api/{other}/{action}', json=body).status_code, 400)

    def test_place(self):
        scene = space_model.interferometer()
        active = next(e for e in scene.elements if e.kind == 'splitter')
        for position in [None, [35, 40, 42]]:
            expected = space_model.placed_element(list(scene.elements), active, 'lens', position)
            out = self.post('space/place', scene=document(scene), active_id=active.id,
                            kind='lens', position=position)
            actual = space_model.Scene.from_json(json.dumps(out['scene']))
            self.assertEqual(actual.elements, (*scene.elements, replace(expected, id=out['added_id'])))

    def check_detector(self, detector, intensity, extent, wavelength):
        arr = np.asarray(intensity, dtype=np.float32)
        self.assertEqual(detector['full_shape'], list(arr.shape))
        self.assertEqual(detector['peak'], float(arr.max()))
        self.assertEqual(detector['extent_mm'], extent)
        self.assertEqual(detector['wavelength_nm'], wavelength)
        np.testing.assert_allclose(detector['profile'], arr[len(arr)//2] / arr.max(), atol=1e-5)
        indices = [np.linspace(0, n-1, min(n, 320)).round().astype(int) for n in arr.shape]
        pixels = np.frombuffer(base64.b64decode(detector['data_f32_b64']), dtype='<f4')
        np.testing.assert_allclose(pixels.reshape(detector['shape']), arr[np.ix_(*indices)], rtol=1e-5, atol=1e-5)

    def test_space_hits(self):
        for name in ['双输出干涉仪', '折转双缝衍射']:
            scene = space_model.PRESETS[name]()
            for camera in (e for e in scene.elements if e.kind == 'camera'):
                result = space_solver.trace(scene, camera.id)
                out = self.post('space/trace', scene=document(scene), camera_id=camera.id)
                self.assertEqual(out['diagnostic_state'], 'hit')
                self.assertEqual(out['camera_id'], camera.id)
                for key in ['arrivals', 'power', 'width_mm', 'message']:
                    self.assertEqual(out[key], getattr(result, key))
                for key in ['paths_mm', 'optical_paths_mm', 'diagnostics']:
                    self.assertEqual(out[key], list(getattr(result, key)))
                self.assertEqual(len(out['segments']), len(result.segments))
                for segment, expected in zip(out['segments'], result.segments):
                    self.assertEqual(segment, dict(start=list(expected.start), end=list(expected.end),
                                     power=expected.power, start_id=expected.start_id,
                                     hit_id=expected.hit_id, medium_index=expected.medium_index))
                self.check_detector(out['detector'], result.intensity, result.width_mm,
                                    scene.elements[0].params['wavelength_nm'])

    def test_space_diagnostics(self):
        def part(kind, x):
            return space_model.new_element(kind, (x, 0, 42))

        source, mask, surface, camera = [part(k, i*30) for i, k in enumerate(
            ['source', 'slit', 'interface', 'camera'])]
        for state, hint, parts in [('back_or_blocked', '180', (source, replace(camera, yaw_deg=180))),
                                  ('missed', '光源', (camera,)), ('missed', '探测', (source,)),
                                  ('unsupported', '模型', (source, mask, surface, camera))]:
            with self.subTest(state=state, hint=hint):
                scene = space_model.Scene(parts)
                out = self.post('space/trace', scene=document(scene))
                self.assertEqual(out['diagnostic_state'], state)
                self.assertIn(hint, out['diagnostic_hint'])
                self.assertEqual(out['message'], space_solver.trace(scene).message)
                if state == 'unsupported':
                    self.assertIsNone(out['detector'])
                else:
                    self.assertEqual(out['arrivals'], 0)

    def test_axis_solve(self):
        for name in ['单透镜成像', '双缝衍射']:
            bench = axis_model.PRESETS[name]()
            camera = bench.elements[-1].id
            result = axis_wave.solve_wave(bench, camera)
            focus = axis_paraxial.focus_image(bench, camera)
            out = self.post('axis/solve', bench=document(bench), camera_id=camera)
            for key in ['camera_id', 'extent_mm', 'transmission', 'message']:
                self.assertEqual(out[key], getattr(result, key))
            self.assertEqual(out['focus'], dict(z_mm=focus[0], magnification=focus[1]) if focus else None)
            self.check_detector(out['detector'], result.intensity, result.extent_mm,
                                bench.elements[0].params['wavelength_nm'])

    def test_ray_trace(self):
        def xy(point):
            return [point.real, point.imag]

        for key in ['lens', 'virtual', 'prism']:
            scene = ray_model.example(key)
            result = ray_trace.trace(scene)
            out = self.post('ray/trace', scene=document(scene))
            for field in ['emitted', 'tir', 'truncated']:
                self.assertEqual(out[field], getattr(result, field))
            self.assertEqual(out['extensions'], [[xy(a), xy(b)] for a, b in result.extensions])
            self.assertEqual(out['segments'], [dict(start=xy(s.start), end=xy(s.end), event=s.event,
                             source=s.source, target=s.target) for s in result.segments])
            self.assertEqual(out['geometries'], {e.id: list(map(xy, ray_trace.geometry(e))) for e in scene.elements})
            self.assertEqual(out['screen_hits'], {k: list(v) for k, v in result.screen_hits.items()})
            if key == 'virtual':
                self.assertTrue(out['extensions'])
            if key == 'prism':
                self.assertGreater(out['tir'], 0)
                self.assertTrue(out['screen_hits'])

    def test_analysis(self):
        bench = axis_model.imaging()
        custom = replace(bench, elements=(*bench.elements[:-1], replace(bench.elements[-1], z_mm=370)))
        for model, body in [(bench, {}), (custom, dict(bench=document(custom), camera_id=custom.elements[-1].id))]:
            expected = axis_backends._abcd(axis_backends.AnalysisRequest(model, body.get('camera_id')))
            self.assertEqual(self.post('analysis/run', backend_key='abcd', **body), dict(key='abcd',
                             title=expected.title, detail=expected.detail, metrics=list(map(list, expected.metrics))))
        self.assertEqual(self.client.post('/api/analysis/run', json={'backend_key': 'missing'}).status_code, 404)

    def test_assistant(self):
        scene = space_model.PRESETS['单透镜成像']()
        selected, camera = scene.elements[0].id, scene.elements[-1].id
        result = space_solver.trace(scene, camera)
        body = dict(scene=document(scene), selected_id=selected, camera_id=camera)
        self.assertEqual(self.post('assistant/inspect', **body), dict(
            report=assistant_optics.inspect_bench(scene, selected, result, camera),
            observation=assistant_bench.detector_reading(result)))
        candidate, notes = assistant_optics.align_horizontal(scene)
        self.assertEqual(self.post('assistant/align', scene=document(scene)), dict(scene=document(candidate), notes=notes))
        folded = document(space_model.interferometer())
        self.assertEqual(self.client.post('/api/assistant/align', json=dict(scene=folded)).status_code, 400)
        with patch.object(local_model, 'installed', return_value=False):
            out = self.post('assistant/ask', question='检查台面', **body)
            self.assertEqual(out['mode'], 'unavailable')
            self.assertIsNone(out['proposed_scene'])
            self.assertEqual(out['notes'], [])
            self.assertIn('检查当前台面', out['reply'])
            self.assertEqual(self.client.post('/api/assistant/ask', json=dict(body, question=' ')).status_code, 400)
