"""Uniaxial crystal and polarizing prism experiments at the sodium D line."""
from dataclasses import dataclass

import numpy as np
from scipy.signal import find_peaks

from ..model import Experiment, Knob, Result, Trace, choice, panel


NO, NE, GLUE, WAVELENGTH = 1.6584, 1.4864, 1.55, 589.3
CALCITE_X = np.linspace(-310, 310, 601)
CALCITE_Y = np.linspace(-250, 250, 481)
PRISM_X = np.linspace(-35, 35, 701)
PRISM_Y = np.linspace(-13, 13, 157)
PRISM_NAMES = ('格兰–汤姆逊', '渥拉斯顿', '洛匈')


@dataclass(frozen=True)
class Slab:
    theta: float
    effective: float
    tilt: float
    dx: float
    dy: float
    cycles: float


def slab_geometry(v):
    """S is normal to the e-wave k surface; negative calcite walks away from c."""
    theta = np.deg2rad(90.0 - v['cut'])
    phi = np.deg2rad(v['rotation'])
    c, s = np.cos(theta), np.sin(theta)
    inverse_n2 = c*c/NO**2 + s*s/NE**2
    effective = inverse_n2**-.5
    slope = (1/NE**2 - 1/NO**2)*s*c/inverse_n2
    shift_um = -1000*v['thickness']*slope
    cycles = (NO-effective)*v['thickness']*1e6/WAVELENGTH
    return Slab(np.rad2deg(theta), effective, np.rad2deg(np.arctan(slope)),
                shift_um*np.cos(phi), shift_um*np.sin(phi), cycles)


def slab_powers(v, angle=None):
    if angle is None and not v['analyzer']:
        return .5, .5
    relative = np.deg2rad((v['alpha'] if angle is None else angle) - v['rotation'])
    return .5*np.sin(relative)**2, .5*np.cos(relative)**2


def object_light(mode, x, y):
    """Linear irradiance in object coordinates; the dark field holds a bright target."""
    if mode == 1:
        return .98 / (1 + np.exp(np.clip((np.hypot(x, y)-10)/1.1, -60, 60)))
    if mode == 2:
        return np.exp(-.5*(x*x + y*y)/6.0**2)
    # Oblique pencil, including a wooden taper, graphite point, ferrule and eraser.
    u, h = .956*x-.292*y, .292*x+.956*y
    barrel = (abs(u)<8) & (h>=-36) & (h<37)
    wood = (h>=37) & (h<61) & (abs(u)<(61-h)/3)
    ferrule = (abs(u)<8.6) & (h>=-46) & (h< -36)
    eraser = (abs(u)<7.7) & (h>=-56) & (h< -46)
    return (barrel*(.65+.30*(abs(u)<2)) + wood*np.where(h>54,.32,.96)
            + ferrule*(.48+.44*(np.cos(h*1.6)>.1)) + eraser*.72)


def _mark_plane(camera, v, two_dimensional):
    key = ('a', 'b')[int(v['cursor'])]
    camera.pick_x = key+'x'
    camera.pick_y = key+'y' if two_dimensional else None
    for letter in ('a', 'b'):
        px, py = v[letter+'x'], v[letter+'y'] if two_dimensional else 0.
        camera.probes.append((letter.upper(), px, py))
        if two_dimensional:
            camera.paths.extend((([px-4, px+4], [py, py], 'marker'),
                                 ([px, px], [py-4, py+4], 'marker')))
        else:
            camera.paths.append(([px, px], camera.ylim, 'section'))


def indicatrix(v, g):
    angle = np.deg2rad(v['rotation'])
    c, s = np.cos(angle), np.sin(angle)
    axis = np.linspace(-1.83, 1.83, 201)
    x, y = axis[None, :], axis[:, None]
    u, w = c*x+s*y, -s*x+c*y
    radius = np.sqrt((u/g.effective)**2+(w/NO)**2)
    image = .035*(radius <= 1) + .72*np.exp(-((radius-1)/.016)**2)
    section = panel(image, '垂直 k 的折射率椭球截面', axis, axis, '折射率', '折射率')
    section.equal = True
    section.paths.extend((([-g.effective*c, g.effective*c], [-g.effective*s, g.effective*s], 'marker'),
                          ([NO*s, -NO*s], [-NO*c, NO*c], 'vector')))
    return section


def calcite(v):
    g = slab_geometry(v)
    po, pe = slab_powers(v)
    x, y = CALCITE_X[None, :], CALCITE_Y[:, None]
    mode = int(v['target'])
    light = po*object_light(mode, x, y) + pe*object_light(mode, x-g.dx, y-g.dy)
    camera = panel(light, ('铅笔双像', '亮点双像', '窄束出射斑')[mode],
                   CALCITE_X, CALCITE_Y, 'μm', 'μm')
    _mark_plane(camera, v, True)
    angles = np.linspace(0, 360, 361)
    ordinary, extra = slab_powers(v, angles)
    scan = Trace(angles, [('o 像', ordinary), ('e 像', extra)],
                 '插入检偏器时的两像透过功率', '检偏方位 / °', 'P / P入',
                 v['alpha'] if v['analyzer'] else None, 'alpha' if v['analyzer'] else None)
    distance = np.hypot(v['ax']-v['bx'], v['ay']-v['by'])
    readings = [('游标 A、B 实测间距', f'{distance:.2f} μm'),
                ('由实测间距反推走离角', f'{np.rad2deg(np.arctan(distance/(1000*v["thickness"]))):.3f}°'),
                ('o / e 像功率（入射为 1）', f'{po:.3f} / {pe:.3f}'),
                ('θ（k 与光轴） / nₑ(θ)', f'{g.theta:.1f}° / {g.effective:.6f}'),
                ('模型走离角 / 横移', f'{g.tilt:.3f}° / {np.hypot(g.dx,g.dy):.2f} μm'),
                ('同一出射面相位 φo−φe', f'{g.cycles:.4f} 周 · 模 360° 为 {(g.cycles%1)*360:.2f}°')]
    return Result([camera, indicatrix(v, g)], scan, readings,
                  '切到相机，依次选择 A、B，点击两像上同一个特征。实测间距来自两个游标。椭圆实轴标 e、虚轴标 o。')


@dataclass(frozen=True)
class Prism:
    # Channel order is p (in the plane of deflection), s (out of that plane).
    out_deg: tuple
    inside_deg: tuple
    forward: tuple
    incidence: float
    critical: float
    tir: bool


def _glue_power(n, incidence, p_polarized):
    """Two parallel cement surfaces, incoherent repeated reflections, no absorption."""
    sine = n*np.sin(incidence)/GLUE
    if sine >= 1:
        return 0.
    ci, ct = np.cos(incidence), np.sqrt(1-sine**2)
    a, b = (GLUE*ci, n*ct) if p_polarized else (n*ci, GLUE*ct)
    reflect = ((a-b)/(a+b))**2
    return (1-reflect)/(1+reflect)


def prism_geometry(v):
    kind = int(v['prism'])
    critical = np.rad2deg(np.arcsin(GLUE/NO))
    if kind == 0:
        incidence = np.deg2rad(v['glan_angle'])
        forward = (_glue_power(NO, incidence, True), _glue_power(NE, incidence, False))
        return Prism((0., 0.), (0., 0.), forward, v['glan_angle'], critical, v['glan_angle'] >= critical)
    # Second optic axis is perpendicular to the drawing plane. The extraordinary
    # wave thus sees its principal ne for any deflection in this plane; S || k.
    first = (NE if kind == 1 else NO, NO)
    second = (NO, NE)
    apex = np.deg2rad(v['wedge'])
    internal = tuple(apex-np.arcsin(n1*np.sin(apex)/n2) for n1, n2 in zip(first, second))
    outgoing = tuple(np.rad2deg(np.arcsin(n2*np.sin(d))) for n2,d in zip(second, internal))
    return Prism(outgoing, tuple(np.rad2deg(internal)), (1.,1.), v['wedge'], critical, False)


def input_powers(angle):
    rad = np.deg2rad(angle)
    return np.cos(rad)**2, np.sin(rad)**2


def spot_centres(image, x):
    """Measure distinct lobes from exposed pixels, with no model centre as input."""
    line = image.sum(axis=0)
    if line.max() <= 1e-12:
        return None
    peaks, _ = find_peaks(line, prominence=.002*line.max())
    if len(peaks) != 2:
        return None
    cut = peaks[0] + np.argmin(line[peaks[0]:peaks[1]+1])
    return tuple(np.average(x[s], weights=line[s]) for s in (slice(None,cut+1), slice(cut+1,None)))


def angular_gap(a, b, distance):
    return abs(np.rad2deg(np.arctan2(a,distance)-np.arctan2(b,distance)))


def prisms(v):
    g = prism_geometry(v)
    kind = int(v['prism'])
    powers = np.multiply(input_powers(v['input_angle']), g.forward)
    x, y = PRISM_X[None, :], PRISM_Y[:, None]
    locations = v['z']*np.tan(np.deg2rad(g.out_deg))
    image = sum(p*np.exp(-((x-centre)**2+y*y)/(2*.47**2)) for centre,p in zip(locations, powers))
    camera = panel(image, '前向毫米屏 · ' + PRISM_NAMES[kind], PRISM_X, PRISM_Y)
    _mark_plane(camera, v, False)
    measured = spot_centres(image, PRISM_X)
    angles = np.linspace(0,180,361)
    pp, ps = input_powers(angles)
    scan = Trace(angles, [('p 出射', pp*g.forward[0]), ('s 出射', ps*g.forward[1])],
                 '转动起偏器后的两通道功率', '入射线偏振方位 / °', 'P / P入', v['input_angle'], 'input_angle')
    readings = [('出射面至屏 L', f'{v["z"]:.1f} mm'),
                ('相机双峰质心间距 / 夹角', f'{measured[1]-measured[0]:.3f} mm / '
                 f'{angular_gap(*measured, v["z"]):.3f}°' if measured else '未分辨两个前向峰'),
                ('游标跨度 / 实测夹角', f'{abs(v["bx"]-v["ax"]):.3f} mm / '
                 f'{angular_gap(v["ax"],v["bx"],v["z"]):.3f}°'),
                ('前向功率 p / s', f'{powers[0]:.4f} / {powers[1]:.4f}')]
    if kind == 0:
        readings += [('胶面入射角 / o 临界角', f'{g.incidence:.2f}° / {g.critical:.2f}°'),
                     ('o 光状态 / 总侧向功率', ('全反射' if g.tir else '部分反射')+f' / {1-sum(powers):.4f}')]
    else:
        readings += [('理论出射角 p / s', f'{g.out_deg[0]:+.3f}° / {g.out_deg[1]:+.3f}°'),
                     ('理论分束夹角', f'{abs(g.out_deg[0]-g.out_deg[1]):.3f}°')]
    return Result([camera], scan, readings,
                  '在相机中对准两斑中心，再将屏距加倍。自动质心按屏上强度分区积分。若画面只有一斑，游标跨度不代表两束光的夹角。')


def _cursor(key, unit, extent, initial):
    axis = key[1]
    return Knob(key, f'游标 {key[0].upper()} · {axis}', unit, -extent, extent, .1 if unit=='μm' else .01, initial)


CURSOR = choice('cursor','相机点选',('移动游标 A','移动游标 B'))
EXPERIMENTS = (
    Experiment('calcite','方解石双像与能流走离','教材 §9.3–9.6 · 第八章课件第 25–31、81–112 页',
               '在显微投影屏上分辨铅笔的两幅像，转动晶片和检偏器，以二维游标量出走离。',
               '晶片绕入射束转动时，哪个像保持不动？相位推进与能量传播分别跟随哪条方向？',
               'Δr = d tanρ，Δφ = 2πd[nₒ − nₑ(θ)]/λ',
               '589.3 nm 窄带非偏振光正入射方解石平行平板。理想无反射、单位倍率投影。相位取同一出射参考面。',
               (choice('target','观察物',('背照铅笔','亮点靶','准直窄束')),
                Knob('rotation','晶片绕光束转角','°',0,360,1,0),
                Knob('thickness','晶片厚度 d','mm',.10,1.60,.01,1.0),
                Knob('cut','光轴与晶面夹角','°',0,90,.5,30),
                choice('analyzer','检偏器',('移开','插入')),
                Knob('alpha','检偏透光轴方位','°',0,360,1,0),
                choice('paths','台上光路',('隐藏','显示光线、k 与波面')),
                CURSOR, _cursor('ax','μm',310,10), _cursor('ay','μm',250,0),
                _cursor('bx','μm',310,-72), _cursor('by','μm',250,-10)), calcite),
    Experiment('prisms','偏振棱镜拆解与分束','教材 §10.1 · 第八章课件第 124–131 页',
               '剖开格兰、渥拉斯顿和洛匈棱镜，循着胶面和两支光束，在移动屏上测量功率与分束角。',
               '同样由两块方解石组成，为什么有的留下单束，有的给出两束？哪个出射斑始终在零点？',
               'n₁ sin i = n₂ sin r，xⱼ = L tanβⱼ',
               '589.3 nm。胶合格兰计入胶层双界面非相干反射。分束棱镜取出射面薄元件极限，忽略胶层与端面反射。',
               (choice('prism','棱镜类型',PRISM_NAMES,1), choice('dissect','观察方式',('装合 · 跟踪光线','拆解 · 查看光轴')),
                Knob('input_angle','起偏器方位（从 p 起）','°',0,180,1,45),
                Knob('z','出射面至屏 L','mm',60,320,1,160),
                Knob('wedge','分束斜面法线倾角','°',5,26,.5,15),
                Knob('glan_angle','格兰胶面入射角','°',55,78,.1,72),
                CURSOR, _cursor('ax','mm',35,-5), _cursor('bx','mm',35,6)), prisms),
)

PRESETS = {
    'calcite': (('铅笔 · 转动晶片',{}),('课件 112 页 · 窄束走离',{'target':2,'paths':1}),
                ('亮点 · 转四分之一圈',{'target':1,'rotation':90}),('只见 e 像',{'analyzer':1}),
                ('只见 o 像',{'analyzer':1,'alpha':90}),('沿光轴 · 重合',{'cut':90,'target':2,'paths':1})),
    'prisms': (('渥拉斯顿 · 双束',{}),('格兰 · 全反射',{'prism':0}),
               ('格兰 · 临界角以下',{'prism':0,'glan_angle':60}),('洛匈 · 直通与偏折',{'prism':2}),
               ('拆开比较光轴',{'dissect':1}),('只照亮 p 通道',{'input_angle':0})),
}
SCAN_KEYS = {'calcite': lambda v: 'alpha' if v['analyzer'] else 'rotation', 'prisms':'input_angle'}
ENABLED = {'calcite':lambda v: {'alpha':bool(v['analyzer'])},
           'prisms':lambda v: {'wedge':v['prism']!=0,'glan_angle':v['prism']==0}}
