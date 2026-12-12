import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from src.backend import copilot as cp
from src.backend.server import create_app


class CopilotTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'nested' / 'config.json'
        env = patch.dict(os.environ, OPTICSLAB_AI_CONFIG=str(self.path))
        env.start()
        self.addCleanup(env.stop)
        self.client = TestClient(create_app(token='test-token'))
        self.addCleanup(self.client.close)
        self.client.headers['X-OpticsLab-Token'] = 'test-token'

    def post(self, path, **body):
        response = self.client.post('/api/copilot/' + path, json=body)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_no_qt(self):
        subprocess.run([sys.executable, '-c', 'import sys, src.backend.copilot; '
                        'assert not any(k.startswith("PyQt5") for k in sys.modules)'], check=True)

    def test_auth(self):
        del self.client.headers['X-OpticsLab-Token']
        self.assertEqual(self.client.get('/api/copilot/config').status_code, 401)
        for path in ('config', 'test', 'chat', 'chat/stream'):
            self.assertEqual(self.client.post('/api/copilot/' + path, json={}).status_code, 401)

    def test_config_persistence_and_masking(self):
        secret = 'sk-secret-12345'
        saved = self.post('config', provider='deepseek', api_key=secret)
        self.assertEqual(saved, self.client.get('/api/copilot/config').json())
        self.assertNotIn(secret, str(saved))
        self.assertNotIn('api_key', saved)
        self.assertTrue(saved['has_api_key'] and saved['api_key_masked'])
        self.post('config', model='other')
        self.post('config', api_key=' ')
        self.assertEqual(json.loads(self.path.read_text('utf-8'))['api_key'], secret)
        self.assertFalse(self.post('config', clear_api_key=True)['has_api_key'])
        self.assertEqual(self.post('chat', question='532nm')['mode'], 'offline')
        for body in [dict(provider='fake'), dict(temperature=2), dict(base_url='file:///')]:
            self.assertEqual(self.client.post('/api/copilot/config', json=body).status_code, 422)

    def test_offline_experiment_explanation(self):
        context = dict(view='experiment', experiment=dict(key='double', params=dict(w=565), readings={'间距':'2.8mm'}))
        r = self.post('chat', question='请解释当前实验的原理和公式', context=context)
        self.assertEqual(r['tools_used'][0]['name'], 'get_experiment_guide')
        lesson = cp.LESSONS['double']
        for text in (lesson.lead, lesson.mechanism, lesson.formulas[0][0], '565', '2.8mm'):
            self.assertIn(text, r['reply'])

    def test_offline_search_experiments(self):
        r = self.post('chat', question='推荐布儒斯特角或薄膜干涉实验')
        self.assertTrue(r['actions'])
        for a in r['actions']:
            self.assertEqual(a['type'], 'open_experiment')
            self.assertFalse(cp.CATALOG[a['key']].archived)
        self.assertRegex(r['reply'], '布儒斯特|薄膜')

    def test_offline_material_lookup(self):
        r = self.post('chat', question='查一下 N-BK7 和 N-SF11 在 532nm 的折射率和消色差配对')
        self.assertEqual(r['actions'][0]['tab'], 'materials')
        for text in ('1.519', '1.795', 'f1_mm'):
            self.assertIn(text, r['reply'])

    def test_offline_photonics_calc(self):
        r = self.post('chat', question='532nm 光子的能量和频率是多少')
        self.assertIn('563.5', r['reply'])
        self.assertIn('2.33', r['reply'])
        self.assertEqual(r['actions'][0]['tab'], 'photonics')
        self.assertIn('loss_db', self.post('chat', question='OD=2 转 dB')['reply'])
        self.assertIn('rayleigh_mm', self.post('chat', question='高斯光束 532nm 0.5mm 10mW')['reply'])

    def test_offline_space_bench_inspect_and_align(self):
        scene = cp.space_bench_tool('load_preset', '立体折转')['actions'][0]['scene']
        ctx = dict(space=dict(scene=scene))
        report = self.post('chat', question='检查当前台面', context=ctx)
        self.assertEqual(report['tools_used'][0]['name'], 'space_bench_tool')
        self.assertIn(cp.space_bench_tool('inspect', context=ctx)['report'], report['reply'])
        rejected = self.post('chat', question='一键同轴等高', context=ctx)
        self.assertFalse(rejected['actions'])
        self.assertIn('折转', rejected['reply'])
        source, camera = scene['elements'][0], scene['elements'][-1]
        camera['position'] = [80, 2, 45]
        scene['elements'] = [source, camera]
        action = self.post('chat', question='一键同轴等高', context=ctx)['actions'][0]
        self.assertEqual(action['type'], 'apply_space_scene')
        self.assertEqual(action['scene']['elements'][1]['position'][1:], source['position'][1:])
        cp.workbenches._parse_space_scene(action['scene'])

    def test_propose_experiment_params_clamping(self):
        ctx = dict(experiment=dict(key='double', params=dict(w=550)))
        r = cp.propose_experiment_params('double', dict(w=999, d=.152, bad=1), context=ctx)
        self.assertEqual(r['actions'][0]['params'], dict(w=cp.REGISTRY['double'].knobs[0].high, d=.15))
        self.assertEqual(r['changes'][0]['before'], 550)
        for params in [dict(bad=1), dict(w=550), dict(w=float('nan'))]:
            with self.assertRaises(ValueError):
                cp.propose_experiment_params('double', params, context=ctx)

    def test_abcd_and_connection(self):
        self.assertEqual(cp.calc_abcd([dict(kind='thin_lens', f_mm=100)])['efl_mm'], 100)
        self.assertTrue(self.post('test')['ok'])
        self.assertFalse(self.post('test', provider='openai')['ok'])
        with patch.object(cp.local_model, 'installed', return_value=False):
            self.post('config', provider='local_gguf')
            self.assertIn('GGUF', self.post('chat', question='双缝')['reply'])

    def test_openai_tool_calling_loop_and_stream(self):
        self.post('config', provider='openai', api_key='test-key')
        client = httpx.Client
        answer = ['**结果**', '$n$']

        def upstream(request):
            payload = json.loads(request.content)
            messages = payload['messages']
            self.assertEqual(len(payload['tools']), 7)
            self.assertIn('double', messages[0]['content'])
            if messages[-1]['role'] == 'user':
                calls = [dict(id=name, type='function', function=dict(name=name, arguments=json.dumps(args)))
                         for name, args in [('query_material', dict(keys=['nbk7'], probe_nm=532)),
                                            ('propose_experiment_params', dict(experiment_key='double', params=dict(w=633)))]]
                return httpx.Response(200, json=dict(choices=[dict(message=dict(tool_calls=calls))]))
            self.assertIn('1.519', messages[-2]['content'])
            self.assertIn('633', messages[-1]['content'])
            if not payload['stream']:
                return httpx.Response(200, json=dict(choices=[dict(message=dict(content=''.join(answer)))]))
            text = ''.join('data: ' + json.dumps(dict(choices=[dict(delta=dict(content=x))])) + '\n\n' for x in answer)
            return httpx.Response(200, headers={'content-type':'text/event-stream'}, text=text + 'data: [DONE]\n\n')

        body = dict(question='查材料并调参', context=dict(experiment=dict(key='double')))
        with patch.object(cp.httpx, 'Client', side_effect=lambda **kw: client(transport=httpx.MockTransport(upstream), **kw)):
            result = self.post('chat', **body)
            response = self.client.post('/api/copilot/chat/stream', json=body)
        events = [json.loads(line[6:]) for line in response.iter_lines() if line]
        self.assertEqual([e['text'] for e in events if e['type']=='delta'], answer)
        self.assertEqual([e['tool'] for e in events if e['type']=='tool'], result['tools_used'])
        self.assertEqual(events[-1], dict(result, type='done'))
        self.assertEqual([a['type'] for a in result['actions']], ['open_analysis', 'apply_params'])
