"""Wave superposition, spherical spreading and the driven electric dipole."""

import numpy as np

from ..model import Experiment, Knob, Result, Trace, choice, panel, wave_knob


TIME = Knob("time", "时间相位 ωt", "°", 0, 360, 1, 0)


def standing(v):
    wavelength = v["w"] / 1000  # All spatial coordinates below are in µm.
    k = 2 * np.pi / wavelength
    ratio = v["ratio"]
    phase, time = np.deg2rad([v["phase"], v["time"]])
    x = np.linspace(-1.5, 1.5, 751)
    delay = np.linspace(-0.5, 0.5, 151)
    phasor = np.exp(1j * k * x) + ratio * np.exp(1j * (phase - k * x))
    time_factor = np.exp(-1j * (time + 2 * np.pi * delay))
    spacetime = (time_factor[:, None] * phasor).real / (1 + ratio)
    field = panel(spacetime, "两列反向波的合成电场", x, delay, "x / μm", "相对当前时刻 Δt/T", "signed")
    field.paths = [
        ([v["probe"], v["probe"]], [delay[0], delay[-1]], "section"),
        ([x[0], x[-1]], [0, 0], "line"),
    ]
    positive = np.cos(k * x - time)
    negative = ratio * np.cos(-k * x + phase - time)
    probe = np.cos(k * v["probe"] - time) + ratio * np.cos(-k * v["probe"] + phase - time)
    probe_display = round(float(probe), 3) or 0.0  # Remove negative zero at an exact node.
    if ratio == 0:
        spacing = ("振幅极小间距", "无极小点")
    else:
        label = "相邻波节间距" if ratio == 1 else "振幅极小间距"
        spacing = (label, f"{wavelength / 2:.3f} μm")
    return Result(
        [field],
        Trace(x, [("合成场", positive + negative), ("向右行波", positive), ("向左行波", negative)],
              "当前时刻的空间截线", "位置 x / μm", "E / A₊", v["probe"]),
        [("探针 E / A₊", f"{probe_display:.3f}"), spacing, ("平均净能流 / I₊", f"{1 - ratio**2:.3f}")],
        "场图以 A₊ + A₋ 为满刻度，黑为负、白为正。横线为当前时刻，竖线为探针。",
    )


def sphere(v):
    # Reference field and irradiance come from 1 mW at 1 µm.
    wavelength = v["w"] / 1000
    power = v["power"]
    xy = np.linspace(-3.2, 3.2, 321)
    distance = np.hypot(xy[:, None], xy)
    cutoff = 0.5
    phase = 2 * np.pi * distance / wavelength - np.deg2rad(v["time"])
    amp = np.sqrt(power) / np.maximum(distance, cutoff)
    # Fixed display scale is the maximum allowed amplitude at the cutoff.
    image = np.where(distance >= cutoff, amp * np.cos(phase) * cutoff / np.sqrt(2), 0)
    field = panel(image, "球面波瞬时场与两层探测球面", xy, xy, "μm", "μm", "signed")
    field.equal = True
    circle = np.linspace(0, 2 * np.pi, 241)
    for radius, style in ((v["r1"], "trajectory"), (v["r2"], "section")):
        field.paths.append((radius * np.cos(circle), radius * np.sin(circle), style))

    r = np.linspace(cutoff, 3.2, 541)
    irradiance = power / (4 * np.pi * r**2)
    integrated = 4 * np.pi * r**2 * irradiance
    r1, r2 = v["r1"], v["r2"]
    i1, i2 = power / (4 * np.pi * np.array([r1, r2])**2)
    p1, p2 = 4 * np.pi * r1**2 * i1, 4 * np.pi * r2**2 * i2
    return Result(
        [field],
        Trace(r, [("振幅 / E₀", np.sqrt(power) / r), ("强度 / I₀", 4 * np.pi * irradiance),
                  ("整球功率 / P₀", integrated)],
              "沿半径比较场、强度与总功率", "到点源的距离 r / μm", "相对参考量", r1),
        [("球 A 强度", f"{i1:.4f} mW/μm²"), ("球 B 强度", f"{i2:.4f} mW/μm²"),
         ("整球功率 A / B", f"{p1:.2f} / {p2:.2f} mW")],
        "实线为球 A，点划线为球 B。场图黑负白正，中心半径 0.5 μm 内留灰。",
    )


def lorentz_susceptibility(freq, damping, strength):
    """Dimensionless susceptibility in the exp(−iωt) convention."""
    return strength / (1 - freq**2 - 1j * damping * freq)


def _mark(x, y, rx, ry):
    around = np.linspace(0, 2 * np.pi, 45)
    return x + rx * np.cos(around), y + ry * np.sin(around), "marker"


def oscillator(v):
    freq, damping, strength = v["freq"], v["damping"], v["strength"]
    chi = lorentz_susceptibility(freq, damping, strength)
    n = np.sqrt(1 + chi)
    delay = np.linspace(0, 360, 361)
    rotator = np.exp(-1j * np.deg2rad(delay))
    electric = rotator.real
    polarization = (chi * rotator).real
    moment = np.exp(-1j * np.deg2rad(v["time"]))
    e_now, p_now = moment.real, (chi * moment).real
    span = 1.15 * abs(chi)
    cycle = panel(np.zeros((2, 2)), "一周内的电场与极化", [-1.15, 1.15], [-span, span],
                  "E / E₀", "P / (ε₀E₀)", "vector")
    cycle.paths = [(electric, polarization, "trajectory"), ([0, e_now], [0, p_now], "vector"),
                   _mark(e_now, p_now, 0.035, span * 0.035)]
    # Fixed sample thickness d = λ_res/4, where λ_res = 2πc/ω₀.
    transmission = np.exp(-np.pi * freq * n.imag)
    if v["view"] == 0:
        trace = Trace(delay, [("外场 E", electric), ("极化 P", polarization),
                              ("电子位移 xₑ", -polarization / strength)],
                      "稳态振动的一周期", "时间相位 ωt / °", "归一化量", v["time"])
    else:
        u = np.linspace(0.25, 1.8, 621)
        index = np.sqrt(1 + lorentz_susceptibility(u, damping, strength))
        trace = Trace(u, [("折射率 n", index.real), ("消光系数 κ", index.imag),
                          ("强度透过率 T", np.exp(-np.pi * u * index.imag))],
                      "相同厚度内的传播与吸收", "驱动频率 ω/ω₀", "n, κ, T", freq)
    return Result(
        [cycle], trace,
        [("极化滞后外场", f"{np.rad2deg(np.angle(chi)):.1f}°"),
         ("折射率 n / κ", f"{n.real:.3f} / {n.imag:.3f}"),
         ("样品强度透过率", f"{100 * transmission:.2f}%")],
        "圆点为当前相位。位移以 eE₀/(mω₀²) 为单位，极化以 ε₀E₀ 为单位。",
    )


def scattering_patterns(theta, phi, axis):
    """Linear and unpolarized Rayleigh irradiance relative to forward scattering."""
    theta = np.deg2rad(theta)
    projection = np.sin(theta) * np.cos(np.deg2rad(phi - axis))
    return np.clip(1 - projection**2, 0, 1), (1 + np.cos(theta)**2) / 2


def dipole(v):
    mode = int(v["mode"])
    phi, axis, theta = v["phi"], v["axis"], v["theta"]
    labels = ("线偏振", "非偏振")
    angles = np.linspace(0, 360, 721)
    lobes = scattering_patterns(angles, phi, axis)[mode]
    rad = np.deg2rad(angles)
    detector = scattering_patterns(theta, phi, axis)[mode]
    side = scattering_patterns(90, phi, axis)[mode]
    along, across = np.cos(np.deg2rad(theta)), np.sin(np.deg2rad(theta))
    polar = panel(np.zeros((2, 2)), f"{labels[mode]}入射的强度方向图",
                  [-1.13, 1.13], [-1.13, 1.13], "入射方向 z", "方位 φ 内横向", "vector")
    polar.equal = True
    polar.paths = [(lobes * np.cos(rad), lobes * np.sin(rad), "trajectory"),
                   ([0, along], [0, across], "section"),
                   _mark(detector * along, detector * across, 0.035, 0.035)]
    sweep = np.linspace(0, 180, 361)
    patterns = scattering_patterns(sweep, phi, axis)
    curves = [(labels[i], patterns[i]) for i in (mode, 1 - mode)]
    return Result(
        [polar], Trace(sweep, curves, "当前方位上的散射角分布", "散射极角 θ / °", "I / I前向", theta),
        [("探头 / 前向", f"{detector:.3f}"), ("同方位侧向 / 前向", f"{side:.3f}"),
         ("入射偏振", labels[mode])],
        "极图半径表示相对前向的强度，点划线为探头方向，小圆为探头读数。",
    )


EXPERIMENTS = (
    Experiment(
        "standing", "反向行波与驻波", "教材 §4.3.3 · 第四章课件第 55–58 页",
        "让两列相干平面波相向传播，移动探针测量瞬时场，寻找波节并比较平均净能流。",
        "两列等幅波的波节会移动吗？将左行波振幅增至右行波的两倍，能量向哪边传递？",
        "E/A₊ = cos(kx−ωt) + ρ cos(−kx+φ−ωt)，⟨Sₓ⟩/I₊ = 1−ρ²",
        "两波在同一均匀无耗介质内同频、同偏振。I₊ 是单独右行波的周期平均强度。等幅时极小点成为波节。",
        (wave_knob(), Knob("ratio", "振幅比 A₋/A₊", "", 0, 2, 0.05, 1),
         Knob("phase", "左行波初相 φ", "°", 0, 360, 1, 0),
         Knob("probe", "探针位置 x", "μm", -1.5, 1.5, 0.001, 0), TIME), standing,
    ),
    Experiment(
        "sphere", "球面波与功率守恒", "教材 §1.7.2 · 第一章课件第 43–44 页",
        "用两层球面接收点源辐射，比较振幅、局部辐照度和穿过整个球面的功率。",
        "把球 B 的半径调为球 A 的两倍，两处的振幅、辐照度和整球功率各相差多少？",
        "E ∝ cos(kr−ωt)/r，I = P/(4πr²)，∮ I dA = P",
        "均匀无耗空间中的标量各向同性点源。P₀=1 mW，I₀ 和 E₀ 取该参考源在 1 μm 处的辐照度和场振幅。",
        (wave_knob(), Knob("r1", "探测球 A 半径", "μm", 0.6, 3, 0.01, 1),
         Knob("r2", "探测球 B 半径", "μm", 0.6, 3, 0.01, 2),
         Knob("power", "点源功率 P", "mW", 0.1, 2, 0.05, 1), TIME), sphere,
    ),
    Experiment(
        "oscillator", "受迫电子与介质极化", "教材 §2.1–2.2 · 第二章课件第 4–6 页",
        "追踪束缚电子位移、宏观极化和外场，改变驱动频率与阻尼，检查同一介质的折射和吸收。",
        "把驱动频率调到共振时，极化峰比电场峰晚多少？增加阻尼后样品的透过率怎样变化？",
        "χ = f/(1−u²−iγu)，n+iκ = √(1+χ)，T = exp(−πuκ)",
        "单共振稳态模型，u=ω/ω₀，P=−Ne xₑ。固定厚度为共振真空波长的 1/4，T 计入介质内传播吸收，忽略界面反射。",
        (Knob("freq", "驱动频率 ω/ω₀", "", 0.25, 1.8, 0.01, 0.82),
         Knob("damping", "归一化阻尼 γ", "", 0.04, 0.5, 0.01, 0.15),
         Knob("strength", "振子强度 f", "", 0.1, 1, 0.01, 0.55), TIME,
         choice("view", "曲线内容", ("时域响应", "折射与吸收谱"))), oscillator,
    ),
    Experiment(
        "dipole", "偶极辐射与偏振散射", "教材 §1.8.2、§2.3.1 · 课件一、二",
        "把角度探头绕瑞利粒子移动，测量不同偏振入射时的散射零点与侧向强度。",
        "把探头放在侧向，转动偏振轴。当读数为零时切换为非偏振光，读数变成多少？",
        "D线 = 1−sin²θ cos²(φ−α)，D非偏 = (1+cos²θ)/2",
        "各向同性微小粒子，单次电偶极散射。入射沿 +z，θ 从 +z 量起，φ 和线偏振轴 α 从 +x 量起。探头接收两种出射偏振之和。",
        (choice("mode", "入射偏振", ("线偏振", "非偏振")),
         Knob("theta", "探头极角 θ", "°", 0, 180, 1, 90),
         Knob("phi", "探头方位 φ", "°", 0, 360, 1, 0),
         Knob("axis", "线偏振轴 α", "°", 0, 180, 1, 0)), dipole,
    ),
)
