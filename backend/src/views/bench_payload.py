"""Convert the native optical apparatus to JSON without changing scene units."""

from itertools import count
from math import cos, radians

import numpy as np
from PyQt5.QtCore import QBuffer, QIODevice

from .bench import _same_part
from .bench_parts import part_surfaces
from .bench_scenes import scene_for


def _screen(surface):
    buffer = QBuffer()
    buffer.open(QIODevice.WriteOnly)
    if not surface.image.save(buffer, 'PNG'):
        raise ValueError('Could not encode receiver image')
    return dict(vertices=surface.vertices.tolist(), data_url='data:image/png;base64,' +
                bytes(buffer.data().toBase64()).decode('ascii'))


def _material(s):
    if s.reflective:
        return 'mirror'
    if s.alpha < 220:
        return 'glass'
    return 'metal' if s.gloss >= .5 else 'matte'


def _meshes(faces):
    if not faces:
        return []
    sizes = np.array([len(s.vertices) for s in faces])
    starts = np.cumsum(sizes) - sizes
    pos = np.concatenate([s.vertices for s in faces])
    normals = np.repeat([s.normal for s in faces], sizes, axis=0)
    colors = np.repeat(np.array([s.rgb for s in faces]) / 255., sizes, axis=0)

    # Sort corners by welded position. Accumulate each eligible face once,
    # before triangulation, so fan diagonals never bias the shading.
    quantized = np.round(pos, 8)
    order = np.lexsort(quantized.T)
    points, ordered = quantized[order], normals[order]
    smooth = ordered.copy()
    for offset in range(1, len(order)):
        shared = np.all(points[offset:] == points[:-offset], axis=1)
        if not shared.any():
            break
        eligible = shared & (np.einsum('ij,ij->i', ordered[offset:], ordered[:-offset]) >= cos(radians(42)))
        smooth[offset:][eligible] += ordered[:-offset][eligible]
        smooth[:-offset][eligible] += ordered[offset:][eligible]
    normals[order] = smooth / np.linalg.norm(smooth, axis=1)[:, None]

    buckets = {}
    for start, size, face in zip(starts, sizes, faces):
        bucket = buckets.setdefault((_material(face), face.alpha, face.double), [])
        for j in range(1, size - 1):
            bucket.extend((start, start + j, start + j + 1))
    return [dict(material=kind, alpha=alpha, double=double,
                 positions=pos[idx].round(7).ravel().tolist(),
                 normals=normals[idx].round(7).ravel().tolist(),
                 colors=colors[idx].round(6).ravel().tolist())
            for (kind, alpha, double), idx in buckets.items()]


class BenchPayloadBuilder:
    def __init__(self):
        self.scene = {}
        self._cache_key = None
        self._parts = []
        self._ids = count()

    def build(self, key, params, result):
        return self.pack(key, params, scene_for(key, params, result))

    def pack(self, key, params, scene):
        hue = scene.get('beam_color', '#ffffff')
        previous = self._parts if self._cache_key == (key, hue) else []
        parts, labels, shadows = [], [], []
        for i, part in enumerate(scene['parts']):
            old = previous[i] if i < len(previous) else None
            if old and _same_part(old[0], part):
                parts.append(old)
            else:
                surfaces = part_surfaces(part, hue)
                screens = [_screen(s) for s in surfaces if s.image is not None]
                # A new exposure on the same receiver changes only its pixels.
                shape = {k: v for k, v in part.items() if k != 'texture'}
                if old and ('texture' in part) == ('texture' in old[0]) and _same_part(old[1], shape):
                    meshes = old[2]
                else:
                    meshes = _meshes([s for s in surfaces if s.image is None])
                    for mesh in meshes:
                        mesh['id'] = next(self._ids)
                for screen in screens:
                    screen['id'] = next(self._ids)
                parts.append((part, shape, meshes, screens))
            x, y, z = map(float, part['pos'])
            shadows.append(dict(x=x, y=y, radius=.65 if part['kind'] == 'laser' else .46))
            if part.get('label'):
                dz = .10 if part['kind'] in ('chip', 'ring') else .5 * part.get('height', .8) + .12
                labels.append(dict(pos=[x, y, z + dz], text=part['label']))
        self.scene, self._parts, self._cache_key = scene, parts, (key, hue)
        return dict(meshes=[m for _, _, meshes, _ in parts for m in meshes],
                    screens=[s for _, _, _, screens in parts for s in screens],
                    labels=labels, shadows=shadows,
                    beams=[dict(a=list(b['a']), b=list(b['b']), radius=b.get('radius', .022),
                                spread=b.get('spread', b.get('radius', .022)),
                                color=b.get('color', hue), power=float(b.get('power', 1)))
                           for b in scene.get('beams', [])],
                    paths=[dict(points=np.asarray(p['points']).tolist(), color=p.get('color', hue),
                                width=float(p.get('width', 1.6)), power=float(p.get('power', 1)),
                                flow=bool(p.get('flow', False))) for p in scene.get('paths', [])],
                    handles=[dict(key=k, anchor=list(map(float, pt)), value=float(params[k]),
                                  axis=[float(axis), 0., 0.] if np.isscalar(axis) else list(map(float, axis)))
                             for k, pt, axis in scene.get('handles', [])])


def build_bench_payload(key, params, result):
    return BenchPayloadBuilder().build(key, params, result)
