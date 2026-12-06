import numpy as np
from ..model import Experiment, Knob, Result, Trace, axes, choice, panel, wave_knob
from .wave_matter_lab import lorentz_susceptibility


def wave(v):
    x, y = axes(2, 1)
    lam = v["w"] / 1000
    distance = x[None, :] * np.cos(np.deg2rad(v["angle"])) + y[:, None] * np.sin(
        np.deg2rad(v["angle"])
    )
    if v["shape"] == 1:
        distance = np.hypot(x[None, :], y[:, None])
    phase = np.deg2rad(v["phase"])
    field = np.cos(2 * np.pi * distance / lam - phase)
    return Result(
        [panel(field, "等振幅相位剖面", x, y, "μm", "μm", "signed")],
        Trace(
            x,
            [("电场", field[len(y) // 2])],
            "中心线上的瞬时电场",
            "位置 x / μm",
            "E / E₀",
        ),
        [("波长", f"{lam:.3f} μm"), ("时间相位", f"{v['phase']:.0f}°")],
        "瞬时电场：黑为负、灰为零、白为正",
    )


def material(v):
    freq = np.linspace(0.25, 1.8, 900)

    def index(f):
        return np.sqrt(1 + lorentz_susceptibility(f, v["damping"], v["strength"]))

    n = index(v["freq"])
    z = np.linspace(0, 3, 580)
    time = np.linspace(0, 1, 177)
    field = np.exp(-2 * np.pi * n.imag * z) * np.cos(
        2 * np.pi * (n.real * z[None, :] - time[:, None])
    )
    idx = index(freq)
    return Result(
        [
            panel(
                field, "单色场随深度与时间的变化", z, time, "z / λ₀", "t / T", "signed"
            )
        ],
        Trace(
            freq,
            [("折射率 n", idx.real), ("消光系数 κ", idx.imag)],
            "折射与吸收谱",
            "ω / ω₀",
            "n, κ",
            v["freq"],
        ),
        [("折射率 n", f"{n.real:.3f}"), ("消光系数 κ", f"{n.imag:.3f}")],
        "瞬时电场：黑为负、灰为零、白为正",
    )


def scattering(v):
    # Cross-section relative to the same small sphere at 532 nm in fixed medium.
    angle = np.linspace(0, 2 * np.pi, 721)
    shape = (1 + np.cos(angle) ** 2) / 2
    p = panel(
        np.zeros((2, 2)),
        "非偏振光的散射方向图",
        [-1.1, 1.1],
        [-1.1, 1.1],
        "沿入射方向",
        "横向",
        "vector",
    )
    p.equal = True
    p.paths = [(shape * np.cos(angle), shape * np.sin(angle), "trajectory")]
    w = np.linspace(420, 680, 401)
    cross = (v["radius"] / 12) ** 6 * (532 / w) ** 4
    return Result(
        [p],
        Trace(
            w, [("散射截面", cross)], "波长与散射截面", "波长 / nm", "σ / σ参考", v["w"]
        ),
        [
            ("尺寸参数 2πr/λ", f"{2*np.pi*v['radius']/v['w']:.3f}"),
            ("相对散射截面", f"{(v['radius']/12)**6*(532/v['w'])**4:.3f}"),
        ],
        "方向图按前向散射归一化",
    )


EXPERIMENTS = (
    Experiment(
        "wave",
        "波前与瞬时电场",
        "教材 §1.5–1.7 · 课件一",
        "沿时间相位或空间方向观察一个单色波的传播。",
        "把相位推进 180°，原来的波峰变成了什么？旋转平面波，再观察中心截线。",
        "E/E₀ = cos(k·r − ωt)",
        "平面波或球面波经过点源的平面剖面。球面模式只显示相位，剥离 1/r 几何衰减。传播角只作用于平面波。",
        (
            choice("shape", "波前形状", ("平面波", "球面波相位")),
            wave_knob(),
            Knob("phase", "时间相位 ωt", "°", 0, 360, 1, 30),
            Knob("angle", "平面波传播角", "°", 0, 90, 1, 18),
        ),
        wave,
    ),
    Experiment(
        "material",
        "介质吸收与色散",
        "教材 §2.1–2.2 · 课件二",
        "扫描驱动频率，比较共振附近的折射率、消光系数与场衰减。",
        "加大阻尼，吸收峰的高度和宽度如何改变？",
        "n + iκ = √[1 + f/(1 − u² − iγu)]",
        "单个洛伦兹振子，u=ω/ω₀，背景相对介电常数为 1，空间以当前真空波长归一化。",
        (
            Knob("freq", "驱动频率 ω/ω₀", "", 0.25, 1.8, 0.01, 0.82),
            Knob("damping", "归一化阻尼 γ", "", 0.04, 0.5, 0.01, 0.15),
            Knob("strength", "振子强度 f", "", 0.1, 1, 0.01, 0.55),
        ),
        material,
    ),
    Experiment(
        "rayleigh",
        "瑞利散射",
        "教材 §2.3 · 课件二",
        "调节小球半径和波长，对照角分布及总散射截面。",
        "把粒子半径加倍，截面会变成原来的多少倍？方向图会同时变化吗？",
        "σ ∝ r⁶/λ⁴；dσ/dΩ ∝ 1 + cos²θ",
        "非偏振光、空气中无吸收均匀小球，折射率视为常数；参考球半径 12 nm、波长 532 nm。",
        (wave_knob(), Knob("radius", "粒子半径", "nm", 4, 16, 0.5, 12)),
        scattering,
    ),
)
