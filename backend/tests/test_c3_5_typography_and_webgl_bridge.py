import base64
import json
import os
from pathlib import Path
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import numpy as np
from PyQt5 import sip
from PyQt5.QtCore import QCoreApplication, QEvent
from PyQt5.QtGui import QImage
from PyQt5.QtWebChannel import QWebChannel
from PyQt5.QtWebEngineWidgets import QWebEngineView
from PyQt5.QtWidgets import QApplication

from src.desktop import Window
from src.experiment_session import ExperimentSession
from src.experiments import THEMES
from src.views.bench import BenchView
from src.views.bench_payload import BenchPayloadBuilder, build_bench_payload, _meshes
from src.views.bench_parts import Surface
from src.views.bench_scenes import scene_for
from src.views.style import STYLE
from src.views.webgl_bench import create_bench_view


SRC = Path(__file__).resolve().parents[1] / 'src'


def inputs(key):
    session = ExperimentSession()
    session.select(*next((t, e) for t in THEMES for e in t.experiments if e.key == key))
    result = session.solve()
    return session.bench_setup(), result


class BenchAcceptance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_offline_assets(self):
        assets = SRC / 'assets/web'
        self.assertTrue((assets / 'three.min.js').is_file())
        html = (assets / 'bench3d.html').read_text(encoding='utf-8')
        self.assertNotRegex(html.lower(), r'https?://')
        self.assertIn('qrc:///qtwebchannel/qwebchannel.js', html)
        self.assertIn('src="three.min.js"', html)
        self.assertTrue(QWebEngineView and QWebChannel)

    def test_window(self):
        for family in ('Noto Serif SC', 'Noto Sans SC', 'Bahnschrift'):
            self.assertIn(family, STYLE)
        self.assertIn('Bahnschrift', (SRC / 'views/readout_strip.py').read_text(encoding='utf-8'))
        self.assertIsInstance(create_bench_view(), BenchView)
        w = Window()
        self.addCleanup(w.deleteLater)
        self.assertEqual(w.home_page.domain_title.objectName(), 'domainTitle')
        self.assertEqual(w.experiment_title.objectName(), 'experimentTitle')
        self.assertEqual(w.scan_timer.interval(), 16)
        w.select(THEMES[0], THEMES[0].experiments[1])
        old = w.bench
        w.select(THEMES[0], THEMES[0].experiments[0])
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        self.assertTrue(sip.isdeleted(old))

    def test_real_experiments(self):
        for key in ('pinhole', 'double', 'oscillator', 'wedge', 'hologram', 'fdtd',
                    'polarimeter', 'gratingspec', 'cavity_decay', 'ring'):
            with self.subTest(key=key):
                params, result = inputs(key)
                p = build_bench_payload(key, params, result)
                json.dumps(p, allow_nan=False)
                for field in ('meshes', 'shadows', 'labels'):
                    self.assertTrue(p[field])
                for m in p['meshes']:
                    v = np.array(m['positions']).reshape(-1, 3, 3)
                    self.assertGreater(len(v), 0)
                    self.assertEqual(len(m['colors']), v.size)
                    self.assertEqual(len(m['normals']), v.size)
                    self.assertTrue(0 <= min(m['colors']) <= max(m['colors']) <= 1)
                    normals = np.array(m['normals']).reshape(-1, 3)
                    np.testing.assert_allclose(np.linalg.norm(normals, axis=1), 1, atol=1e-6)
                if key in ('double', 'wedge', 'hologram'):
                    self.assertTrue(p['screens'])
                for s in p['screens']:
                    header, data = s['data_url'].split(',', 1)
                    self.assertEqual(header, 'data:image/png;base64')
                    self.assertFalse(QImage.fromData(base64.b64decode(data), 'PNG').isNull())
                    self.assertEqual(np.shape(s['vertices']), (4, 3))
                expected = scene_for(key, params, result).get('handles', [])
                self.assertEqual([h['key'] for h in p['handles']], [row[0] for row in expected])
                for h in p['handles']:
                    self.assertEqual(h['value'], params[h['key']])
                    self.assertEqual(len(h['axis']), 3)

    def test_screen_only_update(self):
        params, result = inputs('double')
        builder = BenchPayloadBuilder()
        first = builder.build('double', params, result)
        scene = scene_for('double', params, result)
        receiver = next(part for part in scene['parts'] if 'texture' in part)
        receiver['texture'] = 255 - receiver['texture']
        second = builder.pack('double', params, scene)
        self.assertEqual([m['id'] for m in first['meshes']], [m['id'] for m in second['meshes']])
        self.assertNotEqual(first['screens'], second['screens'])

    def test_crease_threshold(self):
        for angle in (41, 43):
            t = np.radians(angle)
            points = [[(0,0,0), (1,0,0), (0,1,0)],
                      [(0,0,0), (0,-np.cos(t),-np.sin(t)), (1,0,0)]]
            faces = [Surface(np.array(p, dtype=float), np.cross(p[1], p[2]),
                             (255,255,255), 255, .3, False, None, False) for p in points]
            n = np.array(_meshes(faces)[0]['normals']).reshape(-1, 3)
            self.assertEqual(bool(np.allclose(n[0], n[3])), angle < 42)
