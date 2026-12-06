"""Michelson interferometry and a scanning Fabry–Pérot spectrometer.

Lengths in the phase functions are nanometres. The FP scans the two incident
frequencies together relative to a fixed cavity, in calibrated GHz.
"""
from functools import lru_cache

import numpy as np

from ..model import Experiment, Knob, Result, Trace, choice, panel
from .layer_optics import reflected_rgb


SODIUM = (589.0, 589.6)
C = 299792458.0  # also nm·GHz
COARSE_LIMITS = (-.10, .90)  # mirror travel in mm
FINE_LIMIT = 1000             # mirror travel in nm
MIRROR_HALF_MM = 2.0
PICK = choice("pick", "点击曲线时", ("设置扫描位置", "放置游标 A", "放置游标 B"))


@lru_cache(maxsize=2)
def _field_grid(angular):
    limit = 95 if angular else MIRROR_HALF_MM
    x = np.linspace(-limit, limit, 273)
    y = np.linspace(-limit*.66, limit*.66, 181)
    if angular:
        # x,y are focal-plane position/f expressed in mrad (direction slopes).
        coord = 1 / np.sqrt(1 + (x[None, :]*.001)**2 + (y[:, None]*.001)**2)
    else:
        coord = np.broadcast_to(x, (len(y), len(x)))
    return x, y, coord


def _angular_contrast(wavelength, tilt):
    # Average the linear wedge phase over a 4-mm uniform emitting footprint.
    # Keep the leading tilt term in the paraxial limit.
    return np.sinc(4 * MIRROR_HALF_MM * 1e6 * np.tan(.001*tilt) / wavelength)


@lru_cache(maxsize=1)
def _white_spectrum():
    # Integrate in wavelength for small OPD. At large OPD the broadband term
    # is below display precision; use its incoherent limit rather than aliasing
    # a sparsely sampled wavelength grid into spurious coloured fringes.
    wl = np.arange(380., 781.)
    delay = np.arange(0., 16001., 8.)
    cosine = np.cos(2*np.pi*delay[:, None]/wl)
    return wl, delay, cosine


@lru_cache(maxsize=8)
def _white_lookup(angular_tilt):
    wl, delay, cosine = _white_spectrum()
    contrast = _angular_contrast(wl, angular_tilt)
    rgb = reflected_rgb(wl, .5 + .5*cosine*contrast, 0)
    incoherent = reflected_rgb(wl, np.full_like(wl, .5), 0)
    fade = np.clip((16000-delay)/2000, 0, 1)[:, None]
    return delay, incoherent + fade*(rgb-incoherent)


def white_light(opd, angular_tilt=0):
    delay, rgb = _white_lookup(angular_tilt)
    return np.stack([np.interp(np.abs(opd), delay, channel) for channel in rgb.T], axis=-1)


def line_intensity(opd, wavelength, angular_tilt=0):
    return .5 + .5*_angular_contrast(wavelength, angular_tilt)*np.cos(2*np.pi*opd/wavelength)


def sodium_visibility(mirror_mm, angular_tilt=0):
    """Local carrier visibility of equal-power, mutually incoherent lines."""
    first, second = SODIUM
    amp1, amp2 = (_angular_contrast(w, angular_tilt) for w in SODIUM)
    phase = 4*np.pi*1e6*np.asarray(mirror_mm)*(1/first-1/second)
    return .5*np.abs(amp1 + amp2*np.exp(1j*phase))


def _measure(trace, v, scan):
    key = (scan, 'a', 'b')[int(v['pick'])]
    trace.pick_x = key
    trace.marker = v[key]
    trace.marks = [('A', v['a']), ('B', v['b'])]
    return trace


def michelsonlab(v):
    source = int(v['source'])
    angular = v['plane'] == 0
    d = 1e6*v['coarse'] + v['fine']
    x, y, coord = _field_grid(angular)
    opd = 2*d*coord if angular else 2*(d + 1e6*coord*np.tan(.001*v['tilt']))
    angular_tilt = v['tilt'] if angular else 0
    fine = np.linspace(-FINE_LIMIT, FINE_LIMIT, 1001)
    axis_delay = 2*(1e6*v['coarse'] + fine)
    unit = 'mrad' if angular else 'mm'
    title = '透镜后焦面 · 等倾观察' if angular else '反射镜共轭像面 · 等厚观察'
    position = f"{d*1e-6:+.6f} mm"
    if source == 2:
        image = .5*sum(line_intensity(opd, w, angular_tilt) for w in SODIUM)
        scan = np.linspace(*COARSE_LIMITS, 1201)
        vis = sodium_visibility(scan + 1e-6*v['fine'], angular_tilt)
        trace = Trace(scan, [('可见度 V', vis)], '寻找两次相邻消隐', '粗调镜位 / mm（细调固定）', '可见度')
        _measure(trace, v, 'coarse')
        distance = abs(v['b']-v['a'])
        estimate = f"{np.mean(SODIUM)**2/(2e6*distance):.4f} nm" if distance > 1e-10 else '待放置两游标'
        readings = [('当前镜位', position), ('轴上 V', f'{sodium_visibility(d*1e-6, angular_tilt):.4f}'),
                    ('两消隐间距 |B−A|', f'{distance:.5f} mm'), ('由游标估算 Δλ', estimate)]
        note = '等强钠双线。选择“放置游标 A/B”依次点击相邻可见度谷。用平均波长 589.3 nm 反演。'
    elif source == 1:
        image = white_light(opd, angular_tilt)
        channels = white_light(axis_delay, angular_tilt)
        trace = Trace(fine, list(zip(('R', 'G', 'B'), channels.T)), '白光中心像素随细调变化', '细调镜位 / nm', '线性 RGB', v['fine'], 'fine')
        central = white_light(2*d, angular_tilt)
        readings = [('当前镜位', position), ('中心光程差', f'{2*d/1000:+.3f} μm'),
                    ('中心线性 RGB', ' / '.join(f'{ch:.2f}' for ch in central))]
        note = '6500 K 宽带光源，按近似 CIE 观察者积分。中央白亮纹标出亮端口的零光程差。'
    else:
        image = line_intensity(opd, v['w'], angular_tilt)
        trace = Trace(fine, [('中心光强', line_intensity(axis_delay, v['w'], angular_tilt))],
                      '中心像素随细调变化', '细调镜位 / nm', 'I / I满量程', v['fine'], 'fine')
        readings = [('当前镜位', position), ('中心级次 2d/λ', f"{2*d/v['w']:.3f}"),
                    ('细调跨越条纹数', f"{2*v['fine']/v['w']:+.3f}"), ('中心光强', f"{line_intensity(2*d, v['w'], angular_tilt):.4f}")]
        note = '在正镜距处增大镜距，亮环向外扩展并从中心冒出。切至镜像面并倾斜镜架可见等厚条纹。'
    picture = panel(image, title, x, y, unit, unit, 'rgb' if source == 1 else 'intensity')
    return Result([picture], trace, readings, note)


def airy(orders, r):
    """Intensity transmission, identical lossless mirrors of power reflectance r."""
    return 1/(1 + (4*r/(1-r)**2)*np.sin(np.pi*orders)**2)


def fp_parameters(v):
    fsr = C/(2*v['gap']*1e6)
    order = round(C/v['w']/fsr)
    frequency = order*fsr
    reference_nm = C/frequency
    if not v['double']:
        split = 0.
    elif v['unit'] == 0:
        split = v['split']
    else:
        shorter = reference_nm - v['pm']*.001
        split = frequency*(v['pm']*.001/shorter)
    width = fsr*2/np.pi*np.arcsin((1-v['r'])/(2*np.sqrt(v['r'])))
    return fsr, order, reference_nm, split, width


@lru_cache(maxsize=1)
def _fp_grid():
    x = np.linspace(-30., 30., 255)
    y = np.linspace(-19., 19., 163)
    # Three-point Gauss quadrature per pixel dimension resolves thin rings.
    nodes, weights = np.polynomial.legendre.leggauss(3)
    directions = []
    for i, a in enumerate(nodes):
        for j, b in enumerate(nodes):
            xx = (x + a*(x[1]-x[0])*.5)*.001
            yy = (y + b*(y[1]-y[0])*.5)*.001
            cosine = 1/np.sqrt(1+xx[None, :]**2+yy[:, None]**2)
            directions.append((weights[i]*weights[j]/4, cosine))
    return x, y, directions


@lru_cache(maxsize=12)
def _fp_image(order, fsr, split, r, scan):
    x, y, directions = _fp_grid()
    result = np.zeros((len(y), len(x)))
    for weight, cosine in directions:
        base = (order-scan/fsr)*cosine
        value = airy(base, r)
        if split:
            value = .5*(value + airy(base + split/fsr*cosine, r))
        result += weight*value
    return result


def fplab(v):
    fsr, order, ref_nm, split, width = fp_parameters(v)
    if v['window']:
        x = np.linspace(max(-80, -2.5*width), min(260, 2.5*width), 1001)
    else:
        x = np.linspace(-.35*fsr, 1.35*fsr, 2001)
    # Include peak and half-height samples in the line drawing even at high R.
    centres = [n*fsr + offset for n in range(-5, 3) for offset in (0, split)]
    points = [c+edge for c in centres for edge in (-width/2, 0, width/2)]
    x = np.unique(np.r_[x, [p for p in points if x[0] < p < x[-1]]])
    first = airy(x/fsr, v['r'])
    if v['double']:
        second = airy((x-split)/fsr, v['r'])
        curves = [('总透射', .5*(first+second)), ('谱线 1 贡献', .5*first), ('谱线 2 贡献', .5*second)]
    else:
        curves = [('单线透射', first), ('半高', np.full_like(x, .5))]
    trace = Trace(x, curves, '轴上透射谱 · 同步扫频', '相对扫描频率 u / GHz', '透射率')
    _measure(trace, v, 'scan')
    ax, ay, _ = _fp_grid()
    image = _fp_image(order, fsr, split, v['r'], v['scan'])
    picture = panel(image, '焦面 · 多光束透射环', ax, ay, 'mrad', 'mrad')
    distance = abs(v['b']-v['a'])
    readings = [('理论 FSR / FWHM', f'{fsr:.3f} / {width:.3f} GHz'), ('两游标 |B−A|', f'{distance:.3f} GHz')]
    if v['double']:
        folded = abs(split - round(split/fsr)*fsr)
        delta_pm = 1000 * ref_nm*split/(C/ref_nm+split)
        readings += [('入射双线频差 / 波长差', f'{split:.2f} GHz / {delta_pm:.2f} pm'), ('最近异线峰心间隔¹', f'{folded:.3f} GHz')]
        note = '¹ 分量峰心折叠到同一自由光谱范围。两峰重叠时总谱峰顶可偏移。点击实线测间距，虚线显示两条谱线的贡献。'
    else:
        readings += [('精细度 FSR / FWHM', f'{fsr/width:.2f}'), ('基准共振波长 / 级次', f'{ref_nm:.4f} nm / {order}')]
        note = '先放大中央峰，把 A、B 放在虚线半高与实线的交点。切回总览，将游标移到相邻同系峰可测 FSR。'
    return Result([picture], trace, readings, note)


EXPERIMENTS = (
    Experiment('michelsonlab', '迈克耳孙干涉仪 · 数环与测双线', '教材 §5.4 · 第五章课件第 25–33 页',
               '在焦面数进出中心的圆纹，在镜像面找白光零级纹，再用镜位标尺测量钠双线间隔。',
               '为什么镜面只需移动半波长就能数到一环，而钠灯要移动约 0.29 mm 才再次消隐？',
               'δ = 2d cos θ，V = |cos[2πd(1/λ₁−1/λ₂)]|',
               '理想等强双臂，补偿片消除玻璃色散，观察亮端口。镜像面选近法线光，焦面按方向成像并对 4 mm 均匀镜面宽度平均。钠双线取等功率。',
               (choice('source', '照明', ('单色扩展光源', '6500 K 白光', '钠双线 589.0 / 589.6 nm')),
                choice('plane', '观察面', ('透镜后焦面 · 角度', '反射镜共轭像面 · 位置')),
                Knob('w', '单色波长', 'nm', 420, 680, 1, 600),
                Knob('coarse', '移动镜粗调', 'mm', *COARSE_LIMITS, .0001, .1500),
                Knob('fine', '移动镜细调', 'nm', -FINE_LIMIT, FINE_LIMIT, 1, 0),
                Knob('tilt', '两虚镜面夹角', 'mrad', -.8, .8, .005, 0), PICK,
                Knob('a', '消隐点 A', 'mm', *COARSE_LIMITS, .0001, 0),
                Knob('b', '消隐点 B', 'mm', *COARSE_LIMITS, .0001, 0)), michelsonlab),
    Experiment('fplab', '法布里–珀罗标准具 · 双线分辨', '教材 §5.6 · 第五章课件第 39–54 页',
               '调节腔长与镜面反射率，测单线半高宽和相邻峰间距，再用同一仪器分辨两条谱线。',
               '一次记录中两组峰心相距 8 GHz，原光源频差也一定是 8 GHz 吗？',
               'T = [1 + 4R sin²(δ/2)/(1−R)²]⁻¹，FSR = c/(2L)',
               '空气腔、等反射率无耗镜、窄线宽等功率双线。两入射频率同步平移。u 增大表示光频降低，零点取距基准波长最近的轴向腔模。',
               (choice('double', '光源', ('单线标定', '等强双线'), 1),
                Knob('w', '基准波长附近', 'nm', 450, 680, 1, 600),
                Knob('gap', '标准具腔长 L', 'mm', .8, 3., .001, 1.5),
                Knob('r', '单镜功率反射率 R', '', .35, .94, .005, .9),
                choice('unit', '双线设定单位', ('频率差 GHz', '波长差 pm')),
                Knob('split', '两谱线频率差', 'GHz', 0, 250, .01, 8),
                Knob('pm', '两谱线波长差', 'pm', 0, 300, .01, 10),
                choice('window', '曲线横轴', ('总览 · 相邻级次', '放大 · 中央单峰')),
                Knob('scan', '相对扫描频率 u', 'GHz', -80, 260, .01, 0), PICK,
                Knob('a', '频率游标 A', 'GHz', -80, 260, .01, 0),
                Knob('b', '频率游标 B', 'GHz', -80, 260, .01, 0)), fplab),
)

PRESETS = {
    'michelsonlab': (('从中心数吞吐环纹', {}), ('倾镜观察等厚条纹', {'plane': 1, 'coarse': 0, 'tilt': .60}),
                     ('白光寻找零光程差', {'source': 1, 'plane': 1, 'coarse': 0, 'fine': 280, 'tilt': .65}),
                     ('钠双线 · 标记相邻消隐', {'source': 2, 'coarse': 0, 'pick': 1})),
    'fplab': (('等强双线 · 分辨两个峰', {}), ('单线 · 测半高宽', {'double': 0, 'window': 1, 'pick': 1}),
              ('单线 · 标定自由光谱范围', {'double': 0, 'pick': 1}),
              ('降低反射率 · 观察双峰合并', {'r': .55}),
              ('跨级重叠 · 改变腔长辨级', {'split': 108.0}),
              ('按波长差设定 · 10 pm', {'unit': 1, 'pm': 10})),
}
SCAN_KEYS = {'michelsonlab': lambda v: 'coarse' if v['source'] == 2 else 'fine', 'fplab': 'scan'}
ENABLED = {
    'michelsonlab': lambda v: {'w': v['source'] == 0, **{k: v['source'] == 2 for k in ('a', 'b', 'pick')}},
    'fplab': lambda v: {'unit': bool(v['double']), 'split': bool(v['double']) and v['unit'] == 0,
                        'pm': bool(v['double']) and v['unit'] == 1},
}
