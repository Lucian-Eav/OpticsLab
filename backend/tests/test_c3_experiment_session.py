"""Exercise the session with real experiment definitions and through Window."""

import os
from pathlib import Path
import subprocess
import sys
import unittest

import numpy as np

from src.experiment_session import AdjustOutcome, ExperimentSession
from src.experiments import THEMES


def experiment(key):
    return next((t, e) for t in THEMES for e in t.experiments if e.key == key)


class PureSessionStateTests(unittest.TestCase):
    def setUp(self):
        self.s = ExperimentSession()

    def select(self, key):
        return self.s.select(*experiment(key))

    def test_import_without_qt_or_views(self):
        code = """
import sys
class Guard:
    def find_spec(self, fullname, *args):
        if fullname.split('.')[0] == 'PyQt5' or fullname.startswith('src.views'):
            raise AssertionError(fullname)
sys.meta_path.insert(0, Guard())
from src.experiment_session import ExperimentSession
assert ExperimentSession().revision == 0
"""
        subprocess.run([sys.executable, '-B', '-c', code], check=True,
                       cwd=Path(__file__).resolve().parents[1])

    def test_rings(self):
        s = self.s
        self.select('wedge')
        with self.assertRaises(ValueError):
            s.record_ring()
        for key, value in [('sample', 1), ('w', 633), ('mode', 0)]:
            s.adjust('mode', 2)
            rings = s.record_ring()
            self.assertTrue(rings)
            self.assertEqual(s.adjust(key, s.params[key]), AdjustOutcome(False))
            self.assertEqual(s.adjust('a', s.params['a'] - .01), AdjustOutcome(True))
            self.assertIs(s.solve_inputs()['_rings'], rings)
            self.assertNotIn('_rings', s.params)
            self.assertEqual(s.adjust(key, value).invalidated, ('rings',))
            self.assertEqual(s.ring_records, ())

    def test_white_scan(self):
        s = self.s
        self.select('whitescan')
        for key, value in [('sample', 1), ('band', 80)]:
            scan = s.acquire_white_scan()
            s.adjust('z', s.params['z'] + .1)
            self.assertIs(s.solve_inputs()['_white_scan'], scan)
            self.assertEqual(s.adjust(key, value).invalidated, ('white_scan',))
            self.assertIsNone(s.white_scan)

    def test_mask_is_a_snapshot(self):
        self.select('aperturefield')
        mask = np.ones((3, 3))
        self.s.set_painted_mask(mask)
        mask[:] = 0
        np.testing.assert_array_equal(self.s.solve_inputs()['_mask'], np.ones_like(mask))
        self.assertNotIn('_mask', self.s.params)

    def test_hologram_context_uses_selected_exposure(self):
        s = self.s
        self.select('hologram')
        s.set_exposure(1.5)
        s.set_noise(False)

        def expose(frame, ev, noise):
            self.assertEqual((ev, noise), (1.5, False))
            return np.ones_like(frame)

        shots = []
        for slot in range(2):
            s.params.update(slot=slot, w=532 + 100 * slot, angle=2 + slot, shutter=slot, sample=slot)
            shots.append(s.record_hologram(expose))
        s.params.update(w=550, angle=1, shutter=2, sample=2)
        s.result = object()
        self.assertEqual(s.adjust('stage', 1), AdjustOutcome(True, (), 'analysis', True))
        self.assertIsNone(s.result)
        for slot, shot in enumerate(shots):
            s.adjust('slot', slot)
            self.assertIs(s.solve_inputs()['_shot'], shot)
            self.assertEqual(s.camera_context(), (True, shot.wavelength))
            setup = s.bench_setup()
            self.assertEqual(tuple(setup[k] for k in ('_empty', 'w', 'angle', 'shutter', 'sample')),
                             (False, 532 + 100 * slot, 2 + slot, slot, slot))
            self.assertEqual(s.params['w'], 550)
        self.assertEqual(s.adjust('stage', 2).next_view, 'camera')
        self.assertEqual(s.camera_context(), (False, shots[1].wavelength))
        del s.holograms[1]
        self.assertTrue(s.bench_setup()['_empty'])
        self.assertEqual(s.camera_context(), (True, 550))

    def test_polar_state_is_per_experiment(self):
        s = self.s
        for key, action, knob in [('lcdpixel', 'write', 'voltage'), ('rotation', 'null', 'analyzer'),
                                  ('polarimeter', 'record', 'offset')]:
            self.select(key)
            if key == 'lcdpixel':
                s.adjust('pattern', 1)
            if key == 'polarimeter':
                s.adjust('setting', 1)
            state = s.record_polar_action(action)
            s.adjust(knob, s.params[knob] + 1)
            self.assertIs(s.solve_inputs()['_state'], state)
            self.assertIs(s.bench_setup()['_state'], state)
            self.assertTrue(s.polar_feedback())
        for key, reset in [('rotation', 'length'), ('polarimeter', 'sample')]:
            self.select(key)
            other = {k: v for k, v in s.polar_records.items() if k != key}
            self.assertEqual(s.adjust(reset, s.params[reset] + 1).invalidated, ('polar',))
            self.assertEqual(set(s.polar_records), set(other))
            for k, v in other.items():
                self.assertIs(s.polar_records[k], v)

    def test_selection_revision_and_exposure(self):
        s = self.s
        window = self.select('window')
        self.assertEqual(s.ev, 2.0)
        s.set_exposure(-1)
        self.assertIs(s.solve(), s.result)
        self.assertEqual(s.revision, 1)
        self.select('wedge')
        self.assertIsNone(s.result)
        self.assertEqual(s.ev, 0.0)
        s.solve()
        self.assertEqual(s.revision, 2)
        self.assertIs(self.select('window'), window)
        self.assertEqual(s.ev, -1)

    def test_enabled_controls_and_scan_choice(self):
        s = self.s
        for lab, knob, control in [('pulse', 'medium', 'gvd'), ('dipole', 'mode', 'axis')]:
            self.select(lab)
            for value in (0, 1):
                s.adjust(knob, value)
                self.assertEqual(s.enabled_controls({}), {control: value == (1 if lab == 'pulse' else 0)})
        self.select('fdtd')
        for layers in range(3):
            s.adjust('layers', layers)
            self.assertEqual(s.enabled_controls({}),
                             dict.fromkeys(('layer_x', 'material', 'n1', 'd1'), layers > 0)
                             | dict.fromkeys(('n2', 'd2'), layers == 2))
        self.select('ftir')
        for mode, knob in enumerate(('probe', 'gap')):
            s.adjust('mode', mode)
            self.assertEqual(s.choose_scan_knob({}).key, knob)
        self.select('wedge')
        self.assertEqual(s.choose_scan_knob({'wedge': lambda v: 'a'}).key, 'a')
        self.assertEqual(s.enabled_controls({'wedge': lambda v: {'a': 1}}), {'a': True})

    def test_restore_legacy_notes(self):
        for key, mode in [('slab', 'mode'), ('coupler', 'model')]:
            note = {'id': key, 'params': {'z': 1e20, 'unknown': 9}}
            theme, e = self.s.restore_note(note, THEMES)
            self.assertEqual((theme, e), experiment(key))
            self.assertEqual(self.s.values[key], e.defaults() | {mode: 1})
        self.assertEqual(self.s.restore_note({'id': 'missing'}, THEMES), (None, None))


class WindowSessionIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PyQt5.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_window_drives_one_session(self):
        from PyQt5.QtCore import QThreadPool
        from src.desktop import Window

        w = Window()
        try:
            s = w.session
            revision = s.revision
            w.select(*experiment('wedge'))
            self.assertEqual(s.current.key, 'wedge')
            w.adjust('mode', 2)
            self.assertEqual(s.params['mode'], 2)
            w.record_diameter()
            self.assertTrue(s.ring_records)
            w.render()
            self.assertEqual(s.revision, revision + 3)
            w.select(*experiment('polarimeter'))
            w.record_polar_action('record')
            self.assertTrue(s.polar_feedback())
            self.assertEqual(s.revision, revision + 5)
            for name in ('values', 'last', 'ev', 'camera_exposures', 'sensor_noise', 'ring_records',
                         'white_scan', 'holograms', 'painted_mask', 'polar_records', 'theme',
                         'current', 'params', 'result'):
                with self.subTest(field=name):
                    original = getattr(s, name)
                    self.assertIs(getattr(w, name), original)
                    token = object()
                    setattr(w, name, token)
                    self.assertIs(getattr(s, name), token)
                    setattr(s, name, original)
                    self.assertIs(getattr(w, name), original)
        finally:
            w.close()
            QThreadPool.globalInstance().waitForDone(10000)
            w.deleteLater()
