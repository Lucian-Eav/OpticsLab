"""Native bench layouts for the two calibrated spectrometer experiments."""

import numpy as np

from ..experiments.spectral_workshop import fp_parameters


AXIS = 1.25


def _handle(s, key, pos, direction):
    s.scene.setdefault('handles', []).append((key, pos, direction))


def _dial(s, key, pos, direction, name):
    s.part('marker', pos, name, radius=.068, tone='#e6d5ac')
    _handle(s, key, pos, direction)


def michelsonlab(s, v, result):
    source = int(v['source'])
    if source:
        s.colour = ('#fffaf0', '#ffbc22')[source-1]
        s.scene.update(beam_color=s.colour, wavelength=None if source == 1 else 589.3)
    splitter = (-.20, 0, AXIS)
    fixed = (-.20, -1.84, AXIS)
    coarse_x = 1.62 + 1.45*v['coarse']
    moving = (coarse_x + 1.45e-6*v['fine'], 0, AXIS)
    lens = (-.20, 1.02, AXIS)
    screen = (-.20, 2.13, AXIS)
    lamp = ('单色扩展源', '白光扩展源', '钠双线灯')[source]
    s.part('source', -3.18, lamp, radius=.24)
    s.part('splitter', splitter, '分束板 G₁', yaw=45, width=1.03, height=1.0)
    s.part('sample', (.68, 0, AXIS), '补偿板 G₂', yaw=45, width=.74, height=.76, length=.06)
    s.part('mirror', fixed, '参考镜 M₂', yaw=90, width=1.04, height=1.04)
    s.part('mirror', moving, '平移镜 M₁', yaw=np.degrees(v['tilt']*.001), width=1.08, height=1.08)
    s.part('lens', lens, '傅里叶透镜' if v['plane'] == 0 else '成像镜组', yaw=90, width=.93, height=.93)
    s.screen(screen, result.panels[0], '后焦面' if v['plane'] == 0 else '镜面共轭像', yaw=90,
             width=2.25, height=1.48)
    s.beam(-3.18, splitter, radius=.055)
    for mirror in (fixed, moving):
        s.beam(splitter, mirror, .5, radius=.047)
        s.beam(mirror, splitter, .5, radius=.038)
    s.beam(splitter, lens, .5, radius=.055, spread=.28)
    s.beam(lens, screen, .5, radius=.26, spread=.40)
    _handle(s, 'coarse', moving, 1.45)
    # Separate micrometer and tip/tilt read heads are magnified for picking.
    end = (coarse_x+.32+.00027*v['fine'], -.45, AXIS-.33)
    s.path([(coarse_x-.04, -.45, AXIS-.33), (coarse_x+.72, -.45, AXIS-.33)], '#b7bcc0', width=2)
    _dial(s, 'fine', end, .00027, '细调测微头')
    tilt_dial = (coarse_x, .46, AXIS+.40+.28*v['tilt'])
    _dial(s, 'tilt', tilt_dial, (0, 0, .28), '镜架调倾')
    return '拖动 M₁ 沿导轨粗调，拖动测微头细调，上下拖动镜架调倾。两臂均往返经过分束板。'


def fplab(s, v, result):
    fsr, _, _, split, _ = fp_parameters(v)
    front = -1.11
    rear = front+.39+.49*(v['gap']-.8)
    s.part('source', -3.17, '同步扫频双线源' if v['double'] else '可调频单线源', radius=.24)
    # Two transmissive plates sit on a shared, magnified cavity carriage.
    s.part('etalon', .5*(front+rear), '空气标准具', width=1.40, height=1.32, separation=rear-front)
    s.part('lens', 1.25, '会聚透镜', width=1.30, height=1.30)
    s.screen(3.06, result.panels[0], '焦面相机', width=2.32, height=1.47)
    s.beam(-3.17, front, radius=.08, spread=.22)
    s.beam(front, rear, radius=.23, spread=.23)
    # Offset a few internal paths in z to show how successive returns acquire phase.
    for k in range(3):
        h = AXIS-.16+.052*k
        s.path([(front, -.12, h), (rear, -.12, h+.026), (front, -.12, h+.052)],
               s.colour, v['r']**(2*k), width=1.2)
    s.beam(rear, 1.25, radius=.23, spread=.32)
    s.beam(1.25, 3.06, radius=.32, spread=.44)
    _handle(s, 'gap', (rear, 0, AXIS), .49)
    # This is the swept source-frequency actuator, distinct from the cavity length.
    tune = (-2.98+.0045*v['scan'], -.42, AXIS-.26)
    s.path([(-3.34, -.42, AXIS-.26), (-1.81, -.42, AXIS-.26)], '#a4aaad', width=2)
    _dial(s, 'scan', tune, .0045, '光源扫频旋钮')
    note = f'拖动标准具后镜调腔长，拖动光源旋钮同步扫频。当前相邻级次间隔为 {fsr:.2f} GHz。'
    if v['double'] and split >= fsr/2:
        note += '双线存在跨级配对，可改变腔长比较。'
    return note


SCENES = {'michelsonlab': michelsonlab, 'fplab': fplab}
