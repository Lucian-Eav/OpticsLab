"""Circular Fresnel propagation, incoherent pinhole imaging and complementary masks.

Lengths in these calculations are millimetres; wavelength controls are in nm.
The incident plane wave has unit intensity for the Fresnel experiments.
"""
from functools import lru_cache

import numpy as np
from scipy.fft import irfft2, next_fast_len, rfft2
from scipy.special import j0, roots_legendre

from ..model import Experiment, Knob, Result, Trace, choice, panel, wave_knob


@lru_cache(maxsize=32)
def _quadrature(node_count):
    nodes, weights = roots_legendre(node_count)
    return (nodes + 1) / 2, weights / 2


def annulus_field(r, inner, outer, wavelength, z, source_distance=np.inf):
    """Fresnel field relative to an unobstructed plane wave, omitting exp(ikz)."""
    r = np.asarray(r, dtype=float)
    kz = np.pi / (wavelength * z)
    curvature = kz * (1 + z / source_distance)
    # Bound phase excursions (from curvature and Bessel factor) in each interval.
    excursion = curvature * (outer**2-inner**2) + 2*kz*r.max()*(outer-inner)
    count = int(16 * np.ceil((18 + .43*excursion) / 16))
    nodes, weights = _quadrature(count)
    rho = inner + (outer-inner)*nodes
    pupil = rho * np.exp(1j * curvature*rho**2) * weights
    integrals = np.sum(j0(2*kz*r[..., None]*rho) * pupil, axis=-1)
    return -2j*kz*(outer-inner) * np.exp(1j*kz*r**2) * integrals


def _target(x, y):
    """Incoherent object in its own upright physical coordinates."""
    x, y = np.broadcast_arrays(x, y)
    # Candle left, a fine resolution target right. Asymmetry makes inversion visible.
    body = (abs(x+4.5) < 1.8) & (y > -6.7) & (y < 2.3)
    wick = (abs(x+4.5) < .24) & (y > 2.3) & (y < 3.8)
    flame = ((x + 4.5 - .16*(y-4.2)) / np.maximum(.14, 1.3 - .14*(y-4.2)))**2 + ((y-4.8)/2.6)**2 < 1
    bars = (x > 1.2) & (x < 8.4) & (abs(y) < 4.4) & ((x-1.2) % 2.4 < 1.2)
    return np.maximum.reduce((.68*body, .5*wick, 1.*flame, .95*bars))


@lru_cache(maxsize=8)
def _pinhole_image(diameter, z, object_distance, wavelength_nm):
    x = np.linspace(-3.5, 3.5, 281)
    y = np.linspace(-2.5, 2.5, 201)
    step = x[1] - x[0]
    radius = diameter / 2
    wavelength = wavelength_nm * 1e-6
    radial = np.linspace(0, np.hypot(np.ptp(x), np.ptp(y)), 2001)
    field = annulus_field(radial, 0., radius, wavelength, z, object_distance)
    density = abs(field)**2 / (np.pi * radius**2)  # ∫ PSF dA = 1 over the full plane.
    weight = 2*np.pi*radial*density
    energy = np.r_[0., np.cumsum((weight[1:]+weight[:-1])*.5*np.diff(radial))]
    diameter50 = 2*np.interp(.5, energy, radial)
    # Full range of point-to-pixel separations, with zero illumination outside the object.
    dx = step*np.arange(-len(x)+1, len(x))
    dy = step*np.arange(-len(y)+1, len(y))
    kernel = np.interp(np.hypot(dx[None, :], dy[:, None]), radial, density)*step**2
    magnification = z/object_distance
    # This field encloses the projected target for all supported object and screen distances.
    ideal = _target(-x[None, :]/magnification, -y[:, None]/magnification)
    shape = tuple(next_fast_len(k+i-1) for k, i in zip(kernel.shape, ideal.shape))
    convolution = irfft2(rfft2(ideal, shape)*rfft2(kernel, shape), shape)
    iy, ix = len(y)-1, len(x)-1
    reference_gain = (diameter/.6)**2 * (100/z)**2
    image = np.maximum(0., convolution[iy:iy+len(y), ix:ix+len(x)])*reference_gain
    return x, y, image, diameter50, reference_gain


def pinhole(v):
    d, z, obj, w = (float(v[k]) for k in ('d','z','obj','w'))
    x, y, image, measured, gain = _pinhole_image(d, z, obj, w)
    camera = panel(image, '接收屏 · 倒立实像', x, y)
    ox, oy = np.linspace(-10, 10, 201), np.linspace(-8, 8, 161)
    target = panel(_target(ox[None, :], oy[:, None]), '物面 · 蜡烛与三线靶', ox, oy)
    diameters = np.linspace(.08, 1.10, 161)
    geo = (1 + z/obj)*diameters
    wave = 2.44*w*1e-6*z/diameters
    trace = Trace(diameters, [('几何模糊直径', geo), ('远场衍射直径', wave)],
                  '两种极限下的模糊尺度', '孔径 D / mm', '屏上直径 / mm', d, 'd')
    readings = [('点像半能量直径', f'{measured:.3f} mm'),
                ('均匀物面相对照度', f'{gain:.3f}'), ('横向放大率', f'{-z/obj:.3f}'),
                ('两尺度相交孔径', f'{np.sqrt(2.44*w*1e-6*z/(1+z/obj)):.3f} mm')]
    return Result([camera, target], trace, readings,
                  '比较三线能否分开，逐步减小孔径。相机保持同一曝光，照度以 D=0.60 mm、像距 100 mm 为 1。')


WIRES_UM = (68., 92., 117.)


@lru_cache(maxsize=12)
def _circle_samples(radius, z, wavelength_nm):
    half = 1.65*radius
    x = np.linspace(-half, half, 421)
    y = np.linspace(-half, half, 421)
    radial = np.linspace(0, np.sqrt(2)*half, 881)
    hole = annulus_field(radial, 0., radius, wavelength_nm*1e-6, z)
    disk = 1 - hole
    return x, y, radial, abs(hole)**2, abs(disk)**2


def _circular_complement(v):
    radius, z, w = v['radius'], v['z'], v['w']
    x, y, radial, hole, disk = _circle_samples(radius, z, w)
    mode = int(v['mode'])
    primary = disk if mode == 0 else hole
    # A fixed exposure keeps the incident unit field and the on-axis spot comparable.
    camera = panel(np.interp(np.hypot(y[:, None], x[None, :]), radial, primary)/4,
                   ('圆盘几何影内 · 泊松亮斑', '圆孔 · 菲涅耳近场')[mode], x, y)
    camera.equal = True
    trace = Trace(x, [('圆盘', np.interp(abs(x), radial, disk)), ('互补圆孔', np.interp(abs(x), radial, hole))],
                  '同一截面 · 两互补屏的独立曝光', '横向位置 x / mm', 'I / I入射')
    n = radius**2/(w*1e-6*z)
    readings = [('菲涅耳数 a²/(λz)', f'{n:.3f}'), ('圆盘轴上 I/I入', f'{disk[0]:.3f}'),
                ('圆孔轴上 I/I入', f'{hole[0]:.3f}'), ('几何阴影半径', f'{radius:.2f} mm')]
    return Result([camera], trace, readings,
                  '近场图固定白点为 4 倍入射强度。移动观察屏，对比圆盘与圆孔的轴上强度。')


@lru_cache(maxsize=24)
def _slit_wire_lines(diameter, focal, wavelength_nm):
    x = np.linspace(-12., 12., 2001)
    frequency = x / (wavelength_nm*1e-6*focal)
    # Broad Gaussian amplitude, uniform along the wire. Finite direct beam is
    # separately resolved at zero frequency; complementarity holds there too.
    sigma = 1.6
    nodes, weights = _quadrature(64)
    slit_x = diameter*(nodes - .5)
    transmit = np.exp(-.5*(slit_x/sigma)**2)*weights
    slit = np.sum(transmit * np.cos(2*np.pi*frequency[:, None]*slit_x), axis=1)
    incident = np.sqrt(2*np.pi)*sigma/diameter * np.exp(-2*(np.pi*sigma*frequency)**2)
    return x, slit, incident-slit


def babinet(v):
    if int(v['mode']) < 2:
        return _circular_complement(v)
    diameter = WIRES_UM[int(v['sample'])]*.001
    focal, wavelength = v['f'], v['w']*1e-6
    x, slit, wire = _slit_wire_lines(diameter, focal, v['w'])
    amplitude = (slit, wire)[int(v['mode'])-2]
    stop = abs(x) < .82*wavelength*focal/1.6 if v['stop'] else np.zeros(x.shape, bool)
    intensity = np.where(stop, 0., amplitude**2)
    y = np.linspace(-3., 3., 91)
    camera = panel(np.broadcast_to(intensity, (len(y), len(x))),
                   ('等宽狭缝 · 焦平面', '盲样细丝 · 焦平面')[int(v['mode'])-2], x, y)
    key = ('a','b')[int(v['active'])]
    camera.pick_x = key
    for label, coordinate, style in (('A', v['a'], 'marker'), ('B', v['b'], 'section')):
        camera.paths.append(([coordinate]*2, y[[0, -1]], style))
        camera.probes.append((label, coordinate, 0.))
    trace = Trace(x, [('狭缝', np.where(stop, 0., slit**2)), ('细丝', np.where(stop, 0., wire**2))],
                  '焦平面强度 · A、B 对准左右同级暗纹', '焦平面 x / mm', '相对强度', v[key], key)
    distance = abs(v['b']-v['a'])
    opposite = v['a']*v['b'] < 0
    estimate = 2*int(v['order'])*wavelength*focal/distance*1000 if opposite else None
    readings = [('暗纹跨度 |B−A|', f'{distance:.3f} mm'), ('左右暗纹级次', f'{int(v["order"])}'),
                ('游标实测宽度', f'{estimate:.2f} μm' if opposite else '请选择分居零点两侧的暗纹')]
    if v['reveal']:
        readings.append(('试样标称宽度', f'{1000*diameter:.2f} μm'))
    return Result([camera], trace, readings,
                  '从中央向两侧找到同一级暗纹，分别点选 A、B。焦面中央可插入挡片，便于同时观察两条外侧曲线。')


ZONE_COUNT = 8
RGB_WAVES = (630., 530., 460.)
ZONE_KEYS = tuple(f'ring{i}' for i in range(1, ZONE_COUNT+1))


def zone_radii(design_wavelength_nm, focal):
    return np.sqrt(np.arange(ZONE_COUNT+1)*design_wavelength_nm*1e-6*focal)


def open_zones(v):
    order = np.arange(1, ZONE_COUNT+1)
    setting = int(v['pattern'])
    if setting in (1, 2):
        return order % 2 == (2-setting)
    if setting == 3:
        return np.ones(ZONE_COUNT, dtype=bool)
    return np.array([bool(v[key]) for key in ZONE_KEYS])


def zone_axis(radii, opened, wavelength_nm, z):
    phase = np.exp(1j*np.pi*radii**2 / (wavelength_nm*1e-6*np.asarray(z)[..., None]))
    return np.sum((phase[..., :-1] - phase[..., 1:])*opened, axis=-1)


@lru_cache(maxsize=16)
def _zone_radial(design_wave, focus, wavelength_nm, z):
    radii = zone_radii(design_wave, focus)
    radial = np.linspace(0., np.sqrt(2)*.23, 461)
    fields = np.stack([annulus_field(radial, lo, hi, wavelength_nm*1e-6, z)
                       for lo, hi in zip(radii, radii[1:])])
    return radial, fields


def zones(v):
    design, focus, z = v['design'], v['focus'], v['z']
    opened = open_zones(v)
    radii = zone_radii(design, focus)
    wavelengths = RGB_WAVES if v['illum'] else (v['w'],)
    x = np.linspace(-.23, .23, 251)
    radial_map = np.hypot(x[None, :], x[:, None])
    scan_z = np.linspace(20, 380, 2401)
    images, curves, on_axis = [], [], []
    for wavelength in wavelengths:
        radial, fields = _zone_radial(design, focus, wavelength, z)
        intensity = abs(fields[opened].sum(axis=0))**2
        images.append(np.interp(radial_map, radial, intensity)/64)
        curves.append((f'{wavelength:.0f} nm', abs(zone_axis(radii, opened, wavelength, scan_z))**2))
        on_axis.append(float(abs(zone_axis(radii, opened, wavelength, z))**2))
    rgb = bool(v['illum'])
    camera = panel(np.stack(images, axis=-1) if rgb else images[0], '焦面附近 · 三色叠加' if rgb else '观察屏 · 焦斑',
                   x, x, palette='rgb' if rgb else 'intensity')
    outer = radii[-1]*1.04
    mask_x = np.linspace(-outer, outer, 251)
    ring_id = np.searchsorted(radii[1:], np.hypot(mask_x[None, :], mask_x[:, None]), side='left')
    mask = panel(np.r_[opened, False][ring_id].astype(float), '波带片 · 白色透光', mask_x, mask_x)
    mask.equal = camera.equal = True
    selected = int(v['inspect'])
    trace = Trace(scan_z, curves, '沿光轴寻找主焦点和高阶焦点', '观察距离 z / mm', '轴上 I / I入（各色）', z, 'z')
    readings = [('开放波带', '、'.join(str(i+1) for i in np.flatnonzero(opened)) or '全遮挡'),
                (f'第 {selected+1} 带的内／外半径', f'{radii[selected]:.3f} / {radii[selected+1]:.3f} mm'),
                ('屏面轴上 I / I入', ' / '.join(f'{a:.2f}' for a in on_axis)),
                ('轴向位置', f'{z:.1f} mm')]
    return Result([camera, mask], trace, readings,
                  '点击轴向曲线移动观察屏。近轴计算中，每个颜色的相机白点对应该色入射强度的 64 倍。')


def _zone_pattern(which):
    return {key: int(which(i)) for i, key in enumerate(ZONE_KEYS, 1)}


EXPERIMENTS = (
    Experiment('pinhole', '小孔成像与最佳孔径', '教材 §6.1–6.2 · 第六章课件第 3–5、20–25 页',
               '把蜡烛和三线靶投到暗箱屏上，比较孔径改变时的像宽、倒像和照度。',
               '孔越小像是否越清晰？固定曝光时，让三条亮线可分辨的孔径要付出多少光通量？',
               'M = −z/s；b几何 = (1+z/s)D；b衍射 ≈ 2.44λz/D',
               '有限物距、单色非相干扩展物体，圆孔作近轴标量传播，各物点的强度按点像叠加。',
               (Knob('d','小孔直径 D','mm',.08,1.10,.01,.32), wave_knob(),
                Knob('obj','物距 s','mm',400,650,5,500), Knob('z','孔至屏距离 z','mm',60,140,1,100)), pinhole),
    Experiment('babinet','巴比涅互补屏与泊松亮斑','教材 §6.2.2–6.2.4、§6.3 · 第六章课件第 47–53 页',
               '在圆盘的几何阴影中寻找中心亮斑，换上互补圆孔；再用单缝暗纹标尺盲测细丝直径。',
               '两块互补屏的场怎样叠加？在直射光以外，能否用与细丝等宽的狭缝校准暗纹？',
               'U孔 + U盘 = U自由；a ≈ 2mλf/|xB−xA|',
               '圆盘和圆孔接受均匀平面波，作轴对称菲涅耳积分。焦平面细丝与狭缝接受宽高斯光束，沿丝均匀。',
               (choice('mode','衍射屏与接收面',('圆盘 · 近场','互补圆孔 · 近场','狭缝 · 焦平面','未知细丝 · 焦平面')),
                wave_knob(), Knob('radius','圆盘／孔半径 a','mm',.25,.80,.01,.57), Knob('z','近场屏距 z','mm',70,320,1,160),
                choice('sample','成对盲样',('试样甲','试样乙','试样丙')), Knob('f','傅里叶透镜焦距','mm',150,350,1,220),
                choice('stop','焦面挡片',('移开','挡住直射光'),1), choice('active','图中取点',('游标 A','游标 B'),1),
                Knob('a','游标 A','mm',-12,12,.001,-1.55), Knob('b','游标 B','mm',-12,12,.001,1.96),
                Knob('order','左右暗纹级次 m','',1,8,1,1), choice('reveal','试样参考值',('遮盖','揭示'))), babinet),
    Experiment('zones','菲涅耳半波带与波带片','教材 §6.2.4 · 第六章课件第 62–69 页',
               '逐环开合八个半波带，设计环半径，并沿轴测量不同级次与不同颜色的焦点。',
               '在设计焦点，开放所有波带会怎样？为何同一块波带片的蓝光焦点比红光焦点远？',
               'rₘ² = mλ₀f₀；f₁ = λ₀f₀/λ；f₂ₖ₊₁ = f₁/(2k+1)',
               '薄振幅波带片，傍轴菲涅耳传播，等强平面波入射。三色照明由互不相干的三条谱线组成。',
               (choice('illum','光源',('单色','红绿蓝三线')), wave_knob(),
                Knob('z','波带片至屏 z','mm',20,380,.1,160), Knob('design','设计波长 λ₀','nm',440,650,1,532),
                Knob('focus','设计主焦距 f₀','mm',90,240,1,160),
                choice('pattern','波带开合方式',('逐带调节','只开奇数带','只开偶数带','八带全开')),
                choice('inspect','查读波带边界',tuple(f'第 {n} 带' for n in range(1,ZONE_COUNT+1))),
                *(choice(key,f'第 {i} 带',('遮挡','透光'),i%2) for i,key in enumerate(ZONE_KEYS,1))), zones),
)

PRESETS = {
    'pinhole': (('近似平衡',{}),('大孔 · 明亮几何模糊',{'d':1.0}),('微孔 · 衍射展宽',{'d':.10})),
    'babinet': (('圆盘影内亮斑',{}), ('同尺寸的互补圆孔',{'mode':1}),('等宽狭缝',{'mode':2}),
                ('用暗纹盲测细丝',{'mode':3}),('移开直射光挡片',{'mode':3,'stop':0})),
    'zones': (('只开奇带',_zone_pattern(lambda i:i%2)),('只开偶带',_zone_pattern(lambda i:i%2==0)),
              ('全开 · 八个半波带',_zone_pattern(lambda i: True)),('逐带叠加 · 仅第一带',_zone_pattern(lambda i:i==1)),
              ('奇带 · 第三阶焦点',{'z':53.3}), ('固定波带片 · 三色焦移',{'illum':1})),
}
SCAN_KEYS = {'pinhole':'d', 'babinet':lambda v: 'z' if v['mode']<2 else 'f', 'zones':'z'}
ENABLED = {
    'babinet': lambda v: {**dict.fromkeys(('radius','z'), v['mode']<2),
                          **dict.fromkeys(('f','sample','stop','active','a','b','order','reveal'), v['mode']>=2)},
    'zones': lambda v: {'w': not v['illum'], **dict.fromkeys(ZONE_KEYS, not v['pattern'])},
}
