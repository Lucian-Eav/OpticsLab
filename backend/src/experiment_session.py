"""Experiment state and acquisition contexts, independent of the desktop UI."""

from dataclasses import dataclass

from . import guide_catalog, polar_catalog
from .experiments import surface_workshop


@dataclass(frozen=True)
class AdjustOutcome:
    changed: bool
    invalidated: tuple[str, ...] = ()
    next_view: str | None = None
    cleared_result: bool = False


class ExperimentSession:
    def __init__(self):
        self.values = {}
        self.last = {}
        self.ev = 0.0
        self.camera_exposures = {}
        self.sensor_noise = True
        self.ring_records = ()
        self.white_scan = None
        self.holograms = {}
        self.painted_mask = None
        self.polar_records = {}
        self.theme = self.current = self.params = self.result = None
        self.revision = 0

    def select(self, theme, experiment=None):
        self.theme = theme
        self.current = experiment or self.last.get(theme.key, theme.experiments[0])
        key = self.current.key
        self.ev = self.camera_exposures.get(key, 2.0 if key == 'window' else 0.0)
        self.last[theme.key] = self.current
        self.params = self.values.setdefault(key, self.current.defaults())
        self.result = None
        return self.current

    def set_exposure(self, value):
        self.ev = value
        if self.current is not None:
            self.camera_exposures[self.current.key] = value

    def set_noise(self, enabled):
        self.sensor_noise = bool(enabled)

    def adjust(self, key, value) -> AdjustOutcome:
        lab_key = self.current.key
        changed = self.params[key] != value
        invalidated = ()
        if changed:
            if lab_key == 'wedge' and key in ('mode', 'sample', 'w'):
                self.clear_rings()
                invalidated = ('rings',)
            elif lab_key == 'whitescan' and key in ('sample', 'band'):
                self.white_scan = None
                invalidated = ('white_scan',)
            elif lab_key in polar_catalog.ACTION_LABS and key in polar_catalog.ACTION_LABS[lab_key].RESET_KEYS[lab_key]:
                self.polar_records.pop(lab_key, None)
                invalidated = ('polar',)
        self.params[key] = value
        if lab_key == 'hologram' and key == 'stage':
            self.result = None
            return AdjustOutcome(changed, invalidated, 'analysis' if int(value) == 1 else 'camera', True)
        return AdjustOutcome(changed, invalidated)

    def record_ring(self):
        self.ring_records = surface_workshop.record_ring(self.params, self.ring_records)
        return self.ring_records

    def clear_rings(self):
        self.ring_records = ()

    def acquire_white_scan(self):
        self.white_scan = surface_workshop.acquire_whitescan(self.params)
        return self.white_scan

    def set_painted_mask(self, mask):
        self.painted_mask = mask.copy()

    def record_hologram(self, expose_fn):
        from .experiments import holography

        pixels = expose_fn(holography.live(self.params), self.ev, self.sensor_noise)
        shot = holography.record(self.params, pixels)
        self.holograms[int(self.params['slot'])] = shot
        return shot

    def record_polar_action(self, action):
        key = self.current.key
        state = polar_catalog.ACTION_LABS[key].act(key, action, self.params, self.polar_records.get(key))
        self.polar_records[key] = state
        return state

    def polar_feedback(self):
        state = self.polar_records.get(self.current.key) or {}
        return state.get('note') or state.get('message') or ''

    def acquisition_status(self) -> tuple[str, str] | None:
        if self.current is None:
            return None
        key, values = self.current.key, self.params
        if key == 'wedge':
            if int(values['mode']) != 2:
                return None
            if self.ring_records:
                return '暗环采集', f'已记录 {len(self.ring_records)} 级暗环（可继续记录或清除）'
            return '暗环采集', '未记录暗环 · 调整标尺后点击「记录此级暗环」'
        if key == 'aperturefield':
            if self.painted_mask is not None:
                return '自由绘制孔径', '已载入自定义绘制掩模（点击「绘制孔径…」可编辑）'
            return '自由绘制孔径', '未绘制自定义掩模 · 使用参数化孔径或点击「绘制孔径…」'
        if key == 'hologram':
            cur = ('A', 'B')[int(values['slot'])]
            names = [name for slot, name in enumerate(('A', 'B')) if slot in self.holograms]
            if names:
                return '全息底片', f"已曝光底片：{' / '.join(names)} · 当前槽位 {cur}"
            return '全息底片', f'底片 A/B 均未曝光 · 当前槽位 {cur}'
        if key == 'whitescan':
            if self.white_scan is not None:
                return '白光轴向扫描', '已完成轴向序列采集 · 可切换至「重建表面」查看'
            return '白光轴向扫描', '尚未采集轴向序列 · 点击「采集轴向序列并重建」'
        if key == 'polarimeter':
            channels = (self.polar_records.get(key) or {}).get('channels', {})
            recorded = list(channels)
            if recorded:
                return '六态检偏记录', f"已采集 {len(recorded)}/6 通道（{' '.join(recorded)}）"
            return '六态检偏记录', '已采集 0/6 通道 · 选定 H/V/D/A/R/L 后点击「记录当前通道」'
        if key == 'compensator':
            if not bool(values.get('mode')):
                return None
            state = self.polar_records.get(key) or {}
            have = []
            if 'x0' in state:
                have.append(f"空架 {state['x0']:+.2f} mm")
            if 'x1' in state:
                have.append(f"插片 {state['x1']:+.2f} mm")
            if have:
                return '巴比涅消光记录', '已记录：' + ' · '.join(have)
            return '巴比涅消光记录', '未记录暗点 · 调至消光后分别记录空架与插片位置'
        if key == 'rotation':
            state = self.polar_records.get(key) or {}
            observations, nulls = state.get('observations', {}), state.get('nulls', {})
            if observations or nulls:
                return '旋光消光刻度', f'已记录 {len(observations)} 组刻度（校准/盲样 {len(nulls)} 项）'
            return '旋光消光刻度', '尚未记录消光刻度 · 调暗后点击「记录当前消光刻度」'
        if key == 'lcdpixel':
            state = self.polar_records.get(key) or {}
            scans = len(state.get('scans', {}))
            singles = len(state.get('singles', {}))
            writes = len(state.get('pixels', state.get('edits', {})))
            if scans or singles or writes:
                return '液晶实测数据', f'扫描曲线 {scans} 条 · 单点 {singles} 处 · 写入像素 {writes} 个'
            return '液晶实测数据', '未采集实测曲线 · 可采集 0–6 V 扫描或记录单点亮度'
        return None

    def solve_inputs(self):
        inputs = self.params.copy()
        key = self.current.key
        if key in polar_catalog.ACTION_LABS:
            inputs['_state'] = self.polar_records.get(key)
        elif key == 'wedge':
            inputs['_rings'] = self.ring_records
        elif key == 'whitescan':
            inputs['_white_scan'] = self.white_scan
        elif key == 'hologram':
            inputs['_shot'] = self.holograms.get(int(inputs['slot']))
        elif key == 'aperturefield' and self.painted_mask is not None:
            inputs['_mask'] = self.painted_mask
        return inputs

    def solve(self):
        self.result = self.current.solve(self.solve_inputs())
        self.revision += 1
        return self.result

    def bench_setup(self):
        setup = self.params.copy()
        key = self.current.key
        if key in polar_catalog.ACTION_LABS:
            setup['_state'] = self.polar_records.get(key)
        elif key == 'hologram' and setup['stage'] > 0:
            shot = self.holograms.get(int(setup['slot']))
            setup['_empty'] = shot is None
            if shot is not None:
                setup.update(w=shot.wavelength, angle=shot.angle, shutter=shot.shutter, sample=shot.sample)
        return setup

    def camera_context(self):
        key = self.current.key
        wavelength = self.params.get('w', polar_catalog.FIXED_NM.get(key))
        stored = False
        if key == 'michelsonlab' and self.params['source'] == 2:
            wavelength = 589.3
        elif key == 'hologram' and self.params['stage']:
            shot = self.holograms.get(int(self.params['slot']))
            stored = shot is None or self.params['stage'] == 1
            if shot is not None:
                wavelength = shot.wavelength
        return stored, wavelength

    def enabled_controls(self, enabled_map):
        key, v = self.current.key, self.params
        if key == 'pulse':
            return {'gvd': v['medium'] == 1}
        if key == 'fdtd':
            return ({k: v['layers'] > 0 for k in ('layer_x', 'material', 'n1', 'd1')}
                    | {k: v['layers'] == 2 for k in ('n2', 'd2')})
        if key == 'dipole':
            return {'axis': v['mode'] == 0}
        return {k: bool(on) for k, on in enabled_map[key](v).items()} if key in enabled_map else {}

    def choose_scan_knob(self, scan_keys):
        key = scan_keys.get(self.current.key)
        if callable(key):
            key = key(self.params)
        if self.current.key == 'ftir':
            key = 'gap' if self.params['mode'] else 'probe'
        knobs = self.current.knobs
        return next((k for k in knobs if k.key == key), next(k for k in knobs if not k.choices))

    @staticmethod
    def lookup_note(note, themes):
        return next(((t, e) for t in themes for e in t.experiments if e.key == note['id']), (None, None))

    def restore_note(self, note, themes):
        theme, experiment = self.lookup_note(note, themes)
        if experiment is not None:
            vals = experiment.defaults()
            saved = note['params']
            for k in experiment.knobs:
                value = saved.get(k.key)
                if isinstance(value, (float, int)) and k.low <= value <= k.high:
                    vals[k.key] = int(value) if k.choices else value
            guide_catalog.restore_legacy_settings(experiment.key, saved, vals)
            self.values[experiment.key] = vals
        return theme, experiment
