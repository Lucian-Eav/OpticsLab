import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from src import VERSION, axis_model, ray_model, space_model
from src.backend.protocol import unpack_binary_frame
from src.backend.server import create_app
from src.catalog_index import CATALOG
from src.experiment_session import ExperimentSession
from src.experiments import THEMES


class ProjectTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'legacy-notes.json'
        override = patch.dict(os.environ, OPTICSLAB_OBSERVATIONS_PATH=str(self.path))
        override.start()
        self.addCleanup(override.stop)
        self.client = TestClient(create_app('test-token'), headers={'X-OpticsLab-Token': 'test-token'})
        self.addCleanup(self.client.close)
        self.note = dict(id='slab', name='旧名称', date='2024', text='测量',
                         params=dict(w=950, d=99, cursor=False))

    def post(self, endpoint, **body):
        return self.client.post('/api/projects/' + endpoint, json=body)

    def test_summary_and_missing_file(self):
        summary = self.client.get('/api/projects/summary')
        self.assertEqual(summary.status_code, 200)
        self.assertEqual(summary.json(), dict(version=VERSION, domain_count=8, experiment_count=99,
                         archived_count=5, total_experiment_count=104,
                         observations_path=str(self.path), observations_exists=False, fallback_available=True))
        self.assertEqual(self.client.get('/api/projects/observations').json(),
                         dict(path=str(self.path), exists=False, source='local', entries=[]))
        self.assertFalse(self.path.exists())

    def test_legacy_file_read_only_newest_first(self):
        unknown = dict(self.note, id='retired')
        data = json.dumps([self.note, unknown], ensure_ascii=False).encode('utf-8-sig')
        self.path.write_bytes(data)
        stamp = self.path.stat().st_mtime_ns
        response = self.client.get('/api/projects/observations')
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual([result[k] for k in ('path', 'exists', 'source')], [str(self.path), True, 'local'])
        newer, older = result['entries']
        self.assertEqual(newer, dict(index=1, note=unknown, known=False, domain='', archived=False, sub_category='',
                                    experiment_name=unknown['name'], formatted_params=[]))
        self.assertEqual([older[k] for k in ('index', 'note', 'known', 'domain')],
                         [0, self.note, True, CATALOG['slab'].domain])
        parts = {p['key']: p for p in older['formatted_params']}
        self.assertEqual(parts['w'], dict(key='w', label='真空波长', display='950 nm'))
        self.assertEqual(parts['mode']['display'], '端面光斑注入')
        self.assertNotIn('d', parts)
        self.assertNotIn('cursor', parts)
        self.assertEqual(self.path.read_bytes(), data)
        self.assertEqual(self.path.stat().st_mtime_ns, stamp)

    def test_upload_and_strict_validation(self):
        response = self.post('observations/parse', json_text=json.dumps([self.note]))
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual([result[k] for k in ('path', 'exists', 'source')], ['', True, 'uploaded'])
        self.assertEqual(result['entries'][0]['note'], self.note)
        for text in ('[', '{}', '[1]', json.dumps([{k: v for k, v in self.note.items() if k != 'text'}]),
                     json.dumps([dict(self.note, params=[])]), '[]' + ' ' * (4 * 1024 * 1024)):
            with self.subTest(prefix=text[:20]):
                response = self.post('observations/parse', json_text=text)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()['detail'], '记录格式无法识别')
        self.assertFalse(self.path.exists())

    def test_preview_legacy_restore(self):
        s = ExperimentSession()
        _, exp = s.restore_note(self.note, THEMES)
        response = self.post('observations/preview-restore', note={'id': 'slab', 'params': self.note['params']})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), dict(key='slab', name=exp.name, domain=CATALOG['slab'].domain,
                                               restored_params=s.values['slab']))
        self.assertEqual(s.values['slab']['mode'], 1)
        self.assertEqual(s.values['slab']['d'], 1.8)
        self.assertEqual(self.post('observations/preview-restore', note=dict(self.note, id='old')).status_code, 404)
        self.assertEqual(self.post('observations/preview-restore', note=dict(self.note, name=None)).status_code, 400)

    def test_websocket_restores_and_solves(self):
        s = ExperimentSession()
        s.select(*s.restore_note(self.note, THEMES))
        s.solve()
        with self.client.websocket_connect('/ws/session?token=test-token') as ws:
            ws.send_json(dict(type='restore_note', note=self.note, seq=1))
            msg = ws.receive()
            self.assertIn('bytes', msg)
            header, _ = unpack_binary_frame(msg['bytes'])
            self.assertEqual((header['seq'], header['key'], header['params']), (1, 'slab', s.params))
            self.assertEqual(header['readings'], json.loads(json.dumps(s.result.readings)))
            ws.send_json(dict(type='restore_note', note=dict(id='old', params={})))
            self.assertEqual(ws.receive_json()['detail'], 'Unknown experiment in observation note')

    def test_inspect_native_documents(self):
        for kind, model in [('space', next(iter(space_model.PRESETS.values()))()), ('axis', axis_model.imaging()),
                            ('ray', ray_model.example(next(iter(ray_model.EXAMPLES))))]:
            with self.subTest(kind=kind):
                doc = json.loads(model.to_json())
                response = self.post('inspect-document', json_text=json.dumps(doc))
                self.assertEqual(response.status_code, 200)
                result = response.json()
                self.assertEqual(result['kind'], kind)
                self.assertEqual(result['format'], doc['format'])
                self.assertEqual(result['element_count'], len(model.elements))
                self.assertEqual(result['document'], doc)
                self.assertEqual(result['json_text'], type(model).from_json(model.to_json()).to_json())
                self.assertTrue(result['title'])
                if kind == 'ray':
                    self.assertEqual(result['title'], model.title)
                doc['version'] = 999
                self.assertEqual(self.post('inspect-document', json_text=json.dumps(doc)).status_code, 400)

    def test_inspect_rejects_bad_headers(self):
        for text in ('{', '[]', '{}', '{"format":"other"}', '{"format":[]}'):
            with self.subTest(text=text):
                self.assertEqual(self.post('inspect-document', json_text=text).status_code, 400)

    def test_workbenches_import_without_qt(self):
        subprocess.run([sys.executable, '-c', 'import sys, src.backend.workbenches; '
                        'assert not any(k.split(".")[0] == "PyQt5" for k in sys.modules)'], check=True,
                       cwd=Path(__file__).resolve().parents[1])
