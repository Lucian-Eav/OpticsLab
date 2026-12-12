import json
import unittest

from fastapi.testclient import TestClient

from src.backend.protocol import unpack_binary_frame
from src.backend.server import create_app
from src.catalog_index import (CATALOG, DOMAINS, SUBCATEGORIES, domain_counts,
                               search_experiments, validate_catalog)
from src.experiments import THEMES


ARCHIVED = {'wave', 'sphere', 'plate', 'newton', 'abbe'}
REGISTRY = {exp.key: exp for theme in THEMES for exp in theme.experiments}


class Pack0Taxonomy(unittest.TestCase):
    def test_assignments_and_search(self):
        self.assertTrue(validate_catalog(THEMES))
        self.assertEqual(domain_counts(THEMES), (12, 17, 12, 11, 12, 12, 11, 12))
        self.assertEqual(sum(domain_counts(THEMES, include_archived=True)), 104)
        for domain, sub, keys in [('高斯光束与激光', '光学谐振腔', ('fp', 'rect_cavity', 'dual_cavity')),
                                  ('光学仪器与系统', '导波与集成光子', ('slab', 'rect_guide'))]:
            hits = {r[3].key for r in search_experiments(THEMES, sub)}
            for key in keys:
                self.assertEqual((CATALOG[key].domain, CATALOG[key].sub_category), (domain, sub))
                self.assertIn(key, hits)
        for key in ARCHIVED:
            query = CATALOG[key].aliases[0]
            self.assertNotIn(key, [r[3].key for r in search_experiments(THEMES, query)])
            self.assertIn(key, [r[3].key for r in search_experiments(THEMES, query, include_archived=True)])

    def test_catalog_partition_and_order(self):
        with TestClient(create_app('pack'), headers={'X-OpticsLab-Token': 'pack'}) as client:
            cat = client.get('/api/catalog').json()
        self.assertEqual((cat['active_count'], cat['total_count']), (99, 104))
        self.assertEqual(cat['subcategories'], {d: list(subs) for d, subs in SUBCATEGORIES.items()})
        expected = [key for d in DOMAINS for sub in SUBCATEGORIES[d] for key in REGISTRY
                    if key not in ARCHIVED and (CATALOG[key].domain, CATALOG[key].sub_category) == (d, sub)]
        self.assertEqual([e['key'] for e in cat['experiments']], expected)
        self.assertCountEqual([e['key'] for e in cat['archived_experiments']], ARCHIVED)
        for exp in cat['experiments'] + cat['archived_experiments']:
            self.assertIs(exp['archived'], exp['key'] in ARCHIVED)
            self.assertEqual(exp['sub_category'], CATALOG[exp['key']].sub_category)

    def test_archived_notes_parse_and_restore(self):
        with TestClient(create_app('pack'), headers={'X-OpticsLab-Token': 'pack'}) as client, \
                client.websocket_connect('/ws/session?token=pack') as ws:
            for seq, key in enumerate(sorted(ARCHIVED), 1):
                with self.subTest(key=key):
                    knobs = REGISTRY[key].knobs
                    params = {k.key: k.initial for k in knobs}
                    knob = next(k for k in knobs if k.low != k.high)
                    params[knob.key] = knob.low if knob.low != knob.initial else knob.high
                    note = dict(id=key, name='旧名称', text='测量记录', date='2024', params=params)
                    response = client.post('/api/projects/observations/parse', json={'json_text': json.dumps([note])})
                    response.raise_for_status()
                    entry, = response.json()['entries']
                    self.assertEqual(entry['note'], note)
                    self.assertTrue(entry['known'] and entry['archived'])
                    self.assertEqual(entry['sub_category'], CATALOG[key].sub_category)
                    ws.send_json(dict(type='restore_note', seq=seq, note=entry['note']))
                    header, _ = unpack_binary_frame(ws.receive_bytes())
                    self.assertEqual((header['seq'], header['key'], header['params']), (seq, key, params))
                    self.assertTrue(header['readings'])
