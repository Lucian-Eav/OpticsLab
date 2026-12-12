"""Gaussian optics in mm, and dimensionless four-level laser dynamics."""
from functools import lru_cache
from math import factorial

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import brentq, minimize_scalar
from scipy.special import eval_genlaguerre, eval_hermite

from ..model import Experiment, Knob, Result, Trace, choice, panel

pi = np.pi


def _caustic(z, radius, title):
    y = np.linspace(-1.55 * max(radius), 1.55 * max(radius), 301)
    intensity = (min(radius) / radius)**2 * np.exp(-2 * (y[:, None] / radius)**2)
    p = panel(intensity, title, z, y)
    p.paths.extend([(z, radius, 'line'), (z, -radius, 'line')])
    return p


def _plane(p, x, label):
    p.paths.append(([x, x], p.ylim, 'section'))
    p.probes.append((label, x, 0.))


def gaussian_beam(v):
    lam, a, z = v['w'] * 1e-6, v['w0'], v['z']
    zr = pi * a*a / lam
    extent = max(400., 1.5*zr)
    axis = np.linspace(-extent, extent, 601)
    radius = a * np.hypot(1, axis/zr)
    spot = a * np.hypot(1, z/zr)
    p = _caustic(axis, radius, '纵截面与 1/e² 边界')
    p.pick_x = 'z'
    _plane(p, z, '观察面')
    x = np.linspace(-2*spot, 2*spot, 201)
    cross = panel((a/spot)**2 * np.exp(-2*(x[:, None]**2 + x**2)/spot**2), '观察面光强', x, x)
    cross.equal = True
    tr = Trace(axis, [('光斑 / mm', radius), ('古依相移 / °', np.degrees(np.arctan(axis/zr)))],
               '束宽与相移', 'z / mm', 'mm；°', z, 'z', [('−zR', -zr), ('+zR', zr)])
    return Result([p, cross], tr, [('瑞利长度', f'{zr:.4g} mm'), ('光斑半径', f'{spot:.5g} mm'),
        ('波前曲率半径', f'{z + zr*zr/z:.5g} mm' if z else '平面波前（曲率为零）'),
        ('古依相移', f'{np.degrees(np.arctan(z/zr)):.4g}°'), ('远场发散半角', f'{1000*lam/(pi*a):.4g} mrad')])


def gaussian_lens(v):
    a, f, s = v['w0'], v['f'], v['s']
    lam = v['w'] * 1e-6
    zr = pi*a*a/lam
    def output(dist):
        q = dist + 1j*zr
        return q/(1-q/f)
    q = output(s)
    waist = np.sqrt(lam*q.imag/pi)
    image = None if s == f else f*s/(s-f)
    # Keep the optical train legible even when the geometric image recedes to infinity.
    extent = max(s, f, abs(q.real), 1.)
    show_image = image is not None and abs(image) < 4*extent
    z = np.linspace(min(-s, -extent*.15, -q.real, image if show_image else 0)-.1*extent,
                    max(f, -q.real, image if show_image else 0)+.35*extent, 901)
    radius = np.where(z < 0, a*np.hypot(1, (z+s)/zr), waist*np.hypot(1, (z+q.real)/q.imag))
    p = _caustic(z, radius, '薄透镜两侧光束（轴向位置相对透镜）')
    for pos, name in [(-s, '入腰'), (0, '透镜'), (-q.real, '出腰')]:
        _plane(p, pos, name)
    if show_image:
        _plane(p, image, '几何像')
    else:
        p.name += ' · 几何像在图外' if image is not None else ' · 几何像在无穷远'
    d = np.linspace(0, 400, 401)
    qs = output(d)
    tr = Trace(d, [('出腰半径 / μm', 1000*np.sqrt(lam*qs.imag/pi)), ('位置 / mm', -qs.real)],
               '移动入射束腰', 's / mm', 'μm；mm', s, 's')
    return Result([p], tr, [('出射束腰半径', f'{waist:.5g} mm'), ('出射束腰位置', f'{-q.real:.5g} mm'),
        ('几何共轭像距', '无穷远（平行出射）' if image is None else f'{image:.5g} mm'),
        ('束腰缩放比', f'{waist/a:.5g}'), ('出射瑞利长度', f'{q.imag:.5g} mm')])


def _mode_panels(x, field, intensity, title):
    panels = [panel(intensity, title, x, x), panel(np.angle(field), '横截面相位 / rad', x, x, palette='phase')]
    for p in panels:
        p.equal = True
    return panels


def hermite_gauss(v):
    m, n = int(v['m']), int(v['n'])
    t = v['z_ratio']
    w = v['w0'] * np.hypot(1, t)
    x = np.linspace(-4*w, 4*w, 321)
    u = np.sqrt(2)*x/w
    def mode(j):
        return eval_hermite(j, u)*np.exp(-u*u/2) / np.sqrt(2**j*factorial(j))
    amp = np.sqrt(2/pi)/w * mode(n)[:, None]*mode(m)
    gouy = (m+n+1)*np.arctan(t)
    field = amp*np.exp(1j*(t*(x[:, None]**2+x**2)/w**2-gouy))
    intensity = amp**2
    i, j = np.unravel_index(np.argmax(intensity), intensity.shape)
    tr = Trace(x, [('横切', intensity[i]), ('纵切', intensity[:, j])], '过最亮点的正交截线', '横向坐标 / mm', '归一功率密度 / mm⁻²')
    return Result(_mode_panels(x, field, intensity, 'HG 模态光强'), tr,
        [('模态记号', f'TEM{m}{n}'), ('M²x / M²y', f'{2*m+1} / {2*n+1}'),
         ('总古依相移', f'{np.degrees(gouy):.5g}°'), ('暗节线数', str(m+n))])


def laguerre_gauss(v):
    p, ell, w = int(v['p']), int(v['l']), v['w0']
    h = abs(ell)
    def envelope(r):
        u = np.sqrt(2)*r/w
        return u**h * eval_genlaguerre(p, h, u*u)*np.exp(-u*u/2)
    r = np.linspace(0, 5*w, 1001)
    radial = envelope(r)**2
    i = np.argmax(radial)
    peak = (w*np.sqrt(h/2) if p == 0 else 0. if i == 0 else
            minimize_scalar(lambda a: -envelope(a)**2, bounds=(r[i-1], r[i+1]), method='bounded').x)
    x = np.linspace(-4*w, 4*w, 513)
    X, Y = np.meshgrid(x, x)
    field = envelope(np.hypot(X, Y))*np.exp(1j*ell*np.arctan2(Y, X))
    if v['view']:
        kx = 2*pi*np.sin(v['tilt']*1e-3)/.000532
        observed = abs(field + .7*np.sqrt(radial.max())*np.exp(1j*kx*X))**2
    else:
        observed = abs(field)**2
    tr = Trace(r, [('径向光强', radial)], '穿过涡旋轴的径向剖面', 'r / mm', '相对强度', peak)
    return Result(_mode_panels(x, field, observed, '叉形干涉' if v['view'] else 'LG 模态光强'), tr,
        [('拓扑荷', str(ell)), ('单光子轨道角动量', f'{ell} ℏ'), ('光束质量 M²', str(2*p+h+1)),
         ('最亮峰半径', f'{peak:.5g} mm'), ('总模态阶数', str(2*p+h))])


def beam_m2(v):
    lam, a, quality = v['w']*1e-6, v['w0'], v['m2']
    zr = pi*a*a/(quality*lam)
    # Both near-waist and far-field samples are needed to identify divergence.
    stations = zr*np.array([-3, -2.5, -2, -.8, -.4, 0, .4, .8, 2, 2.5, 3])
    measured = a*np.hypot(1, stations/zr)*(1+np.random.default_rng(42).normal(size=11)*v['noise']/100)
    A, B, C = np.polynomial.polynomial.polyfit(stations, measured**2, 2)
    wfit = np.sqrt(A-B*B/(4*C))
    theta = np.sqrt(C)*1000
    mfit = wfit*theta*pi/(1000*lam)
    extent = max(180., 3*zr)
    z = np.linspace(-extent, extent, 601)
    ideal = a*np.hypot(1, z/(quality*zr))
    p = _caustic(z, a*np.hypot(1, z/zr), '实际二阶矩包络与理想基模（虚线）')
    p.paths.extend([(z, ideal, 'vector'), (z, -ideal, 'vector')])
    _plane(p, v['z_probe'], '采样屏')
    p.pick_x = 'z_probe'
    tr = Trace(z, [('二次拟合', np.sqrt(A+B*z+C*z*z)), ('理想基模', ideal)],
               '十一站二阶矩束宽测量', 'z / mm', '半径 / mm', v['z_probe'], 'z_probe')
    # Trace uses a common x axis; draw the actual discrete stations in the panel.
    for j, (pos, width) in enumerate(zip(stations, measured), 1):
        p.probes.append((str(j), pos, width))
    tr.curves.append(('样本连线（站间插值）', np.interp(z, stations, measured)))
    return Result([p], tr, [('设定 M²', f'{quality:g}'), ('ISO 拟合 M²', f'{mfit:.5g}'),
        ('拟合束腰', f'{wfit:.5g} mm'), ('拟合发散半角', f'{theta:.5g} mrad'), ('光束参数积', f'{theta*wfit:.5g} mm·mrad')])


def cavity_stability(v):
    L = v['L']
    c1, c2 = v['inv_r1']/1000, v['inv_r2']/1000
    g1, g2 = 1-L*c1, 1-L*c2
    prod = g1*g2
    marginal = min(abs(prod), abs(prod-1)) < 1e-13
    stable = 0 < prod < 1 and not marginal
    axis = np.linspace(min(-2., g1-.08, g2-.08), max(2., g1+.08, g2+.08), 321)
    G = axis[:, None]*axis
    diagram = panel(((G>0)&(G<1)).astype(float)*.45, '双曲线内的同号区域稳定', axis, axis, 'g₁', 'g₂')
    diagram.equal = True
    diagram.probes.append(('工作点', g1, g2))
    diagram.paths.extend([([g1-.07, g1+.07], [g2, g2], 'marker'), ([g1, g1], [g2-.07, g2+.07], 'marker')])
    z = np.linspace(0, L, 401)
    if stable:
        den = g1+g2-2*prod
        z0 = L*g2*(1-g1)/den
        zr = L*np.sqrt(prod*(1-prod))/abs(den)
        waist = np.sqrt(zr*v['w']*1e-6/pi)
        widths = waist*np.hypot(1, (z-z0)/zr)
        p = _caustic(z, widths, '腔内基模')
        tr = Trace(z, [('光斑半径', widths)], '两端镜之间的本征模', 'z / mm', 'w / mm')
        spots, waist_text = f'{widths[0]:.5g} / {widths[-1]:.5g} mm', f'{waist:.5g} mm'
    else:
        # Unfold four round trips; each reflection changes slope by -2y/R.
        x = np.linspace(0, 8*L, 401)
        height, slope = .05, .0001
        vertices = [height]
        for c in (c2, c1)*4:
            height += L*slope
            vertices.append(height)
            slope -= 2*c*height
        ray = np.interp(x, np.arange(9)*L, vertices)
        y = np.linspace(-1.1*max(abs(ray)), 1.1*max(abs(ray)), 151)
        p = panel(np.zeros((len(y), len(x))), '展开光程：四次往返的近轴光线', x, y)
        for k in (-1, -.5, .5, 1):
            p.paths.append((x, k*ray, 'trajectory'))
        lengths = np.linspace(50, 500, 451)
        tr = Trace(lengths, [('g₁g₂', (1-lengths*c1)*(1-lengths*c2))], '改变腔长的稳定性', 'L / mm', 'g₁g₂', L, 'L')
        spots = waist_text = '不指定本征模'
    return Result([diagram, p], tr, [('稳定因子 g₁ / g₂', f'{g1:.5g} / {g2:.5g}'), ('乘积 g₁g₂', f'{prod:.6g}'),
        ('腔型判定', '稳腔' if stable else '临界' if marginal else '非稳腔'), ('腔内束腰', waist_text), ('端镜光斑', spots)])


@lru_cache(maxsize=8)
def _rates(r, tf, tc):
    def rhs(t, state):
        n, photons = state
        return ((r-n-n*photons)/tf, (n-1)*photons/tc+1e-5*n/tf)
    sol = solve_ivp(rhs, (0., 150.), (0., 0.), method='LSODA', rtol=2e-7, atol=1e-11, dense_output=True)
    if not sol.success:
        raise RuntimeError(sol.message)
    t = np.union1d(sol.t, np.linspace(0, 150, 1501))
    n, photons = sol.sol(t)
    return t, n, photons


def laser_rates(v):
    r, tf, tc, now = v['pump'], v['tau_f'], v['tau_c']*.001, v['time']
    t, n, ph = _rates(r, tf, tc)
    ss = max(r-1, 0.)
    ns = min(r, 1.)
    nc, pc = np.interp(now, t, n), np.interp(now, t, ph)
    # Phase portrait includes the vector speed field as well as the actual orbit.
    x = np.linspace(0, max(ns, max(n))*1.08, 201)
    y = np.linspace(0, max(ss, max(ph), 1e-8)*1.08, 181)
    X, Y = np.meshgrid(x, y)
    speed = np.hypot((r-X-X*Y)/tf, (X-1)*Y/tc+1e-5*X/tf)
    p = panel(np.log1p(speed), '相平面：背景为变化速率', x, y, '反转 n', '光子数 φ')
    p.paths.append((n, ph, 'trajectory'))
    p.probes.extend([('当前', nc, pc), ('无种子稳态', ns, ss)])
    tr = Trace(t, [('光子数 φ', ph), ('反转 n', n)], '泵浦阶跃后的开启过程', '时间 / µs', '归一化量', now, 'time')
    state = ('低于阈值' if r<1 else '阈值处' if r==1 else '稳态出光' if abs(pc-ss)<.02*ss and abs(nc-1)<.01
             else '建立反转' if nc<1 and pc<1e-3 else '开启振荡')
    return Result([p], tr, [('泵浦阈值比', f'{r:g}'), ('无种子极限稳态光子数', f'{ss:.5g}'),
        ('弛豫频率', f'{np.sqrt(ss/(tf*tc))/(2*pi):.5g} MHz' if r>1 else '无阈上振荡'),
        ('小信号阻尼时间', f'{2*tf/r:.5g} µs' if r>1 else '不适用'), ('当前态', state), ('当前 n / φ', f'{nc:.4g} / {pc:.4g}')])


def _fwhm(t, power):
    i = int(np.argmax(power))
    half = power[i]/2
    left = np.flatnonzero(power[:i] < half)[-1]
    right = i + np.flatnonzero(power[i:] < half)[0]
    def crossing(a, b):
        return t[a]+(t[b]-t[a])*(half-power[a])/(power[b]-power[a])
    return crossing(right-1, right)-crossing(left, left+1)


@lru_cache(maxsize=12)
def _qswitch(r):
    seed = 1e-9
    nf = brentq(lambda n: r-n-np.log(r/n), 1e-8, 1-1e-9)
    peak = r-1-np.log(r)
    step = .015
    t = np.arange(0, np.log(1/seed)/(r-1)+40/(1-nf), step)
    state = np.empty((len(t), 2))
    state[0] = r, seed
    def rhs(y):
        n, ph = y
        return np.array([-n*ph, (n-1)*ph])
    for j, cur in enumerate(state[:-1]):
        k1 = rhs(cur)
        k2 = rhs(cur + step*k1/2)
        k3 = rhs(cur + step*k2/2)
        k4 = rhs(cur + step*k3)
        state[j+1] = cur + step*(k1+2*k2+2*k3+k4)/6
    return t, state[:, 0], state[:, 1], peak, nf


def qswitch_modelock(v):
    if not v['mode']:
        r = v['r']
        t, n, power, peak, nf = _qswitch(r)
        # Fix the opened cavity lifetime to 1 ns, hence t is numerically in ns.
        tr = Trace(t, [('瞬时功率', power), ('反转', n)], '开关打开后的单次释放', 't / ns', '归一化量')
        readings = [('归一化峰值功率', f'{power.max():.6g}'), ('守恒律峰值（零种子极限）', f'{peak:.6g}'),
                    ('脉冲半高宽', f'{_fwhm(t, power):.5g} ns'), ('能量提取效率', f'{100*(r-nf)/r:.4g}%'),
                    ('末态反转：积分 / 理论', f'{n[-1]:.5g} / {nf:.5g}'), ('峰值 / 种子功率', f'{power.max()/power[0]:.5g}')]
        unit = 'ns'
    else:
        N, period = int(v['N_modes']), 1000/v['fsr']  # GHz -> ps
        phase = np.random.default_rng(42).uniform(-pi, pi, N)
        def pulse(t, phases):
            return abs(np.exp(1j*(2*pi*t[:, None]/period*np.arange(N)+phases)).sum(axis=1))**2
        cycle = np.arange(4096)/4096*period
        phases = phase*v['phase_jitter']
        center = cycle[np.argmax(pulse(cycle, phases))]
        t = center + np.linspace(-1.5, 1.5, 6145)*period
        power = pulse(t, phases)
        middle = slice(2048, 4097)
        width = _fwhm(t[middle], power[middle])
        tr = Trace(t, [('锁模输出', power), ('随机相位对照', pulse(t, phase))], '等幅纵模的相干叠加', 't / ps', '单模功率为 1')
        readings = [('峰值 / 单模功率', f'{max(power):.6g}'), ('脉冲半高宽', f'{width:.5g} ps'),
                    ('重复周期', f'{period:.6g} ps'), ('锁模相干度 P峰/N²', f'{max(power)/N**2:.5g}'),
                    ('峰均功率比', f'{max(power)/N:.5g}')]
        unit = 'ps'
    # Fixed transverse Gaussian profile: this is a space-time irradiance map, not a spectrogram.
    axis = np.linspace(t[0], t[-1], 1001)
    y = np.linspace(-1, 1, 101)
    image = np.exp(-2*(y[:, None]/.4)**2)*np.interp(axis, t, power)
    p = panel(image, '时空光强：固定 0.4 mm 横模', axis, y, unit, 'mm')
    return Result([p], tr, readings)


def _exp(fn, title, group, question, eq, assumption, *knobs):
    return Experiment(fn.__name__, title, group, title, question, eq, assumption, knobs, fn)


BEAMS = '高斯光束与横模'
DYNAMICS = '激光动力学'
WAVE = Knob('w', '波长', 'nm', 400, 1064, 1, 532)
MODE_WAIST = Knob('w0', '基模束腰', 'mm', .2, 1.5, .01, .5)
EXPERIMENTS = (
    _exp(gaussian_beam, '基模高斯光束与古依相移', BEAMS, '波前在哪里弯曲得最强？', 'ζ = arctan(z/zR)', '单色近轴基模，自由传播。',
         WAVE, Knob('w0', '束腰半径', 'mm', .10, 1.50, .01, .35), Knob('z', '观察截面位置', 'mm', -400, 400, 1, 0)),
    _exp(gaussian_lens, '高斯光束的薄透镜变换（q 参数）', BEAMS, '束腰会落在几何像面吗？', 'q₂ = q₁/(1−q₁/f)', '无像差薄透镜，无孔径截断。',
         WAVE, Knob('w0', '入射束腰半径', 'mm', .15, 2, .01, .50), Knob('f', '透镜焦距', 'mm', 30, 250, 1, 100), Knob('s', '入腰至透镜距离', 'mm', 0, 400, 1, 100)),
    _exp(hermite_gauss, '厄米-高斯（HG）高阶横模', BEAMS, '暗节线与相位翻转如何对应？', 'M²x = 2m+1', '单位总功率，省略公共载波相位。',
         Knob('m', '横向阶数', '', 0, 5, 1, 2), Knob('n', '纵向阶数', '', 0, 5, 1, 1), MODE_WAIST, Knob('z_ratio', '传播位置 z/zR', '', 0, 3, .05, 0)),
    _exp(laguerre_gauss, '拉盖尔-高斯（LG）涡旋光束', BEAMS, '改变拓扑荷符号，叉纹如何变化？', 'Lz = ℓℏ', '532 nm 束腰面，参考波在 x 方向倾斜。',
         Knob('p', '径向阶数', '', 0, 3, 1, 0), Knob('l', '拓扑荷数', '', -4, 4, 1, 2), MODE_WAIST, Knob('tilt', '参考波倾角', 'mrad', 0, 6, .1, 2.5), choice('view', '观察方式', ('光强与螺旋相位', '与平面波叉形干涉'))),
    _exp(beam_m2, '光束质量 M² 因子测量', BEAMS, '测得的束宽如何给出发散角？', 'W² = A+Bz+Cz²', '以二阶矩半径建模；图像采用等宽高斯示意。',
         WAVE, Knob('w0', '真实束腰半径', 'mm', .15, 1., .01, .30), Knob('m2', '光束质量因子', '', 1., 5., .1, 1.8), Knob('z_probe', '采样屏位置', 'mm', -180, 180, 1, 60), Knob('noise', '采样噪声', '%', 0, 5, .1, 1.)),
    _exp(cavity_stability, '两镜激光腔稳定图（g₁g₂）', '光学谐振腔', '哪些镜对能够约束高斯本征模？', '0 < g₁g₂ < 1', '球面镜、均匀介质；临界点单列。',
         Knob('L', '腔长', 'mm', 50, 500, 1, 200), Knob('inv_r1', '镜 1 曲率', 'm⁻¹', -8, 8, .1, 3.), Knob('inv_r2', '镜 2 曲率', 'm⁻¹', -8, 8, .1, 3.), Knob('w', '波长', 'nm', 400, 1064, .1, 632.8)),
    _exp(laser_rates, '激光速率方程与弛豫振荡', DYNAMICS, '阈上开启为何出现尖峰？', 'ω²ro = (r−1)/(τf τc)', '四能级单模阶跃泵浦；自发种子 β=10⁻⁵。',
         Knob('pump', '归一化泵浦比', '', .4, 5, .1, 2.2), Knob('tau_f', '荧光寿命', 'µs', 5, 200, 1, 50), Knob('tau_c', '光子寿命', 'ns', 1, 40, 1, 10), Knob('time', '观察时刻', 'µs', 0, 150, .1, 40)),
    _exp(qswitch_modelock, '调 Q 巨脉冲与锁模超短脉冲', DYNAMICS, '释放储能与相干叠加怎样产生脉冲？', 'φ峰 = r−1−ln r', '调 Q 时 τc=1 ns，忽略泵浦及荧光衰减；锁模采用等间距等幅纵模。',
         choice('mode', '工作方式', ('主动调 Q 巨脉冲', '多纵模锁模超短脉冲')), Knob('r', '初始反转比', '', 1.5, 6, .1, 3.5), Knob('N_modes', '锁定纵模数', '', 3, 31, 2, 11), Knob('fsr', '自由光谱范围', 'GHz', .5, 5, .1, 1.5), Knob('phase_jitter', '相位失锁抖动', '', 0, 1, .02, 0)),
)
