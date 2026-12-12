"""Measured free-bench geometry; no preset lookup or generated coordinates."""
from collections import Counter
from dataclasses import replace
import math

import numpy as np

from .space_model import LABELS, Scene, frame, validate


STRAIGHT = {'source', 'aperture', 'lens', 'object', 'slit', 'double_slit', 'phase_plate',
            'grating', 'bandpass', 'nd_filter', 'polarizer', 'waveplate', 'rotator',
            'zone_plate', 'disk_stop', 'probe', 'camera', 'film_stack'}


def _names(scene):
    counts = Counter()
    names = {}
    for e in scene.elements:
        counts[e.kind] += 1
        names[e.id] = f'{LABELS[e.kind]} {counts[e.kind]}'
    return names


def _axes(source):
    yaw = math.radians(source.yaw_deg)
    return np.array([math.cos(yaw), math.sin(yaw), 0.]), np.array([-math.sin(yaw), math.cos(yaw), 0.])


def _fmt(v):
    return '0' if abs(v) < 5e-6 else f'{v:.5g}'


def _xyz(p):
    return '(' + ', '.join(_fmt(k) for k in p) + ')'


def inspect_bench(scene, selected='', result=None, camera_id=''):
    names = _names(scene)
    source = next((e for e in scene.elements if e.kind == 'source'), None)
    if not names:
        return '台面为空；可先放置光源、小孔和相机。'
    rows = []
    if source:
        axis, side = _axes(source)
        rows.append(f'光源中心 {_xyz(source.position)} mm，偏航 {_fmt(source.yaw_deg)}°、俯仰 {_fmt(source.pitch_deg)}°。'
                    '以下侧偏和高差相对光源的水平方向；折转后以实际追迹为准。')
    else:
        rows.append('没有光源，无法确定入射轴。')
    for e in scene.elements:
        if e is source:
            continue
        row = names[e.id] + ('（选中）' if e.id == selected else '') + f'：中心 {_xyz(e.position)} mm'
        if source:
            off = np.subtract(e.position, source.position)
            row += f'，轴向 {_fmt(off @ axis)}、侧偏 {_fmt(off @ side)}、高差 {_fmt(off[2])} mm'
        rows.append(row + f'；偏航/俯仰/滚转 {_xyz((e.yaw_deg, e.pitch_deg, e.roll_deg))}°。')
    if result is None or (camera_id and result.camera_id != camera_id):
        rows.append('当前配置尚无已完成的追迹读数。')
    else:
        cam = names.get(result.camera_id, '未选探测面')
        if result.intensity is not None:
            rows.append(f'{cam}：到达 {result.arrivals} 路，探测功率 {result.power:.5g} P₀。')
        if result.message:
            rows.append(result.message)
        edges = list(dict.fromkeys((s.start_id, s.hit_id) for s in result.segments))
        if edges:
            rows.append('几何引导线（命中外壳不代表感光）：' + '；'.join(names[a] + ' → ' + names.get(b, '离开光路') for a,b in edges[:24])
                        + ('；其余段略' if len(edges) > 24 else ''))
        detector = next((e for e in scene.elements if e.id == result.camera_id), None)
        if detector and result.routes:
            seg = result.routes[0][-1]
            d = np.subtract(seg.end, seg.start)
            angle = math.degrees(math.acos(np.clip(d @ frame(detector)[2] / np.linalg.norm(d), -1., 1.)))
            rows.append(f'第一条到达路径与探测面正入射方向的夹角：{_fmt(angle)}°。')
    return '\n'.join(rows)


def align_horizontal(scene):
    sources = [e for e in scene.elements if e.kind == 'source']
    if len(sources) != 1 or len(scene.elements) < 2:
        raise ValueError('同轴等高需要一个光源和至少一个待对齐的元件。')
    unsupported = list(dict.fromkeys(LABELS[e.kind] for e in scene.elements if e.kind not in STRAIGHT))
    if unsupported:
        raise ValueError('台面包含' + '、'.join(unsupported) + '，可能有折转或多个端口。请指定要调整的光路段；整桌对齐会破坏现有布局。')
    source = sources[0]
    if abs(math.cos(math.radians(source.pitch_deg))) < 1e-6:
        raise ValueError('光源竖直，水平投影没有确定的方向。请先设定光源的水平方向。')
    axis, side = _axes(source)
    names = _names(scene)
    stations, parts, notes = [], [], []
    for e in scene.elements:
        d = np.subtract(e.position, source.position)
        station = d @ axis
        if e is not source and station <= 1e-6:
            raise ValueError(names[e.id] + '不在光源水平投影的前方，请先指定传播方向。')
        stations.append((station, e.kind))
        pos = tuple(float(v) for v in np.asarray(source.position) + station * axis)
        if np.linalg.norm(np.subtract(pos, e.position)) < 1e-9:
            pos = e.position
        new = replace(e, position=pos, yaw_deg=source.yaw_deg, pitch_deg=0.,
                      roll_deg=0. if e.kind == 'camera' else e.roll_deg)
        parts.append(new)
        if new != e:
            note = names[e.id] + f'：侧偏 {_fmt(d @ side)} → 0 mm，高差 {_fmt(d[2])} → 0 mm'
            for label, before, after in [('偏航', e.yaw_deg, new.yaw_deg), ('俯仰', e.pitch_deg, 0), ('滚转', e.roll_deg, new.roll_deg)]:
                if before != after:
                    note += f'，{label} {_fmt(before)} → {_fmt(after)}°'
            notes.append(note)
    stations.sort()
    if any(b[0]-a[0] < 1e-5 for a,b in zip(stations, stations[1:])):
        raise ValueError('两个元件投影到同一轴向位置。请先分开它们，避免对齐后重叠。')
    if any(kind == 'camera' for _,kind in stations[:-1]):
        raise ValueError('吸收式相机后还有元件，可能是多条支路。请先选定单条直通光路。')
    candidate = Scene(tuple(parts))
    validate(candidate)
    return candidate, '\n'.join(notes)
