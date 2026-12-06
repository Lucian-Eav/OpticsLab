"""Incoherent image quality, coherent 4f filtering, and a calibrated grating spectrometer."""
from functools import lru_cache, reduce
from math import gcd

import numpy as np

from ..model import Experiment, Knob, Result, Trace, choice, panel, wave_knob


# Object-space image coordinates in µm, transverse spatial frequencies in cycles/µm.
SIZE, DX = 256, .125
X = (np.arange(SIZE) - SIZE // 2) * DX
F = np.fft.fftfreq(SIZE, DX)
FREQ2 = F[None, :]**2 + F[:, None]**2


@lru_cache(maxsize=12)
def imaging_pupil(na, wavelength_nm, defocus):
    wave = wavelength_nm / 1000
    support = FREQ2 <= (na / wave)**2
    phase = 2*np.pi*defocus/wave * (np.sqrt(1 - wave**2 * FREQ2[support]) - 1)
    pupil = np.zeros_like(FREQ2, dtype=complex)
    pupil[support] = np.exp(1j*phase)
    psf = np.abs(np.fft.ifft2(pupil))**2
    otf = np.fft.fft2(psf / psf.sum()).real
    return pupil, otf


def shifted_star(pupil, position):
    field = np.fft.ifft2(pupil * np.exp(-2j*np.pi * F * position)[None, :])
    return np.fft.fftshift(abs(field)**2)


def star_valley(line, separation, rayleigh):
    """Require a local maximum near each star and an interior valley below both."""
    peaks = np.flatnonzero((line[1:-1] > line[:-2]) & (line[1:-1] >= line[2:])) + 1
    indices = []
    for centre in (-separation/2, separation/2):
        group = peaks[np.abs(X[peaks] - centre) <= min(.48*separation, .52*rayleigh) + DX/2]
        if not len(group):
            return None
        indices.append(group[np.argmax(line[group])])
    left, right = indices
    if right <= left + 1:
        return None
    valley, weak = np.min(line[left:right+1]), min(line[left], line[right])
    return (X[right]-X[left], valley / weak) if valley < weak else None


def bar_target(freq):
    period = 1/freq
    xx, yy = X[None, :], X[:, None]
    # A three-bar element in each orientation; detector section crosses vertical bars.
    half_len = min(1.8*period, 6.)
    bars = np.zeros((SIZE, SIZE), dtype=bool)
    for order in (-1, 0, 1):
        bars |= (abs(xx-order*period) <= period/4) & (abs(yy-7) <= half_len)
        bars |= (abs(yy+7-order*period) <= period/4) & (abs(xx) <= half_len)
    return .10 + .80*bars


def sinusoid_contrast(line, frequency):
    phase = 2*np.pi*frequency*X
    offset, cosine, sine = np.linalg.lstsq(np.stack((np.ones_like(X), np.cos(phase), np.sin(phase)), axis=1),
                                            line, rcond=None)[0]
    return np.hypot(cosine, sine)/offset


def imagequality(v):
    na, wave, z = v['na'], v['w'], v['defocus']
    pupil, otf = imaging_pupil(na, wave, z)
    n = SIZE // 2
    freq = v['frequency']/1000
    cutoff = 2*na/(wave/1000)
    rayleigh = .61*(wave/1000)/na
    mode = int(v['target'])
    y = 0.
    extra = []
    if mode == 0:
        sep = v['separation']
        left, right = shifted_star(pupil, -sep/2), shifted_star(pupil, sep/2)
        combined = left + v['ratio']*right
        image = combined / max(combined.max(), 1e-20)
        profile = image[n]
        valley = star_valley(profile, sep, rayleigh)
        extra = [('实测峰距', '未见两个中心峰' if valley is None else f'{valley[0]:.3f} μm'),
                 ('谷底 / 较弱峰', '—' if valley is None else f'{valley[1]:.3f}')]
        curves = [('双星像', profile), ('弱星单独成像', v['ratio']*right[n] / combined.max())]
    elif mode == 1:
        obj = bar_target(freq)
        image = np.fft.ifft2(np.fft.fft2(obj)*otf).real
        y = 7.
        row = np.argmin(abs(X-y))
        profile = image[row]
        section = profile[abs(X) <= 1/freq]
        high, low = section.max(), section.min()
        extra = [('三线中央区对比度', f'{(high-low)/(high+low):.3f}'), ('线对周期', f'{1/freq:.3f} μm')]
        curves = [('靶像截线', profile), ('物面截线', obj[row])]
    else:
        # Infinite sinusoidal intensity target, sampled at the exact frequency requested.
        transfer = np.interp(freq, F[:n], otf[0, :n], right=0.) if freq < cutoff else 0.
        clean = .5 + .4*np.cos(2*np.pi*freq*X)
        profile = .5 + (clean-.5)*transfer
        image = np.broadcast_to(profile, (SIZE, SIZE))
        modulation = sinusoid_contrast(profile, freq)
        extra = [('物 / 像调制度', f'0.800 / {modulation:.3f}'), ('正弦靶实测 MTF', f'{modulation/.8:.3f}')]
        curves = [('像面正弦', profile), ('物面正弦', clean)]
    # Use the same fixed magnification for all double-star exposures so peak
    # separations remain comparable as NA changes.
    region = slice(n-52,n+53) if mode==0 else slice(None)
    axis = X[region]
    camera = panel(image[region,region], ('双星像', '三线靶像', '正弦靶像')[mode], axis, axis, 'μm', 'μm')
    camera.paths.append((axis[[0,-1]], [y, y], 'section'))
    trace = Trace(axis, [(label, line[region]) for label,line in curves], '标记行的横向强度',
                  '物方等效坐标 / μm', '相对强度')
    if v['plot']:
        spatial = np.linspace(0, max(1.12*cutoff, freq*1.08), 301)
        rho = np.clip(spatial/cutoff, 0, 1)
        ideal = 2/np.pi*(np.arccos(rho)-rho*np.sqrt(1-rho*rho))
        mtf = abs(np.interp(spatial, F[:n], otf[0, :n], right=0.))
        mtf[spatial >= cutoff] = 0.
        trace = Trace(1000*spatial, [('当前像面', mtf), ('圆瞳合焦解析值', ideal)],
                      '非相干调制传递函数', '空间频率 / 线对·mm⁻¹', 'MTF', v['frequency'], 'frequency')
    return Result([camera], trace, extra + [('等亮双星瑞利间隔', f'{rayleigh:.3f} μm'),
                  ('非相干截止频率', f'{1000*cutoff:.0f} 线对/mm')],
                  '截线穿过图中的点划线。双星按本帧峰值曝光，正弦靶用中央截线拟合调制度。')


# Equal-focal-length 4f relay. Image coordinates follow the object orientation
# (the physical detector is read in inverted axes). Field and power remain distinct.
FSIZE, FDX, FOCAL_MM, LASER_MM = 240, .01, 150., .000532
FX = (np.arange(FSIZE) - FSIZE//2)*FDX
FP = np.fft.fftshift(np.fft.fftfreq(FSIZE, FDX))*FOCAL_MM*LASER_MM
ORDER_PITCH = 10*(FP[1]-FP[0])
NOISE_CENTRE = (25*(FP[1]-FP[0]), 18*(FP[1]-FP[0]))


@lru_cache(maxsize=2)
def fourier_object(target):
    x, y = FX[None, :], FX[:, None]
    if target == 0:
        # A smooth amplitude grating with both even and odd Fourier coefficients.
        phase = 2*np.pi*10*x/(FSIZE*FDX)
        row = .42 + .22*np.cos(phase) + .112*np.cos(2*phase) + .065*np.cos(3*phase) + .033*np.cos(4*phase)
        clean = np.broadcast_to(row, (FSIZE, FSIZE))
        obj = clean
    else:
        clean = .32 + .28*np.exp(-((x+.33)**2/.26+(y-.14)**2/.48))
        ring = np.hypot(x-.27, y+.12)
        clean += .23*np.exp(-((ring-.315)/.045)**2)
        for xx in (-.61, -.47, -.33):
            clean += .13*np.exp(-((x-xx)/.039)**6-((y+.42)/.25)**6)
        envelope = np.exp(-.5*(((x-.10)/.39)**2+((y+.03)/.33)**2))
        obj = clean + .205*envelope*np.cos(2*np.pi*(25*x+18*y)/(FSIZE*FDX))
    return clean, obj, np.fft.fftshift(np.fft.fft2(obj))


def fourier_mask(v):
    mode = int(v['mask'])
    x, y = FP[None, :], FP[:, None]
    if mode == 0:
        return np.ones((FSIZE, FSIZE), dtype=bool)
    if mode >= 4:
        order = np.floor(x/ORDER_PITCH + .5).astype(int)
        return np.broadcast_to(order % 2 == mode-4, (FSIZE, FSIZE))
    mask = (x-v['mask_x'])**2 + (y-v['mask_y'])**2 <= v['radius']**2
    if mode == 3:
        mask |= (x+v['mask_x'])**2 + (y+v['mask_y'])**2 <= v['radius']**2
    return mask if mode == 1 else ~mask


def measured_period(line, pitch):
    """Smallest period on the sampled interval from all significant signed harmonics."""
    ampl = abs(np.fft.fft(line))/len(line)
    bins = np.rint(np.fft.fftfreq(len(line))*len(line)).astype(int)
    harmonics = abs(bins[(bins != 0) & (ampl > max(2e-9, ampl.max()*1e-6))])
    return len(line)*pitch / reduce(gcd, harmonics.tolist()) if len(harmonics) else None


def _filter_overlay(picture, v):
    mode = int(v['mask'])
    if 1 <= mode <= 3:
        picture.pick_x, picture.pick_y = 'mask_x', 'mask_y'
        signs = (1, -1) if mode == 3 else (1,)
        t = np.linspace(0, 2*np.pi, 99)
        for sign in signs:
            x, y = sign*v['mask_x'], sign*v['mask_y']
            picture.paths.append((x+v['radius']*np.cos(t), y+v['radius']*np.sin(t), 'marker'))
        picture.probes = [('滤片', v['mask_x'], v['mask_y'])]
    elif mode >= 4:
        for k in range(-6, 7):
            if k % 2 != mode-4:
                x = k*ORDER_PITCH
                picture.paths.append(([x, x], picture.ylim, 'section'))


def fourierbench(v):
    target = int(v['object'])
    clean, obj, spectrum = fourier_object(target)
    filtered = spectrum * fourier_mask(v)
    field = np.fft.ifft2(np.fft.ifftshift(filtered))
    image = abs(field)**2
    raw = obj**2
    camera = panel(image, '滤后像', FX, FX)
    power = abs(spectrum / spectrum.size)**2
    # Logarithmic display reveals weak satellites; numerical propagation uses linear field.
    db = 10*np.log10(np.maximum(power/power.max(), 1e-8))
    crop = slice(FSIZE//2-56, FSIZE//2+57)
    pupil = panel(np.clip((db[crop, crop]+65)/65, 0, 1), '入射频谱（dB）', FP[crop], FP[crop])
    _filter_overlay(pupil, v)
    reference = panel(raw, '未滤像', FX, FX)
    idx = FSIZE//2
    transmission = np.sum(abs(filtered)**2)/np.sum(abs(spectrum)**2)
    readings = [('通过光功率', f'{100*transmission:.2f} %')]
    if not target:
        for label, line in (('重建复场周期', field[idx]), ('相机强度周期', image[idx])):
            period = measured_period(line, FDX)
            readings.append((label, '无周期变化' if period is None else f'{period:.3f} mm'))
        readings.append(('相邻衍射级间距', f'{ORDER_PITCH:.3f} mm'))
    else:
        dirty_error = np.sqrt(np.mean((raw-clean**2)**2))
        residual = np.sqrt(np.mean((image-clean**2)**2))
        reduction = round(100*(1-residual/dirty_error), 1) + 0.
        readings += [('未滤强度 RMS 误差', f'{dirty_error:.4f}'), ('滤后强度 RMS 误差', f'{residual:.4f}'),
                     ('误差下降', f'{reduction:.1f} %')]
    curves = [('未滤强度', raw[idx]), ('滤后强度', image[idx])]
    if v['profile']:
        curves = [('像场实部', field[idx].real), ('像场虚部', field[idx].imag)]
    trace = Trace(FX, curves, '中央截线 · ' + ('复场分量' if v['profile'] else '相机强度'), '物方等效坐标 / mm',
                  '场振幅' if v['profile'] else '相对强度')
    return Result([camera, pupil, reference], trace, readings,
                  '频谱亮度显示 −65 至 0 dB。移动圆形滤片时点选频谱，双挡片自动移动到一对共轭位置。')


# Ideal reflection grating and ideal sine-condition camera. The auxiliary encoder
# constants only generate detector data; the student's wavelength fit uses cursor readings.
D_NM = 1e6/600
ENCODER_ZERO, ENCODER_SCALE = 600., 8192.
REFERENCE = (585., 595.)
UNKNOWN = (589.02, 589.62)
UV_LINE = 294.555
CURSORS = ('ref_a', 'ref_b', 'line_a', 'line_b')


def detector_position(wavelength_nm, v):
    return ENCODER_ZERO + ENCODER_SCALE*(v['order']*wavelength_nm/D_NM - np.sin(np.radians(v['incidence'])))


def grating_line(u, wavelength_nm, v):
    """Finite array factor × scalar blaze-facet envelope, normalised to incident flux."""
    alpha = np.radians(v['incidence'])
    blaze = np.radians(v['blaze'])
    beta = np.arcsin(np.clip((np.asarray(u)-ENCODER_ZERO)/ENCODER_SCALE, -1, 1))
    mismatch = D_NM*(np.sin(alpha)+np.sin(beta))/wavelength_nm
    reduced = mismatch-np.rint(mismatch)
    array = np.sinc(v['grooves']*reduced)/np.sinc(reduced)
    facet = np.sinc(D_NM*(np.sin(alpha-blaze)+np.sin(beta-blaze))/(wavelength_nm*np.cos(blaze)))
    return (array*facet)**2


def focus_window(v, reference):
    low, high = (581., 599.) if reference else (586., 593.)
    return tuple(float(detector_position(w, v)) for w in (low, high))


def calibration(ref_a, ref_b):
    if min(ref_a, ref_b) <= 0 or ref_b <= ref_a:
        return None
    slope = (REFERENCE[1]-REFERENCE[0])/(ref_b-ref_a)
    return slope, REFERENCE[0]-slope*ref_a


def peak_width(x, y):
    """Interpolate both half-maximum crossings adjacent to the principal peak."""
    peak = np.argmax(y)
    half = .5*y[peak]
    left, right = np.flatnonzero(y[:peak] < half), np.flatnonzero(y[peak+1:] < half)
    if not len(left) or not len(right):
        return None
    a, b = left[-1], peak+1+right[0]
    rising = np.interp(half, y[a:a+2], x[a:a+2])
    falling = np.interp(half, y[[b,b-1]], x[[b,b-1]])
    return falling-rising


def gratingspec(v):
    active = int(v['cursor'])
    ref = active < 2
    key = CURSORS[active]
    window = focus_window(v, ref)
    u = np.linspace(*window, 1801)
    lines = REFERENCE if ref else UNKNOWN
    signal = .54*grating_line(u, lines[0], v) + .40*grating_line(u, lines[1], v)
    contamination = np.zeros_like(u)
    if not ref and v['uv']:
        contamination = .28*grating_line(u, UV_LINE, v)
        signal += contamination
    height = .19*(window[1]-window[0])
    y = np.linspace(-height, height, 75)
    camera = panel(signal[None, :]*np.exp(-(y[:,None]/(.64*height))**8),
                   '参考灯谱线' if ref else '未知灯谱线', u, y, '格', '格')
    camera.pick_x = key
    for i in ((0, 1) if ref else (2, 3)):
        position = v[CURSORS[i]]
        if window[0] <= position <= window[1]:
            camera.paths.append(([position, position], [y[0], y[-1]], 'marker' if i == active else 'section'))
    selected = v[key] if window[0] <= v[key] <= window[1] else None
    curves = [('传感器信号', signal)]
    if not ref and v['uv']:
        curves.append(('紫外高阶贡献', contamination))
    trace = Trace(u, curves, '探测器横向谱线 · 点击峰顶移动当前游标', '探测器刻度 u / 格', '相对强度', selected, key)
    ref_window = focus_window(v, True)
    fit = calibration(v['ref_a'], v['ref_b']) if all(ref_window[0] <= v[k] <= ref_window[1] for k in CURSORS[:2]) else None
    measured = []
    unknown_window = focus_window(v, False)
    for k in CURSORS[2:]:
        measured.append(fit[0]*v[k]+fit[1] if fit and unknown_window[0] <= v[k] <= unknown_window[1] else None)
    readings = [('两点标定斜率', f'{fit[0]:.5f} nm/格' if fit else '依次点取两条标线'),
                ('未知双线实测波长', ' / '.join('待取点' if w is None else f'{w:.3f}' for w in measured)+' nm')]
    if None not in measured:
        readings.append(('双线实测间隔', f'{measured[1]-measured[0]:.3f} nm'))
    # Report the width sampled on the first reference line alone, independent of any unknown label.
    peak = detector_position(REFERENCE[0], v)
    step_null = ENCODER_SCALE*REFERENCE[0]/(D_NM*v['grooves'])
    scan = peak + np.linspace(-2*step_null, 2*step_null, 401)
    intensity = grating_line(scan, REFERENCE[0], v)
    width = peak_width(scan, intensity)
    readings.extend([('标线 A 半高全宽', '—' if width is None else f'{width:.3f} 格'),
                     ('标线 A 相对闪耀效率', f'{100*intensity[len(scan)//2]:.1f} %'),
                     ('理论分辨本领 |m|N', f'{int(v["order"]*v["grooves"])}')])
    if not ref and v['uv']:
        readings.append(('同角度重叠', f'紫外 {2*int(v["order"])} 级 / 可见 {int(v["order"])} 级'))
    if v['reveal']:
        readings.append(('未知灯标称值', f'{UNKNOWN[0]:.3f} / {UNKNOWN[1]:.3f} nm'))
    return Result([camera], trace, readings, '选择标线 A、B 和未知线 1、2 后分别点峰。改变入射角或级次后须重新取四点。')


EXPERIMENTS = (
    Experiment('imagequality', '双星分辨与调制传递', '教材 §6.4、§7.1–7.5 · 第六章课件第 105–124 页',
               '换上亮度不等的双星、三线靶或正弦靶，调节物镜孔径和焦面，从实测峰谷及调制度判断成像质量。',
               '等亮双星的瑞利间距能否预测暗伴星可见性？同一物镜对不同空间频率传递多少对比度？',
               'I像 = I物 ∗ |h|²；MTF = M像/M物；νc = 2NA/λ',
               '单色非相干标量成像，均匀圆瞳和理想像元。坐标折算至物方，离焦相位取自角谱传播。',
               (choice('target', '测试物', ('非相干双星', '双向三线靶', '正弦调制度靶')),
                wave_knob(), Knob('na','物镜数值孔径 NA','',.10,.60,.01,.28),
                Knob('defocus','偏离焦面 z','μm',-15,15,.1,0), Knob('separation','双星间隔','μm',.3,8,.05,1.55),
                Knob('ratio','弱星 / 主星光强','',.03,1,.01,.50), Knob('frequency','空间频率','线对/mm',150,3000,5,650),
                choice('plot','读数曲线',('像面强度截线','MTF 与空间频率'))), imagequality),
    Experiment('fourierbench','4f 空间滤波台','教材 §7.1–7.5 · 第七章课件第 55、62–66 页',
               '把通光孔或挡片移到傅里叶面不同谱斑上，比较复场与像强度的周期，再用共轭挡片清除局部斜条纹。',
               '只留奇数级后相机条纹与复振幅的周期相同吗？挡住一对共轭亮斑能保留多少图像细节？',
               'xF = λ f νx；U像 = ℱ⁻¹[H · ℱ(U物)]；I像 = |U像|²',
               '532 nm 相干照明，两理想薄透镜均为 150 mm，周期采样窗。像面坐标已校正倒像方向。',
               (choice('object','物面片',('振幅光栅','带局部斜纹的图样')),
                choice('mask','傅里叶面滤片',('全通','可移动通光圆孔','单个可移动挡片','共轭双挡片','遮奇数级（留直流）','遮偶数级（含直流）')),
                Knob('mask_x','滤片中心 x','mm',-1.85,1.85,.001,0), Knob('mask_y','滤片中心 y','mm',-1.85,1.85,.001,0),
                Knob('radius','通光孔 / 挡片半径','mm',.025,.95,.005,.085),
                choice('profile','像面截线',('未滤与滤后强度','复场实部与虚部'))), fourierbench),
    Experiment('gratingspec', '光栅光谱仪标定与双线测量', '教材 §8.1–8.2 · 第七章课件第 27–42 页',
               '先对准两条已知谱线标定探测器，再测量未知双线，比较照明刻线数、入射角和闪耀角对谱线的影响。',
               '增加照明刻线数时双线何时出现可测的谷？为什么另一波长也可能在同一探测位置留下谱线？',
               'd(sin α + sin β) = mλ；R = |m|N；λ̂ = a u + b',
               '600 线/mm 理想反射光栅，有限等幅刻线阵列与标量刻面包络。正弦条件相机，无像差和狭缝展宽。标线和未知灯为教学合成光源。',
               (choice('cursor','灯与当前游标',('标灯 A · 585.00 nm','标灯 B · 595.00 nm','未知灯 · 短波峰','未知灯 · 长波峰')),
                Knob('grooves','照明刻线数 N','条',200,5000,25,2200), Knob('incidence','入射角 α','°',-8,15,.1,5),
                Knob('blaze','闪耀角 γ','°',0,35,.1,10), Knob('order','观测光谱级次 m','',1,2,1,1),
                choice('uv','未知灯的短波成分',('长通滤片挡紫外','取下滤片引入紫外')),
                *(Knob(k,label,'格',0,10000,.001,0) for k,label in zip(CURSORS,('标线 A 游标','标线 B 游标','未知短波游标','未知长波游标'))),
                choice('reveal','盲样参考值',('遮盖','揭示待测双线'))), gratingspec),
)

PRESETS = {
    'imagequality': (('等亮瑞利双星', {'ratio':1, 'separation':1.15}), ('暗伴星', {'ratio':.08}),
                     ('三线靶', {'target':1,'frequency':500}), ('合焦正弦靶', {'target':2,'plot':1}),
                     ('离焦正弦靶', {'target':2,'plot':1,'defocus':6})),
    'fourierbench': (('全通光栅',{}), ('只选 +1 级',{'mask':1,'mask_x':round(ORDER_PITCH,3),'profile':1}),
                     ('遮奇数级',{'mask':4}), ('遮偶数级与直流',{'mask':5}),
                     ('寻找斜纹频斑',{'object':1,'mask':3,'mask_x':1.25,'mask_y':.10,'radius':.15})),
    'gratingspec': (('两点标定',{}), ('较少刻线 · 未知灯',{'cursor':2,'grooves':400}),
                    ('较多刻线 · 未知灯',{'cursor':2,'grooves':3200}),
                    ('高阶紫外重叠',{'cursor':2,'uv':1,'grooves':3500}), ('二级闪耀',{'order':2,'blaze':22})),
}
SCAN_KEYS = {'imagequality':'defocus','fourierbench':'mask_x','gratingspec':'blaze'}
ENABLED = {
    'imagequality': lambda v: {'ratio':v['target']==0,'separation':v['target']==0,
                               'frequency':v['target']!=0 or bool(v['plot'])},
    'fourierbench': lambda v: {k: 1 <= v['mask'] <= 3 for k in ('mask_x','mask_y','radius')},
    'gratingspec': lambda v: {'uv':v['cursor']>=2, **{key:i==v['cursor'] for i,key in enumerate(CURSORS)}},
}
