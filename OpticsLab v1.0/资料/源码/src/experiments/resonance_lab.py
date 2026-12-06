"""Closed-form cavity modes, microring scattering and temporal coupled modes.

Optical frequencies in plots use cycles per second. ``kappa`` denotes the
energy decay rate (rad/s linewidth), so a freely evolving amplitude decays
at kappa/2. The numerical models and sampling functions do not depend on Qt.
"""
import numpy as np

from ..model import Experiment, Knob, Result, Trace, choice, panel


C = 299792458.0  # m/s, exactly
QI = 200000.0
TURN_ON_PS = -600.
RECT_MODES = ((1, 1, 0), (2, 1, 1), (1, 2, 1), (1, 1, 2), (1, 1, 1))
MODE_NAMES = ("TM₁₁₀", "TM₂₁₁", "TM₁₂₁", "TM₁₁₂", "TM₁₁₁")


def ring_response(v, detune):
    """Power is referenced to the incident bus. The two couplers are π apart.

    Both half arcs have power transmittance a, so the full round trip has
    *amplitude* transmittance a. Buildup is just after the input coupler.
    """
    k1, a = v["K"], v["loss"]
    k2 = v.get("K2", .19) if v.get("bus", 0) else 0.
    t1, t2 = np.sqrt(1 - k1), np.sqrt(1 - k2)
    fsr = C * .001 / (v["ng"] * 2 * np.pi * v["r"])
    cycle = np.exp(2j * np.pi * np.asarray(detune) / fsr)
    den = 1 - a * t1 * t2 * cycle
    leak = -k1 * a * t2 * cycle / den
    amplitude = t1 + leak
    buildup = k1 / abs(den)**2
    return dict(through=abs(amplitude)**2, drop=k2 * a * buildup,
                absorbed=(1 - a) * (1 + a * t2**2) * buildup,
                buildup=buildup, direct=t1, leak=leak, amplitude=amplitude, fsr=fsr)


def _arrow(start, end, style):
    """Polyline plus a tip with a fixed maximum length in phasor coordinates."""
    diff = end - start
    if abs(diff) < 1.e-9:
        return []
    arm = min(.10, .3 * abs(diff)) * diff / abs(diff)
    points = np.array((start, end, end - arm * (.90 + .44j), end, end - arm * (.90 - .44j)))
    return [(points.real, points.imag, style)]


def ring(v):
    selected = ring_response(v, v["f"])
    peak = ring_response(v, 0.)["buildup"]
    freq = np.linspace(-1000, 1000, 4001)
    spectrum = ring_response(v, freq)
    dual = bool(v.get("bus", 0))
    xx, yy = np.linspace(-1.5, 1.5, 261), np.linspace(-1.3, 1.3, 181)
    x, y = xx[None, :], yy[:, None]
    internal = selected["buildup"] / peak
    image = np.exp(-((np.hypot(x, y) - .77) / .045)**2) * internal
    image += np.exp(-((y + .87) / .055)**2) * np.where(x < 0, 1., selected["through"])
    if dual:
        image += np.exp(-((y - .87) / .055)**2) * np.where(x < 0, selected["drop"], 0.)
    chip = panel(image, "双总线微环" if dual else "单总线微环", xx, yy, "位置", "位置")

    direct, out = selected["direct"], selected["amplitude"]
    size = 1.16
    phasor = panel(np.zeros((2, 2)), "直达场与泄漏场", [-size, size], [-size, size],
                   "实部", "虚部", "vector")
    phasor.equal = True
    phase = np.linspace(0, 2 * np.pi, 41)
    phasor.paths = ([([-size, size], [0, 0], "line"), ([0, 0], [-size, size], "line")]
                    + _arrow(0j, direct, "trajectory") + _arrow(direct, out, "vector")
                    + [(out.real + .045 * np.cos(phase), out.imag + .045 * np.sin(phase), "marker")])
    curves = [("直通端", spectrum["through"]), ("环内 / 峰值", spectrum["buildup"] / peak)]
    if dual:
        curves.append(("下载端", spectrum["drop"]))
    trace = Trace(freq, curves, "微环的频率响应", "频率失谐 / GHz", "相对功率", v["f"], "f")
    loss = selected["absorbed"]
    balance = selected["through"] + selected["drop"] + loss
    leak = selected["leak"]
    readings = [("直通端透过率", f'{selected["through"]:.4f}'),
                ("环内增强倍数", f'{selected["buildup"]:.2f}'),
                ("自由光谱范围", f'{selected["fsr"]:.1f} GHz'),
                ("下载 D / 环内损耗 A", f'{selected["drop"]:.4f} / {loss:.4f}'),
                ("T + D + A", f"{balance:.4f}"),
                ("直达场 / 泄漏场", f"{direct:.3f} / {leak.real:+.3f}{leak.imag:+.3f}i")]
    return Result([chip, phasor], trace, readings,
                  "相量以入射场为 1。实箭头从原点表示直达，虚箭头从其端点表示泄漏，圆圈标记两者之和。")


def rect_frequency(lx, ly, lz, indices):
    """Vacuum PEC cavity eigenfrequency in THz for dimensions in µm."""
    m, n, p = indices
    return C * .5e-6 * np.sqrt((m / lx)**2 + (n / ly)**2 + (p / lz)**2)


def rect_frequencies(v):
    """THz line positions in the same order as the mode selector."""
    return np.array([rect_frequency(v["Lx"], v["Ly"], v["Lz"], indices) for indices in RECT_MODES])


def rect_field(v, x, y, z):
    """Sample signed Ez/Ez,max of the selected TM_z mode at Cartesian µm coordinates."""
    m, n, p = RECT_MODES[int(v["mode"])]
    return (np.sin(m * np.pi * np.asarray(x) / v["Lx"])
            * np.sin(n * np.pi * np.asarray(y) / v["Ly"])
            * np.cos(p * np.pi * np.asarray(z) / v["Lz"]))


def rect_cavity(v):
    lengths = [v["Lx"], v["Ly"], v["Lz"]]
    axes = ("x", "y", "z")
    i, j, normal = ((0, 1, 2), (0, 2, 1), (1, 2, 0))[int(v["plane"])]
    cut = lengths[normal] * v["slice"] / 100.
    horizontal = np.linspace(0, lengths[i], 171)
    vertical = np.linspace(0, lengths[j], 151)
    coords = [None] * 3
    coords[i], coords[j], coords[normal] = horizontal[None, :], vertical[:, None], cut
    mode = int(v["mode"])
    field = panel(rect_field(v, *coords), f"{MODE_NAMES[mode]} · {axes[i]}{axes[j]} 剖面 E_z",
                  horizontal, vertical, f"{axes[i]} / μm", f"{axes[j]} / μm", "signed")
    dims = np.linspace(1, 4, 391)
    compared = (1, 2, 3) if mode in (1, 2, 3) else (mode, 1, 2)
    branches = [rect_frequency(dims, *lengths[1:], RECT_MODES[k]) for k in compared]
    limits = (np.min(branches) * .96, np.max(branches) * 1.04)
    sweep = panel(np.zeros((2, 2)), "改变腔长时的本征频率", dims, limits, "Lx / μm", "ν / THz", "vector")
    sweep.paths = [(dims, branch, style) for branch, style in zip(branches, ("trajectory", "vector", "section"))]
    sweep.paths.append(([lengths[0], lengths[0]], limits, "line"))
    sweep.pick_x = "Lx"
    frequencies = rect_frequencies(v)
    matched = np.flatnonzero(np.isclose(frequencies, frequencies[mode], rtol=1.e-10))
    # Each ideal eigenline is a vertical stick, independent of the display's
    # wavelength resolution. There is no fictitious Lorentzian broadening.
    centers = np.unique(np.round(frequencies, decimals=10))
    margin = .1 * np.ptp(centers)
    axis = np.r_[centers[0] - margin, np.repeat(centers, 3), centers[-1] + margin]
    sticks = np.zeros_like(axis)
    sticks[2:-1:3] = 1.
    trace = Trace(axis, [("共振谱线", sticks)], "点击谱线选取本征模", "共振频率 ν / THz",
                  "谱线位置", frequencies[mode], "rect_peak")
    readings = [("模式频率", f"{frequencies[mode]:.4f} THz"),
                ("真空波长", f"{C * 1.e-3 / frequencies[mode]:.2f} nm"),
                ("所列同频模式", "、".join(MODE_NAMES[k] for k in matched)),
                ("ν₂₁₁ − ν₁₂₁", f"{frequencies[1] - frequencies[2]:+.3f} THz"),
                ("剖面位置", f"{axes[normal]} = {cut:.3f} μm")]
    legend = "、".join(MODE_NAMES[k] for k in compared)
    return Result([field, sweep], trace, readings,
                  f"白为正场、黑为负场、中灰为节点。腔长图实线、虚线、点划线依次为{legend}。")


def decay_parameters(v):
    """Return (optical frequency / GHz, loaded Q, power FWHM / GHz, energy lifetime / ps)."""
    f0 = C / v["w"]
    q = QI / (1 + v["coupling"])
    width = f0 / q
    return f0, q, width, 1000 / (2 * np.pi * width)


def decay_energy(time, lifetime):
    """Normalized U(t)/U(0) for an initially empty, resonantly driven cavity."""
    time = np.asarray(time)
    elapsed = np.clip(time - TURN_ON_PS, 0, -TURN_ON_PS)
    # The finite filling time matters for weak external coupling.
    amp = np.expm1(-elapsed / (2 * lifetime)) / np.expm1(TURN_ON_PS / (2 * lifetime))
    return amp**2 * np.exp(-np.maximum(time, 0) / lifetime)


def energy_spectrum(frequency, width):
    return 1 / (1 + (2 * np.asarray(frequency) / width)**2)


def _meter_panel(x, y, name, xunit, marker, reference):
    meter = panel(np.zeros((2, 2)), name, x, [0, 1.06], xunit, "相对储能", "vector")
    meter.paths = [(x, y, "trajectory"), ([x[0], x[-1]], [reference, reference], "section"),
                   ([marker, marker], [0, 1.06], "line")]
    return meter


def cavity_decay(v):
    f0, q, width, tau = decay_parameters(v)
    frequency = np.linspace(-10, 10, 1601)
    energy = energy_spectrum(frequency, width)
    time = np.linspace(TURN_ON_PS, 600., 1201)
    stored = decay_energy(time, tau)
    fkey = ("fA", "fB")[int(v["cursor"])]
    fa, fb = v["fA"], v["fB"]
    uf = energy_spectrum([fa, fb], width)
    ut = decay_energy(v["time"], tau)
    if int(v["mode"]) == 0:
        trace = Trace(frequency, [("储能", energy), ("半高", np.full_like(energy, .5))],
                      "扫频测量储能峰的半高全宽", "失谐 Δν / GHz", "U / U峰", v[fkey], fkey,
                      [("A", fa), ("B", fb)])
        meter = _meter_panel(time, stored, "同一腔的开光与关断响应", "时间 / ps", v["time"], np.exp(-1))
        meter.pick_x = "time"
        separation = abs(fb - fa)
        readings = [("A / B 相对储能", f"{uf[0]:.4f} / {uf[1]:.4f}"),
                    ("游标间距 |B−A|", f"{separation:.3f} GHz"),
                    ("按游标宽度估算 Q", f"{f0 / separation:,.0f}" if separation else "请分开 A、B")]
    else:
        drive = ((time >= TURN_ON_PS) & (time < 0)).astype(float)
        trace = Trace(time, [("储能", stored), ("输入光", drive), ("1/e", np.full_like(stored, np.exp(-1)))],
                      "连续光建立与关断后的储能", "时间（关断为 0）/ ps", "归一化量", v["time"], "time",
                      [("关断", 0.)])
        meter = _meter_panel(frequency, energy, "同一腔的稳态储能谱", "失谐 / GHz", v[fkey], .5)
        meter.pick_x = fkey
        measured_q = 2 * np.pi * f0 * v["time"] * .001
        readings = [("距关断时间", f'{v["time"]:+.2f} ps'), ("储能 U / U(0)", f"{ut:.5f}"),
                    ("按游标寿命估算 Q", f"{measured_q:,.0f}" if v["time"] > 0 else "请将游标移至衰减段")]
    if v["reveal"]:
        readings.extend([("理论 FWHM", f"{width:.4f} GHz"), ("理论储能寿命 τ", f"{tau:.3f} ps"),
                         ("理论加载 Q", f"{q:,.0f}")])
    return Result([meter], trace, readings,
                  "频域以峰值为 1，读两侧半高点。时域以关断瞬间的储能为 1，读衰减到 1/e 的时间。")


def dual_state(v, time):
    """Free two-mode evolution in the common rotating frame after exciting cavity 1."""
    half_detune, g = v["delta"] / 2, v["g"]
    omega = np.hypot(g, half_detune)
    phase_time = 2 * np.pi * np.asarray(time) * .001  # GHz × ps → radians
    # sin(Ω t)/Ω in a form continuous at the uncoupled degeneracy.
    transfer = phase_time * np.sinc(omega * phase_time / np.pi)
    return np.cos(omega * phase_time) - 1j * half_detune * transfer, -1j * g * transfer


def _two_spots(first, second, label, signed=False):
    x, y = np.linspace(-2, 2, 181), np.linspace(-.8, .8, 81)
    # Spatial symbols for two orthogonal localized modes; coefficients are calculated.
    image = np.exp(-(y[:, None] / .41)**2) * (
        first * np.exp(-((x[None, :] + .95) / .39)**2)
        + second * np.exp(-((x[None, :] - .95) / .39)**2))
    return panel(image, label, x, y, "左腔 1 · 右腔 2", "位置", "signed" if signed else "intensity")


def dual_cavity(v):
    delta, g = v["delta"], v["g"]
    omega = np.hypot(delta / 2, g)
    if int(v["mode"]) == 0:
        detuning = np.linspace(-40, 40, 801)
        branches = np.hypot(detuning / 2, g)
        trace = Trace(detuning, [("上支", branches), ("下支", -branches)],
                      "两支本征频率随两腔失谐的变化", "裸腔频差 ν₁−ν₂ / GHz", "相对频率 / GHz",
                      delta, "delta")
        angle = .5 * np.arctan2(g, delta / 2)
        cs, sn = np.cos(angle), np.sin(angle)
        panels = [_two_spots(cs, sn, "上支 · 局域模振幅", True),
                  _two_spots(-sn, cs, "下支 · 局域模振幅", True)]
        readings = [("上支 / 下支频移", f"{omega:+.3f} / {-omega:+.3f} GHz"),
                    ("当前分裂 / 最小分裂", f"{2 * omega:.3f} / {2 * g:.3f} GHz"),
                    ("上支在腔 1 的能量占比", f"{cs**2:.4f}")]
        hint = "频率以两裸腔的平均值为零点。两张示意图用相同的黑白标度显示超模在左右腔的有符号振幅。"
    else:
        time = np.linspace(0, 400, 1001)
        a1, a2 = dual_state(v, time)
        trace = Trace(time, [("腔 1", abs(a1)**2), ("腔 2", abs(a2)**2)],
                      "短脉冲撤去后两腔的能量交换", "脉冲后时间 / ps", "U / U初", v["time"], "time")
        first, second = dual_state(v, v["time"])
        u1, u2 = abs(first)**2, abs(second)**2
        panels = [_two_spots(u1, u2, "两腔瞬时储能")]
        maximum = (g / omega)**2 if omega > 0 else 0.
        readings = [("腔 1 / 腔 2 储能", f"{u1:.4f} / {u2:.4f}"),
                    ("储能总和", f"{u1 + u2:.4f}"), ("最大转移比例", f"{maximum:.4f}"),
                    ("腔 2 首个能量峰", f"{250 / omega:.2f} ps" if g > 0 else "无能量转移")]
        hint = "短脉冲在 t = 0 只激励腔 1。撤去驱动后，亮度表示各腔储能。两腔无耗，储能总和恒为 1。"
    return Result(panels, trace, readings, hint)


EXPERIMENTS = (
    Experiment("ring", "微环谐振与临界耦合", "教材 §12.3 · 课件九",
               "调谐激光扫过微环的共振频率，在相量图中比较直达场与环内泄漏场，再接入下载波导测两路输出。",
               "共振时直通端熄灭，功率耗散在环内还是从第二条总线输出？",
               "E直通 = t₁ − K₁at₂eⁱᶲ/(1−at₁t₂eⁱᶲ)，T + D + A = 1",
               "无反射的无损方向耦合器，单向行波，均匀环程损耗。下载耦合器在半圈处，单总线令 t₂=1。",
               (choice("bus", "总线配置", ("单总线", "双总线 · 下载端")),
                Knob("K", "输入功率耦合比 K₁", "", .02, .5, .01, .19),
                Knob("K2", "下载功率耦合比 K₂", "", .00, .5, .01, .19),
                Knob("loss", "环程场透过率 a", "", .75, 1., .01, .9),
                Knob("f", "探测频率失谐", "GHz", -1000, 1000, 1, 0),
                Knob("r", "微环半径", "μm", 15, 80, 1, 36),
                Knob("ng", "群折射率", "", 2, 4.5, .05, 4)), ring),
    Experiment("rect_cavity", "矩形腔的三维本征模", "光学谐振腔 · 理想封闭腔",
               "在矩形腔内切换不同方向的模式，移动剖面寻找节点，再调腔长、腔宽观察同频模式分裂。",
               "立方体内三个模式的频率相同，怎样用节点位置区分它们？拉长 x 方向后哪些模式仍同频？",
               "νₘₙₚ = (c/2)√[(m/Lx)²+(n/Ly)²+(p/Lz)²]",
               "真空、理想导体六面封闭，显示相对 z 轴的 TM 模式之纵向电场 E_z。横向分量由麦克斯韦方程确定。",
               (choice("mode", "腔模 (m,n,p)", MODE_NAMES, 1),
                Knob("Lx", "腔长 Lx", "μm", 1., 4., .01, 2.),
                Knob("Ly", "腔宽 Ly", "μm", 1., 4., .01, 2.),
                Knob("Lz", "腔高 Lz", "μm", 1., 4., .01, 2.),
                choice("plane", "剖切方向", ("xy · 沿 z 移动", "xz · 沿 y 移动", "yz · 沿 x 移动")),
                Knob("slice", "剖面位置", "%", 0, 100, 1, 25)), rect_cavity),
    Experiment("cavity_decay", "光腔的建立、衰荡与加载 Q", "光学谐振腔 · 时域与频域测量",
               "在储能谱上放置两个半高游标，切换到时域测关断后的储能寿命，用两种方法估算加载 Q。",
               "固定内损耗并加大外耦合，半高全宽怎样改变？储能和场振幅的衰减时间相同吗？",
               "κ = κᵢ + κₑ，Δν = κ/(2π)，τᵁ = 1/κ，Qᴸ = ν₀/Δν = 2πτᵁν₀",
               "单模线性腔，固有 Qᵢ=200000。连续光从 −600 ps 开始共振驱动空腔，0 ps 关断，时域储能以 U(0) 归一。",
               (choice("mode", "测量方式", ("扫频 · FWHM", "开光与关断 · 储能寿命")),
                Knob("w", "共振真空波长 λ₀", "nm", 1450, 1650, 1, 1550),
                Knob("coupling", "外耦合比 κₑ/κᵢ", "", .1, 5., .05, 1.),
                choice("cursor", "点选频率游标", ("A · 左侧", "B · 右侧")),
                Knob("fA", "频率游标 A", "GHz", -10., 10., .001, -2.),
                Knob("fB", "频率游标 B", "GHz", -10., 10., .001, 2.),
                Knob("time", "关断时间游标", "ps", -600., 600., .1, 0.),
                choice("reveal", "理论答案", ("隐藏", "显示"))), cavity_decay),
    Experiment("dual_cavity", "耦合双腔的分裂与能量交换", "光学谐振腔 · 耦合模",
               "扫动两个裸腔的频差，读出避免交叉间隙，再用短脉冲激励单腔并观察能量在两腔间往返。",
               "为什么裸腔同频时两条共振支仍然分开？失谐以后，腔 2 还能接收全部能量吗？",
               "Ω = √[g²+(δ/2)²]，ν± = ν̄ ± Ω，U₂/U初 = (g/Ω)² sin²(2πΩt)",
               "两个单模无耗腔以实数 g 耦合。δ=ν₁−ν₂，g 与 δ 均用普通频率表示。瞬时脉冲制备 a₁(0)=1、a₂(0)=0。",
               (choice("mode", "实验方式", ("扫失谐 · 避免交叉", "短脉冲后 · 能量交换")),
                Knob("delta", "裸腔频差 δ", "GHz", -40., 40., .1, 0.),
                Knob("g", "腔间耦合频率 g", "GHz", 0., 10., .1, 5.),
                Knob("time", "脉冲后时间", "ps", 0., 400., .1, 0.)), dual_cavity),
)

PRESETS = {
    "ring": (("单总线 · 临界耦合", {}), ("单总线 · 欠耦合", {"K": .05}),
             ("单总线 · 过耦合", {"K": .40}),
             ("双总线 · 无损对称下载", {"bus": 1, "loss": 1.}),
             ("双总线 · 有内损耗", {"bus": 1, "loss": .90})),
    "rect_cavity": (("立方腔 · 三重同频", {}), ("拉长 x 轴", {"Lx": 2.60}),
                    ("沿 z 查看节点", {"mode": 3, "plane": 1}),
                    ("腔中央节点面", {"mode": 1, "slice": 50})),
    "cavity_decay": (("1550 nm · 测半高宽", {}), ("建立与关断", {"mode": 1, "time": -600.}),
                     ("较强外耦合", {"coupling": 3.}), ("较弱外耦合", {"coupling": .25})),
    "dual_cavity": (("扫过避免交叉", {}), ("关闭耦合", {"g": 0.}),
                    ("同频 · 短脉冲", {"mode": 1}), ("失谐 · 短脉冲", {"mode": 1, "delta": 16.})),
}

SCAN_KEYS = {"ring": "f", "rect_cavity": "slice", "cavity_decay": "time", "dual_cavity": "time"}


def visibility(key, v):
    if key == "ring":
        return {"K2": bool(v["bus"])}
    if key == "dual_cavity":
        return {"time": bool(v["mode"])}
    return {}


ENABLED = {key: (lambda v, key=key: visibility(key, v))
           for key in ("ring", "dual_cavity")}
