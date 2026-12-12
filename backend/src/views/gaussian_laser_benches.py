"""Optical trains for Pack-1B. Positions are schematic, not a second solver."""
import numpy as np


def _position(x, lo, hi, start, end):
    return start + (x-lo)*(end-start)/(hi-lo)


def _outline(s, axis, radius, start, end):
    x = _position(axis, axis[0], axis[-1], start, end)
    r = .44*radius/np.max(radius)
    for angle in np.arange(6)*np.pi/3:
        points = np.column_stack((x, r*np.cos(angle), 1.25+r*np.sin(angle)))
        s.path(points[::3], width=1.15, power=.7)


def _propagation(s, v, result, probe=None, lens=False):
    p = result.panels[0]
    axis, radius, _ = p.paths[0]
    s.part('laser', -3.1, '单色激光器')
    _outline(s, axis, radius, -2.75, 2.25)
    s.beam(-3.1, 2.25, .35)
    if lens:
        s.part('lens', _position(0, *p.xlim, -2.75, 2.25), '薄透镜')
    if probe:
        pos = _position(v[probe], *p.xlim, -2.75, 2.25)
        if len(result.panels) > 1:
            s.screen(pos, result.panels[1], '移动横截面', width=.95, height=.95)
        else:
            s.detector(pos, np.interp(v[probe], axis, (radius.min()/radius)**2), '轴上取样', width=.5, height=.5)
    s.screen(2.85, p, '纵截面监视器')
    return '细线沿 1/e² 半径描出光束包络；末端监视器显示纵截面。'


def gaussian_beam(s, v, result):
    return _propagation(s, v, result, 'z')


def gaussian_lens(s, v, result):
    return _propagation(s, v, result, lens=True)


def beam_m2(s, v, result):
    return _propagation(s, v, result, 'z_probe')


def hermite_gauss(s, v, result):
    s.part('laser', -3., '基模光源')
    s.part('filter', -1.25, f"HG 模式转换器 {int(v['m'])}{int(v['n'])}")
    end = .85+.48*v['z_ratio']
    s.beam(-3., -1.25)
    s.beam(-1.25, end)
    s.screen(end, result.panels[0], '横模截面', width=1.75, height=1.75)
    return '移动观察屏，暗节线的数目保持不变。'


def laguerre_gauss(s, v, result):
    s.part('laser', -3., '532 nm 激光')
    s.part('sample', -.55, '涡旋模式转换器')
    s.beam(-3., -.55)
    s.beam(-.55, 2.25)
    if v['view']:
        s.part('splitter', -1.8, '分出参考光')
        mirror = (-1.8, 1.15, 1.25)
        s.part('mirror', mirror, '参考臂转向镜')
        s.beam(-1.8, mirror, .45)
        s.beam(mirror, 2.25, .45)
    s.screen(2.25, result.panels[0], '相机', width=1.7, height=1.7)
    return '参考光与涡旋光在相机上叠加；倾角决定条纹间距。' if v['view'] else '相机直接记录横模光强，不测量螺旋相位。'


def cavity_stability(s, v, result):
    start, end = -2.45, -.75+v['L']*.005
    s.part('mirror', start, '端镜 1')
    s.part('mirror', end, '端镜 2')
    p = result.panels[1]
    if p.paths[0][2] == 'line':
        _outline(s, *p.paths[0][:2], start, end)
    else:
        # Fold the unfolded ray path back between the physical mirrors.
        for z, y, _ in p.paths:
            fraction = 1-abs(z/v['L'] % 2-1)
            s.path(np.column_stack((start+(end-start)*fraction, y*0, 1.25+.45*y/p.ylim[1])), width=1.)
    s.screen(2.9, result.panels[0], '稳定图监视器')
    return '稳腔显示本征模包络；临界和非稳腔显示四次往返光线。'


def _laser_cavity(s, element):
    s.part('laser', -3.1, '泵浦源')
    s.part('mirror', -1.95, '泵浦透射端镜')
    s.part('sample', -1., '增益介质')
    if element:
        s.part('filter', .05, element)
    s.part('mirror', 1.05, '输出耦合镜')
    s.beam(-3.1, -1.)
    s.beam(-1., 1.05)


def laser_rates(s, v, result):
    _laser_cavity(s, None)
    tr = result.trace
    photons = tr.curves[0][1]
    relative = np.interp(v['time'], tr.x, photons)/max(1., max(photons))
    s.beam(1.05, 2.25, relative)
    s.detector(2.25, relative, '瞬时输出')
    s.screen((1., 1.65, 1.25), result.panels[0], '反转与光子相图')
    return '探测器亮度取当前时刻的光子数，相图记录完整开启过程。'


def qswitch_modelock(s, v, result):
    _laser_cavity(s, '锁模元件' if v['mode'] else '主动 Q 开关')
    s.beam(1.05, 2.35)
    s.screen(2.35, result.panels[0], '时空脉冲监视器')
    return '等幅纵模相干叠加产生周期性输出。' if v['mode'] else '降低腔损耗后，积累的反转在单个脉冲中释放。'


SCENES = {fn.__name__: fn for fn in (gaussian_beam, gaussian_lens, hermite_gauss,
          laguerre_gauss, beam_m2, cavity_stability, laser_rates, qswitch_modelock)}
