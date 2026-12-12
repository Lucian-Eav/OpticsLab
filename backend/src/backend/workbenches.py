"""HTTP adapters for the independent workbenches; physics stays in native models."""
import asyncio
import base64
from dataclasses import asdict
import json
import os
from pathlib import Path
from threading import Lock

import numpy as np
from fastapi import APIRouter, HTTPException

from .. import (VERSION, assistant_bench, assistant_optics, axis_backends, axis_model, axis_paraxial,
                axis_wave, local_model, ray_model, ray_trace, space_model, space_recipes, space_solver)
from ..assistant_runtime import LocalAssistant
from ..catalog_index import ACTIVE_COUNT, CATALOG, DOMAINS, RETIRED_KEYS
from ..experiment_session import ExperimentSession
from ..experiments import THEMES

router = APIRouter(prefix='/api')

SHELVES = {
    '常用器件': ('source', 'mirror', 'splitter', 'lens', 'phase_plate', 'camera', 'probe'),
    '孔径与衍射': ('aperture', 'object', 'slit', 'double_slit', 'grating', 'zone_plate', 'disk_stop'),
    '光谱与偏振': ('bandpass', 'nd_filter', 'polarizer', 'waveplate', 'rotator'),
    '薄膜与芯片': ('film_stack', 'air_gap', 'interface', 'directional_coupler', 'ring_chip'),
}
TIPS = {
    'ray': '单条有向光线，方向角从 +X 轴逆时针计量。',
    'point': '光线从同一点发出。可调发散全角和采样光线数。',
    'beam': '在指定束宽内均匀发出相互平行的光线。',
    'mirror': '两面均反射。方向角指定镜面的法线。',
    'lens': '理想近轴薄透镜。正焦距会聚，负焦距发散，方向角指定光轴。',
    'slab': '两面平行的均匀玻璃。方向角指定厚度方向，环境为空气。',
    'prism': '等腰三角形玻璃。方向角从底边指向顶点，环境为空气。',
    'screen': '吸收到达屏面的光线，沿屏面读出相对中心的位置。',
}


def _pack_detector(intensity, extent_mm, wavelength_nm=532.0):
    if intensity is None:
        return None
    arr = np.asarray(intensity, dtype=np.float32)
    peak = float(arr.max()) if arr.size else 0.0
    row = arr[arr.shape[0] // 2] if arr.shape[0] else np.empty(0, dtype=np.float32)
    profile = np.clip(row / peak, 0, 1) if peak > 0 else np.zeros_like(row)
    disp = arr
    if max(arr.shape) > 320:
        indices = [np.linspace(0, n - 1, min(n, 320)).round().astype(int) for n in arr.shape]
        disp = arr[np.ix_(*indices)]
    disp = np.ascontiguousarray(disp, dtype='<f4')
    return dict(shape=list(disp.shape), full_shape=list(arr.shape), peak=peak, extent_mm=float(extent_mm),
                wavelength_nm=float(wavelength_nm), data_f32_b64=base64.b64encode(disp.tobytes()).decode('ascii'),
                profile=profile.tolist())


def _classify_space_diagnostic(scene, result):
    if result.intensity is not None and result.arrivals > 0:
        return 'hit', ''
    unsupported = ('暂不支持', '尚不能', '超出', '采样', '近轴', '正入射', '空气环境', '不一致', '无法分辨', '最小')
    message = result.message or ''
    if result.intensity is None and (result.arrivals > 0 or any(k in message for k in unsupported)):
        return 'unsupported', '当前物理模型不支持该组合或超出采样预算，请参考求解器诊断调整光路参数。'
    text = ' '.join((*result.diagnostics, message))
    if result.arrivals == 0 and any(k in text for k in ('背面', '侧壁', '边框')):
        return 'back_or_blocked', '光束击中相机背面、侧壁或外壳边框；请翻转相机偏航角 180° 或调整法线迎向入射光。'
    kinds = {e.kind for e in scene.elements}
    if 'source' not in kinds:
        return 'missed', '台面尚无光源，请先从左侧器件库添加光源。'
    if not kinds.intersection(('camera', 'probe')):
        return 'missed', '台面尚无相机或透射观察面，请添加探测器件以读取光强。'
    return 'missed', '光束未命中当前探测面；可检查器件对准、增大感光面宽度，或在 AI 助手中执行「检查台面 / 一键同轴等高」。'


def _read(model, text):
    if not isinstance(text, str):
        raise HTTPException(400, 'Expected JSON text')
    try:
        return model.from_json(text)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


def _parse_space_scene(payload):
    return _read(space_model.Scene, json.dumps(payload, ensure_ascii=False))


def _parse_axis_bench(payload):
    return _read(axis_model.Bench, json.dumps(payload, ensure_ascii=False))


def _parse_ray_scene(payload):
    return _read(ray_model.Scene, json.dumps(payload, ensure_ascii=False))


def _dump_space(scene):
    return json.loads(scene.to_json())


def _dump_axis(bench):
    return json.loads(bench.to_json())


def _dump_ray(scene):
    return json.loads(scene.to_json())


def _document(field, model):
    text = model.to_json()
    return {field: json.loads(text), 'json_text': text}


_MAX_NOTE_CHARS = 4 * 1024 * 1024
_NOTE_ERROR = '记录格式无法识别'


def _observations_path() -> Path:
    override = os.environ.get('OPTICSLAB_OBSERVATIONS_PATH')
    if override:
        return Path(override)
    if os.name == 'nt':
        base = Path(os.environ.get('APPDATA') or Path.home() / 'AppData' / 'Roaming')
    else:
        base = Path.home() / '.local' / 'share'
    return base / 'OpticsLab' / 'observations.json'


def _validate_note(note, *, preview=False):
    if (not isinstance(note, dict) or not isinstance(note.get('params'), dict)
            or not isinstance(note.get('id'), str)
            or not all(isinstance(note.get(k, '' if preview else None), str) for k in ('date', 'name', 'text'))):
        raise HTTPException(400, _NOTE_ERROR)


def _format_observation_entries(raw_entries: list) -> list[dict]:
    entries = []
    for index in reversed(range(len(raw_entries))):
        note = raw_entries[index]
        _validate_note(note)
        _, exp = ExperimentSession.lookup_note(note, THEMES)
        entry = CATALOG.get(exp.key) if exp else None
        parts = []
        if exp is not None:
            for knob in exp.knobs:
                val = note['params'].get(knob.key, knob.initial)
                if type(val) in (int, float) and knob.low <= val <= knob.high:
                    display = knob.choices[int(val)] if knob.choices else f'{val:g} {knob.unit}'.strip()
                    parts.append(dict(key=knob.key, label=knob.label, display=display))
        entries.append(dict(index=index, note=note, known=exp is not None,
                            domain=entry.domain if entry else '', sub_category=entry.sub_category if entry else '',
                            archived=entry.archived if entry else False,
                            experiment_name=exp.name if exp else note['name'], formatted_params=parts))
    return entries


def _parse_observations_text(text):
    if not isinstance(text, str) or len(text) > _MAX_NOTE_CHARS:
        raise HTTPException(400, _NOTE_ERROR)
    try:
        notes = json.loads(text)
        if not isinstance(notes, list):
            raise ValueError
        # The original notes travel in the response and must be representable as UTF-8 JSON.
        json.dumps(notes, ensure_ascii=False, allow_nan=False).encode('utf-8')
    except (ValueError, RecursionError) as exc:
        raise HTTPException(400, _NOTE_ERROR) from exc
    return _format_observation_entries(notes)


@router.get('/projects/summary')
def project_summary():
    path = _observations_path()
    return dict(version=VERSION, experiment_count=ACTIVE_COUNT, domain_count=len(DOMAINS),
                archived_count=len(RETIRED_KEYS), total_experiment_count=len(CATALOG),
                observations_path=str(path), observations_exists=path.is_file(), fallback_available=True)


@router.get('/projects/observations')
def project_observations():
    path = _observations_path()
    try:
        with path.open('r', encoding='utf-8-sig', newline='') as stream:
            text = stream.read(_MAX_NOTE_CHARS + 1)
    except FileNotFoundError:
        return dict(path=str(path), exists=False, source='local', entries=[])
    except UnicodeError as exc:
        raise HTTPException(400, _NOTE_ERROR) from exc
    except OSError as exc:
        raise HTTPException(400, f'无法读取实验记录：{exc}') from exc
    return dict(path=str(path), exists=True, source='local', entries=_parse_observations_text(text))


@router.post('/projects/observations/parse')
def parse_observations(body: dict):
    return dict(path='', exists=True, source='uploaded', entries=_parse_observations_text(body.get('json_text')))


@router.post('/projects/observations/preview-restore')
def preview_restore(body: dict):
    note = body.get('note')
    _validate_note(note, preview=True)
    session = ExperimentSession()
    _, exp = session.restore_note(note, THEMES)
    if exp is None:
        raise HTTPException(404, '记录对应的实验专题不存在')
    return dict(key=exp.key, name=exp.name, domain=CATALOG[exp.key].domain, restored_params=dict(session.values[exp.key]))


@router.post('/projects/inspect-document')
def inspect_document(body: dict):
    text = body.get('json_text')
    if not isinstance(text, str) or len(text) > max(space_model.MAX_JSON_CHARS, axis_model.MAX_JSON_CHARS,
                                                    ray_model.MAX_FILE_BYTES):
        raise HTTPException(400, '工程文档过大或内容无效')
    try:
        header = json.loads(text)
    except (ValueError, RecursionError) as exc:
        raise HTTPException(400, '无法读取工程文档 JSON') from exc
    formats = {'opticslab.space': ('space', space_model.Scene, '三维自由台'),
               'opticslab.axis': ('axis', axis_model.Bench, '二维同轴台'),
               'opticslab.rays': ('ray', ray_model.Scene, '几何光学台')}
    fmt = header.get('format') if isinstance(header, dict) else None
    if not isinstance(fmt, str) or fmt not in formats:
        raise HTTPException(400, '无法识别工程文档格式')
    kind, model, title = formats[fmt]
    try:
        scene = model.from_json(text)
    except (ValueError, TypeError, OverflowError) as exc:
        raise HTTPException(400, f'工程文档无效：{exc}') from exc
    return dict(kind=kind, format=fmt, element_count=len(scene.elements), title=getattr(scene, 'title', title),
                **_document('document', scene))


def _chapter_presets(theme):
    extras = {'wave': (space_recipes.FILTER,), 'interface': ('立体折转',),
              'interference': ('双输出干涉仪', space_recipes.LIFT),
              'diffraction': ('折转双缝衍射', '折转成像', '单透镜成像'), 'polarization': ('偏振片与双相机',)}
    covered = [space_recipes.COVERAGE[e.key][1] for e in theme.experiments]
    return list(dict.fromkeys([*filter(None, covered), *extras.get(theme.key, ())]))


def _catalog(model):
    return dict(labels=dict(model.LABELS), presets=list(model.PRESETS), specs={
        kind: [dict(asdict(k), decimals=k.decimals) for k in knobs] for kind, knobs in model.SPECS.items()})


@router.get('/assistant/status')
def assistant_status():
    return dict(model_installed=bool(local_model.installed()))


@router.get('/workbenches/meta')
def metadata():
    return dict(space=dict(_catalog(space_model), shelves=[dict(name=n, kinds=list(k)) for n, k in SHELVES.items()],
                           chapter_presets=[dict(key=t.key, name=t.name, presets=_chapter_presets(t)) for t in THEMES],
                           coverage={k: dict(status=s, preset=p, description=d)
                                     for k, (s, p, d) in space_recipes.COVERAGE.items()}),
                axis=dict(_catalog(axis_model), z_min_mm=axis_model.Z_MIN_MM, z_max_mm=axis_model.Z_MAX_MM),
                ray=dict(kinds=ray_model.KINDS, source_kinds=sorted(ray_model.SOURCE_KINDS),
                         glass_kinds=sorted(ray_model.GLASS_KINDS), parameters={
                             k: dict(label=p.label, minimum=p.minimum, maximum=p.maximum, step=p.step, unit=p.unit)
                             for k, p in ray_model.PARAMETERS.items()}, specific=ray_model.SPECIFIC, tips=TIPS,
                         examples=[dict(key=k, title=v) for k, v in ray_model.EXAMPLES.items()]),
                analysis=[dict(key=b.key, title=b.title, description=b.description, file_filter=b.file_filter,
                               uses_bench=b.uses_bench) for b in axis_backends.registered_backends()],
                assistant=assistant_status())


def _preset(presets, name, field):
    if name not in presets:
        raise HTTPException(404, 'Unknown preset')
    return dict(name=name, **_document(field, presets[name]()))


@router.get('/space/preset/{name}')
def space_preset(name: str):
    return _preset(space_model.PRESETS, name, 'scene')


@router.post('/space/import')
def space_import(body: dict):
    return _document('scene', _read(space_model.Scene, body.get('json_text')))


@router.post('/space/export')
def space_export(body: dict):
    return dict(json_text=_parse_space_scene(body.get('scene')).to_json())


@router.post('/space/place')
def space_place(body: dict):
    scene = _parse_space_scene(body.get('scene'))
    active = next((e for e in scene.elements if e.id == body.get('active_id')), None)
    position = body.get('position')
    if position is not None and (not isinstance(position, list) or len(position) != 3 or
                                 any(type(v) not in (int, float) for v in position)):
        raise HTTPException(400, 'Expected a three-dimensional position')
    if not isinstance(body.get('kind'), str):
        raise HTTPException(400, 'Expected an element kind')
    try:
        added = space_model.placed_element(list(scene.elements), active, body['kind'], position)
        candidate = space_model.Scene((*scene.elements, added))
        return dict(scene=_dump_space(candidate), added_id=added.id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


def _wavelength(model):
    return next((e.params.get('wavelength_nm', 532.) for e in model.elements if e.kind == 'source'), 532.)


def _space_trace(scene, camera_id):
    r = space_solver.trace(scene, camera_id)
    state, hint = _classify_space_diagnostic(scene, r)
    return dict(camera_id=r.camera_id, width_mm=float(r.width_mm), arrivals=int(r.arrivals), power=float(r.power),
                message=r.message, paths_mm=list(map(float, r.paths_mm)), optical_paths_mm=list(map(float, r.optical_paths_mm)),
                diagnostics=list(r.diagnostics), diagnostic_state=state, diagnostic_hint=hint,
                segments=[dict(start=list(map(float, s.start)), end=list(map(float, s.end)), power=float(s.power),
                               start_id=s.start_id, hit_id=s.hit_id, medium_index=float(s.medium_index)) for s in r.segments],
                detector=_pack_detector(r.intensity, r.width_mm, _wavelength(scene)))


@router.post('/space/trace')
async def space_trace(body: dict):
    return await asyncio.to_thread(_space_trace, _parse_space_scene(body.get('scene')), body.get('camera_id'))


@router.get('/axis/preset/{name}')
def axis_preset(name: str):
    return _preset(axis_model.PRESETS, name, 'bench')


@router.post('/axis/import')
def axis_import(body: dict):
    return _document('bench', _read(axis_model.Bench, body.get('json_text')))


@router.post('/axis/export')
def axis_export(body: dict):
    return dict(json_text=_parse_axis_bench(body.get('bench')).to_json())


def _axis_solve(bench, camera_id):
    r = axis_wave.solve_wave(bench, camera_id)
    focus = axis_paraxial.focus_image(bench, camera_id)
    return dict(camera_id=r.camera_id, extent_mm=float(r.extent_mm), transmission=float(r.transmission),
                message=r.message, focus=dict(z_mm=float(focus[0]), magnification=float(focus[1])) if focus else None,
                detector=_pack_detector(r.intensity, r.extent_mm, _wavelength(bench)))


@router.post('/axis/solve')
async def axis_solve(body: dict):
    return await asyncio.to_thread(_axis_solve, _parse_axis_bench(body.get('bench')), body.get('camera_id'))


@router.get('/ray/example/{key}')
def ray_example(key: str):
    try:
        scene = ray_model.example(key)
    except KeyError as exc:
        raise HTTPException(404, 'Unknown example') from exc
    return dict(key=key, **_document('scene', scene))


@router.post('/ray/import')
def ray_import(body: dict):
    return _document('scene', _read(ray_model.Scene, body.get('json_text')))


@router.post('/ray/export')
def ray_export(body: dict):
    return dict(json_text=_parse_ray_scene(body.get('scene')).to_json())


@router.post('/ray/trace')
def trace_rays(body: dict):
    def xy(p):
        return [float(p.real), float(p.imag)]

    scene = _parse_ray_scene(body.get('scene'))
    tr = ray_trace.trace(scene)
    return dict(emitted=int(tr.emitted), truncated=int(tr.truncated), tir=int(tr.tir),
                segments=[dict(start=xy(s.start), end=xy(s.end), source=s.source, event=s.event, target=s.target)
                          for s in tr.segments], extensions=[[xy(a), xy(b)] for a, b in tr.extensions],
                screen_hits={k: list(map(float, v)) for k, v in tr.screen_hits.items()},
                geometries={e.id: list(map(xy, ray_trace.geometry(e))) for e in scene.elements})


@router.post('/analysis/run')
async def analysis_run(body: dict):
    backend = next((b for b in axis_backends.registered_backends() if b.key == body.get('backend_key')), None)
    if backend is None:
        raise HTTPException(404, 'Unknown analysis backend')
    if backend.uses_bench:
        bench = axis_model.imaging() if body.get('bench') is None else _parse_axis_bench(body['bench'])
    else:
        bench = axis_model.Bench()
    lens = body.get('lens_file')
    if lens is not None and not isinstance(lens, str):
        raise HTTPException(400, 'Expected a lens file path')
    request = axis_backends.AnalysisRequest(bench, body.get('camera_id'), Path(lens) if lens else None)
    res = await asyncio.to_thread(backend.calculate, request)
    return dict(key=backend.key, title=res.title, detail=res.detail, metrics=[[str(k), str(v)] for k, v in res.metrics])


_assistant_instance = None
_assistant_lock = Lock()


def _get_assistant():
    global _assistant_instance
    with _assistant_lock:
        if _assistant_instance is None:
            _assistant_instance = LocalAssistant()
        return _assistant_instance


def close_assistant():
    global _assistant_instance
    with _assistant_lock:
        if _assistant_instance is not None:
            _assistant_instance.close()
            _assistant_instance = None


def _inspect(scene, selected, camera):
    result = space_solver.trace(scene, camera)
    return dict(report=assistant_optics.inspect_bench(scene, selected or '', result, camera or ''),
                observation=assistant_bench.detector_reading(result))


@router.post('/assistant/inspect')
async def assistant_inspect(body: dict):
    return await asyncio.to_thread(_inspect, _parse_space_scene(body.get('scene')), body.get('selected_id'), body.get('camera_id'))


@router.post('/assistant/align')
def assistant_align(body: dict):
    try:
        candidate, notes = assistant_optics.align_horizontal(_parse_space_scene(body.get('scene')))
        return dict(scene=_dump_space(candidate), notes=notes)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


def _ask(scene, question, selected, camera, history):
    inspected = _inspect(scene, selected, camera)
    msgs = assistant_bench.messages(question, scene, selected, inspected['observation'], history,
                                    inspected['report'], camera)
    try:
        plan = _get_assistant().complete(msgs)
        if plan.get('tool') == 'inspect':
            return dict(mode='inspect', reply=inspected['report'], proposed_scene=None, notes=[])
        if plan.get('tool') == 'align_horizontal':
            candidate, summary = assistant_optics.align_horizontal(scene)
            return dict(mode='align_horizontal', reply=summary, proposed_scene=_dump_space(candidate), notes=summary.splitlines())
        candidate, notes = assistant_bench.propose(scene, plan, selected)
        return dict(mode='proposal' if notes else 'answer', reply=plan['reply'],
                    proposed_scene=_dump_space(candidate) if notes else None, notes=notes)
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post('/assistant/ask')
async def assistant_ask(body: dict):
    question = body.get('question')
    if not isinstance(question, str) or not question.strip():
        raise HTTPException(400, 'Expected a nonempty question')
    scene = _parse_space_scene(body.get('scene'))
    if not local_model.installed():
        return dict(mode='unavailable', reply='本机尚未安装离线模型文件。你仍可直接使用「检查当前台面」和「一键同轴等高」确定性物理工具。',
                    proposed_scene=None, notes=[])
    history = body.get('history')
    if history is not None and not isinstance(history, list):
        raise HTTPException(400, 'Expected a history list')
    return await asyncio.to_thread(_ask, scene, question.strip(), body.get('selected_id'), body.get('camera_id'), history or [])
