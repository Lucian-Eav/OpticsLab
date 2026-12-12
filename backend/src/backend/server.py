"""Local OpticsLab sidecar. Launch with python -m src.backend.server."""

import argparse
import asyncio
import hmac
import os
import socket
from contextlib import asynccontextmanager
from dataclasses import asdict

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import numpy as np
import uvicorn
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from PyQt5.QtGui import QColor
from PyQt5 import sip
from PyQt5.QtWidgets import QApplication

from .. import VERSION, diffraction_catalog, guide_catalog, interference_catalog, polar_catalog
from ..catalog_index import ACTIVE_COUNT, CATALOG, DOMAINS, SUBCATEGORIES, experiments_by_domain, search_experiments
from ..experiment_session import ExperimentSession
from ..experiments import THEMES
from ..experiments.propagation_studio import default_paint_mask
from ..interface_catalog import INTERFACE_ENABLED, INTERFACE_PRESETS, INTERFACE_SCAN, INTERFACE_VIEWS
from ..lessons import LESSONS
from ..lesson_notes.geometric_reading import PRESETS as GEOMETRIC_PRESETS, SCAN_KEYS as GEOMETRIC_SCAN_KEYS
from ..lesson_notes.gaussian_laser_reading import PRESETS as GAUSSIAN_LASER_PRESETS, SCAN_KEYS as GAUSSIAN_LASER_SCAN_KEYS
from ..lesson_notes.light_matter_pack2_reading import PRESETS as LIGHT_MATTER_PACK2_PRESETS, SCAN_KEYS as LIGHT_MATTER_PACK2_SCAN_KEYS
from ..lesson_notes.dispersion_pack2_reading import PRESETS as DISPERSION_PACK2_PRESETS, SCAN_KEYS as DISPERSION_PACK2_SCAN_KEYS
from ..lesson_notes.fourier_polar_pack3_reading import PRESETS as FOURIER_POLAR_PACK3_PRESETS, SCAN_KEYS as FOURIER_POLAR_PACK3_SCAN_KEYS
from ..lesson_notes.instruments_pack3_reading import PRESETS as INSTRUMENTS_PACK3_PRESETS, SCAN_KEYS as INSTRUMENTS_PACK3_SCAN_KEYS
from ..param_hints import hint_for
from ..views.bench_payload import BenchPayloadBuilder
from ..views.bench_scenes import wavelength_colour
from ..views.brand import ASSETS
from ..views.camera import IMAGE_PLANES, expose
from ..views.domain_art import DOMAIN_ARTWORKS
from ..views.sampling import srgb_bytes
from ..wave_catalog import WAVE_PRESETS
from .analysis_studio import router as analysis_router
from .protocol import pack_binary_frame
from .workbenches import close_assistant, router as workbenches_router

REGISTRY = {exp.key: (theme, exp) for theme in THEMES for exp in theme.experiments}
PRESETS = WAVE_PRESETS | INTERFACE_PRESETS | GEOMETRIC_PRESETS | GAUSSIAN_LASER_PRESETS
PRESETS.update(LIGHT_MATTER_PACK2_PRESETS)
PRESETS.update(DISPERSION_PACK2_PRESETS)
PRESETS.update(FOURIER_POLAR_PACK3_PRESETS)
PRESETS.update(INSTRUMENTS_PACK3_PRESETS)
ENABLED = dict(INTERFACE_ENABLED)
DEFAULT_VIEWS = dict.fromkeys(('fdtd', 'pulse', 'beats'), 'analysis') | INTERFACE_VIEWS
SCAN_KEYS = dict(INTERFACE_SCAN, wave='phase', material='freq', rayleigh='w', interface='angle',
                 film='d', double='d', michelson='move', newton='gap', fp='gap', fresnel='z',
                 grating='count', airy='s', abbe='cut', waveplate='axis', crystal='theta',
                 **dict.fromkeys(('beats', 'pulse', 'fdtd', 'standing', 'sphere', 'oscillator'), 'time'),
                 dipole='axis')
SCAN_KEYS.update(GEOMETRIC_SCAN_KEYS)
SCAN_KEYS.update(GAUSSIAN_LASER_SCAN_KEYS)
SCAN_KEYS.update(LIGHT_MATTER_PACK2_SCAN_KEYS)
SCAN_KEYS.update(DISPERSION_PACK2_SCAN_KEYS)
SCAN_KEYS.update(FOURIER_POLAR_PACK3_SCAN_KEYS)
SCAN_KEYS.update(INSTRUMENTS_PACK3_SCAN_KEYS)
for catalog in (interference_catalog, diffraction_catalog, polar_catalog, guide_catalog):
    PRESETS.update(catalog.PRESETS)
    ENABLED.update(catalog.ENABLED)
    DEFAULT_VIEWS.update(catalog.VIEWS)
    SCAN_KEYS.update(catalog.SCAN_KEYS)

_qt = None
_connections = 0


def _ensure_qt():
    global _qt
    if QApplication.instance() is None:
        _qt = QApplication(['opticslab-backend'])


def _describe(theme, exp):
    entry = CATALOG[exp.key]
    return dict(key=exp.key, name=exp.name, theme=theme.key, domain=entry.domain,
                sub_category=entry.sub_category, archived=entry.archived,
                summary=entry.summary, phenomena=entry.phenomena, aliases=entry.aliases,
                has_camera=exp.key in IMAGE_PLANES, default_view=DEFAULT_VIEWS.get(exp.key, 'bench'),
                presets=[title for title, _ in PRESETS.get(exp.key, ())],
                knobs=[dict(asdict(k), decimals=k.decimals, hint=hint_for(exp.key, k)) for k in exp.knobs])


def _select(session, key):
    if not isinstance(key, str) or key not in REGISTRY:
        raise ValueError('Unknown experiment')
    session.select(*REGISTRY[key])


def _action(session, message):
    key = session.current.key
    action = message.get('action')
    if key == 'wedge' and action == 'record_ring':
        session.record_ring()
    elif key == 'wedge' and action == 'clear_rings':
        session.clear_rings()
    elif key == 'whitescan' and action == 'acquire_white_scan':
        session.acquire_white_scan()
    elif key == 'hologram' and action == 'record_hologram':
        session.record_hologram(expose)
    elif key == 'aperturefield' and action == 'set_painted_mask':
        mask = np.asarray(message['mask'], dtype=float)
        if 'shape' in message:
            shape = message['shape']
            if (not isinstance(shape, list) or len(shape) != 2 or
                    any(type(n) is not int or n <= 0 for n in shape) or
                    shape[0] * shape[1] != mask.size):
                raise ValueError('Invalid painted mask shape')
            if mask.ndim == 1:
                mask = mask.reshape(shape)
            elif tuple(shape) != mask.shape:
                raise ValueError('Painted mask shape mismatch')
        if mask.ndim != 2 or not mask.size or not np.isfinite(mask).all():
            raise ValueError('Expected a nonempty finite 2D painted mask')
        session.set_painted_mask(np.clip(mask, 0.0, 1.0))
        if message.get('select_freehand', True):
            knob = next(k for k in session.current.knobs if k.key == 'shape')
            session.adjust('shape', knob.choices.index('自由绘制'))
    elif key in polar_catalog.ACTION_LABS and action == 'polar':
        session.record_polar_action(message['polar_action'])
    else:
        raise ValueError('Action unavailable for current experiment')


def _snapshot(s):
    key = s.current.key
    return dict(key=key, revision=s.revision, params=s.params.copy(), readings=s.result.readings,
                scale=s.result.scale, acquisition_status=s.acquisition_status(),
                white_scan_ready=s.white_scan is not None, hologram_slots=sorted(map(int, s.holograms)),
                ring_count=len(s.ring_records),
                enabled_controls=s.enabled_controls(ENABLED), scan_knob=s.choose_scan_knob(SCAN_KEYS).key,
                ev=s.ev, sensor_noise=s.sensor_noise, has_camera=key in IMAGE_PLANES,
                default_view=DEFAULT_VIEWS.get(key, 'bench'), polar_feedback=s.polar_feedback())


def _camera(s):
    panel = s.result.panels[IMAGE_PLANES[s.current.key]]
    stored, wavelength = s.camera_context()
    signal = panel.data if stored else expose(panel.data, s.ev, s.sensor_noise)
    linear = signal[::-1]
    saturated = signal == 1
    if panel.palette == 'rgb':
        saturated = saturated.any(axis=2)
    else:
        tint = np.array(QColor(wavelength_colour(wavelength)).getRgb()[:3]) / 255
        linear = linear[..., None] * tint ** 2.2
    rgb = srgb_bytes(linear)
    return (dict(stored=stored, wavelength=wavelength, clipped=float(saturated.mean() * 100),
                 shape=rgb.shape, blob='camera'), rgb.tobytes())


class FrameBuilder:
    def __init__(self):
        self.bench = BenchPayloadBuilder()
        self.known_ids = set()
        self.fields = {}
        self.blobs = []

    def refresh(self, s):
        blobs = []

        def array(name, values):
            blobs.append((name, np.asarray(values, dtype='<f4').tobytes()))
            return name

        tr = s.result.trace
        trace = dict(vars(tr))
        trace['x_blob'] = array('trace.x', trace.pop('x'))
        trace['curves'] = [dict(name=name, blob=array(f'curve.{i}', y))
                           for i, (name, y) in enumerate(tr.curves)]
        panels = []
        for i, panel in enumerate(s.result.panels):
            fields = vars(panel).copy()
            data = fields.pop('data')
            panels.append(dict(fields, shape=data.shape, dtype='float32', blob=array(f'panel.{i}', data)))
        _ensure_qt()
        if s.current.key == 'rect_cavity':
            # The desktop volume view has no optical bench. Export its box as
            # twelve edges; the mode, slice position and field panel travel in-frame.
            lengths = [s.params[k] for k in ('Lx', 'Ly', 'Lz')]
            paths = []
            for corner in np.ndindex(2, 2, 2):
                start = np.multiply(corner, lengths)
                for axis in range(3):
                    if corner[axis] == 0:
                        end = start.copy()
                        end[axis] = lengths[axis]
                        paths.append(dict(points=[start, end]))
            scene = self.bench.pack(s.current.key, s.params, dict(parts=[], paths=paths))
        else:
            scene = self.bench.build(s.current.key, s.bench_setup(), s.result)
        self.fields = dict(trace=trace, panels=panels, bench3d=scene)
        self.blobs = blobs

    def encode(self, s, seq, next_view=None, invalidated=()):
        scene = self.fields['bench3d'].copy()
        ids = set()
        for group in ('meshes', 'screens'):
            ids.update(obj['id'] for obj in scene[group])
            scene[group] = [({'id': obj['id']} if obj['id'] in self.known_ids else obj) for obj in scene[group]]
        header = {**self.fields, **_snapshot(s), 'bench3d': scene, 'seq': seq, 'type': 'frame', 'camera': None}
        header.update(next_view=next_view, invalidated=list(invalidated))
        blobs = self.blobs.copy()
        if header['has_camera']:
            header['camera'], pixels = _camera(s)
            blobs.append(('camera', pixels))
        raw = pack_binary_frame(header, blobs)
        self.known_ids = ids
        return raw


def _change(s, msg):
    kind = msg.get('type')
    outcomes = []
    if kind == 'select':
        _select(s, msg.get('key'))
    elif kind == 'restore_note':
        note = msg.get('note')
        if not isinstance(note, dict) or not isinstance(note.get('id'), str) or not isinstance(note.get('params'), dict):
            raise ValueError('Invalid observation note')
        theme, exp = s.restore_note(note, THEMES)
        if exp is None:
            raise ValueError('Unknown experiment in observation note')
        s.select(theme, exp)
    elif s.current is None:
        raise ValueError('Select an experiment first')
    elif kind == 'adjust':
        knob = next((k for k in s.current.knobs if k.key == msg.get('key')), None)
        value = msg.get('value')
        if (knob is None or type(value) not in (int, float) or not knob.low <= value <= knob.high
                or (knob.choices and int(value) != value)):
            raise ValueError('Invalid knob or value')
        outcomes.append(s.adjust(knob.key, int(value) if knob.choices else value))
    elif kind == 'preset':
        options = PRESETS.get(s.current.key, ())
        index = msg.get('index')
        if type(index) is not int or not 0 <= index < len(options):
            raise ValueError('Invalid preset index')
        changes = options[index][1]
        for knob in s.current.knobs:
            outcomes.append(s.adjust(knob.key, changes.get(knob.key, knob.initial)))
    elif kind == 'exposure':
        ev, noise = msg.get('ev', s.ev), msg.get('noise', s.sensor_noise)
        if type(ev) not in (int, float) or not -4 <= ev <= 4 or type(noise) is not bool:
            raise ValueError('Invalid exposure settings')
        s.set_exposure(ev)
        s.set_noise(noise)
    elif kind == 'action':
        _action(s, msg)
    else:
        raise ValueError('Unknown message type')
    next_view = next((o.next_view for o in reversed(outcomes) if o.next_view), None)
    return next_view, list(dict.fromkeys(key for o in outcomes for key in o.invalidated))


async def _serve_socket(ws):
    session, frames = ExperimentSession(), FrameBuilder()
    pending = None
    while True:
        msg = pending
        pending = None
        try:
            if msg is None:
                msg = await ws.receive_json()
            if not isinstance(msg, dict):
                raise ValueError('Expected a JSON object')
            kind = msg.get('type')
            if kind == 'ping':
                await ws.send_json({'type': 'pong'})
                continue
            next_view, invalidated = _change(session, msg)
            if kind in ('select', 'restore_note'):
                frames.known_ids.clear()
            if kind == 'adjust':
                # Drain a bounded burst, preserving ordering around other commands.
                for _ in range(128):
                    try:
                        nxt = await asyncio.wait_for(ws.receive_json(), timeout=.001)
                    except asyncio.TimeoutError:
                        break
                    if not isinstance(nxt, dict) or nxt.get('type') != 'adjust':
                        pending = nxt
                        break
                    view, cleared = _change(session, nxt)
                    next_view = view or next_view
                    invalidated.extend(k for k in cleared if k not in invalidated)
                    msg = nxt
            if kind != 'exposure':
                await asyncio.to_thread(session.solve)
                frames.refresh(session)
            await ws.send_bytes(frames.encode(session, msg.get('seq'), next_view, invalidated))
        except (ValueError, KeyError, TypeError) as exc:
            await ws.send_json(dict(type='error', seq=msg.get('seq') if isinstance(msg, dict) else None,
                                    detail=str(exc)))


def create_app(token: str | None = None):
    secret = os.environ.get('OPTICSLAB_TOKEN') if token is None else token
    @asynccontextmanager
    async def lifespan(app):
        try:
            yield
        finally:
            await asyncio.to_thread(close_assistant)

    app = FastAPI(lifespan=lifespan)
    app.include_router(workbenches_router)
    app.include_router(analysis_router)
    from .copilot import router as copilot_router
    app.include_router(copilot_router)
    session = ExperimentSession()
    lock = asyncio.Lock()

    def authorized(*credentials):
        return not secret or any(hmac.compare_digest(secret.encode(), (v or '').encode()) for v in credentials)

    @app.middleware('http')
    async def authenticate(request: Request, call_next):
        path = request.url.path
        if (path.startswith('/api/') and (request.method, path) != ('GET', '/api/health') and
                not authorized(request.headers.get('X-OpticsLab-Token'), request.query_params.get('token'))):
            return JSONResponse({'detail': 'Unauthorized'}, status_code=401)
        return await call_next(request)

    app.add_middleware(CORSMiddleware, allow_origins=['tauri://localhost', 'http://tauri.localhost'],
                       allow_origin_regex=r'http://(?:localhost|127\.0\.0\.1)(?::[0-9]+)?',
                       allow_methods=['GET', 'POST'], allow_headers=['X-OpticsLab-Token', 'Content-Type'])
    app.mount('/assets', StaticFiles(directory=ASSETS), name='assets')

    @app.get('/api/health')
    async def health():
        return dict(ok=True, version=VERSION, experiments=ACTIVE_COUNT, total_experiments=len(REGISTRY))

    @app.get('/api/catalog')
    async def catalog_index(q: str = '', domain: str | None = None):
        rows = [row for d in ([domain] if domain else DOMAINS) for row in experiments_by_domain(THEMES, d)]
        if q:
            matches = {exp.key for _, _, _, exp, _ in search_experiments(THEMES, q, domain)}
            rows = [row for row in rows if row[3].key in matches]
        return dict(domains=list(DOMAINS), domain_artworks={k: '/assets/domains/' + v for k, v in DOMAIN_ARTWORKS.items()},
                    subcategories={d: list(subs) for d, subs in SUBCATEGORIES.items()},
                    active_count=ACTIVE_COUNT, total_count=len(REGISTRY),
                    archived_experiments=[_describe(theme, exp) for theme, exp in REGISTRY.values() if CATALOG[exp.key].archived],
                    experiments=[_describe(theme, exp) for _, _, theme, exp, _ in rows])

    @app.get('/api/aperture/default-mask')
    async def default_mask():
        mask = default_paint_mask().astype(float)
        return dict(shape=mask.shape, mask=mask.ravel().tolist())

    @app.get('/api/lessons/{key}')
    async def lesson(key: str):
        if key not in REGISTRY:
            raise HTTPException(404, 'Unknown experiment')
        exp = REGISTRY[key][1]
        async with lock:
            readings = session.result.readings if session.current is exp else []
        return dict(asdict(LESSONS[key]), name=exp.name, equation=exp.equation, assumption=exp.assumption,
                    readings=readings)

    async def update(kind, body):
        async with lock:
            try:
                _change(session, {**body, 'type': kind})
            except (KeyError, TypeError, ValueError) as exc:
                raise HTTPException(422, str(exc)) from exc
            await asyncio.to_thread(session.solve)
            return _snapshot(session)

    @app.post('/api/session/select')
    async def select(body: dict):
        return await update('select', body)

    @app.post('/api/session/action')
    async def action(body: dict):
        return await update('action', body)

    @app.websocket('/ws/session')
    async def websocket(ws: WebSocket):
        global _connections, _qt
        await ws.accept()
        if not authorized(ws.query_params.get('token')):
            await ws.close(code=4401)
            return
        _connections += 1
        try:
            await _serve_socket(ws)
        except WebSocketDisconnect:
            pass
        finally:
            _connections -= 1
            if not _connections and _qt is not None:
                sip.delete(_qt)
                _qt = None

    return app


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=0)
    args = parser.parse_args()

    class SidecarServer(uvicorn.Server):
        async def startup(self, sockets=None):
            await super().startup(sockets=sockets)
            if self.started:
                print(f'OPTICSLAB_BACKEND_READY {sockets[0].getsockname()[1]}', flush=True)

    with socket.create_server((args.host, args.port)) as listener:
        SidecarServer(uvicorn.Config(create_app(), access_log=False)).run(sockets=[listener])


if __name__ == '__main__':
    main()
