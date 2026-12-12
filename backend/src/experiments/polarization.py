import numpy as np
from ..model import Experiment, Knob, Result, Trace, panel


def vector_panel(name, limit=1.15):
    p = panel(
        np.zeros((2, 2)), name, [-limit, limit], [-limit, limit], "x", "y", "vector"
    )
    p.equal = True
    return p


def waveplate(v):
    fast = np.deg2rad(v["axis"])
    delta = np.deg2rad(v["delay"])
    u = np.array([np.cos(fast), np.sin(fast)])
    w = np.array([-np.sin(fast), np.cos(fast)])
    jones = u * u[0] + np.exp(1j * delta) * w * w[0]
    time = np.linspace(0, 2 * np.pi, 361)
    field = (jones[:, None] * np.exp(-1j * time)).real
    tip = (jones * np.exp(-1j * np.deg2rad(v["phase"]))).real
    ellipse = vector_panel("电场端点 · 沿 +z 观察坐标")
    ellipse.paths = [(field[0], field[1], "trajectory"), ([0, tip[0]], [0, tip[1]], "vector")]
    angles = np.linspace(0, 180, 361)

    def power(a):
        rad = np.deg2rad(a)
        return abs(jones[0] * np.cos(rad) + jones[1] * np.sin(rad)) ** 2

    s3 = 2 * np.imag(jones[0].conjugate() * jones[1])
    s1 = abs(jones[0]) ** 2 - abs(jones[1]) ** 2
    s2 = 2 * np.real(jones[0].conjugate() * jones[1])
    sphere = vector_panel("庞加莱球 · 状态点投影")
    # Look down on the equator from an elevation of 18°. Display S1 to the right.
    elevation = np.deg2rad(18)
    xpt = s1
    ypt = s3 * np.cos(elevation) - s2 * np.sin(elevation)
    sphere.paths = [
        (np.cos(time), np.sin(time), "line"),
        (np.cos(time), -np.sin(elevation) * np.sin(time), "section"),
        (np.cos(time), np.cos(elevation) * np.sin(time), "line"),
        ([0, xpt], [0, ypt], "trajectory"),
        (xpt + 0.045 * np.cos(time), ypt + 0.045 * np.sin(time), "marker"),
    ]
    return Result(
        [ellipse, sphere],
        Trace(
            angles,
            [("透过光强", power(angles))],
            "检偏器的角扫描",
            "检偏器角度 / °",
            "I / I入",
            v["analyzer"],
        ),
        [("检偏器透过率", f"{power(v['analyzer']):.3f}"), ("归一化 S₃", f"{s3:.3f}")],
        "左图实线为电场端点轨迹，虚线为瞬时电场。右图小圆标出偏振态，点划线为线偏振赤道。",
    )


def crystal(v):
    # Principal section and perpendicular central slice of a uniaxial indicatrix.
    t = np.linspace(0, 2 * np.pi, 361)
    no, ne = v["no"], v["ne"]
    theta = np.deg2rad(v["theta"])

    def eff(angle):
        return 1 / np.sqrt((np.cos(angle) / no) ** 2 + (np.sin(angle) / ne) ** 2)

    n = eff(theta)
    left = vector_panel("主截面 · 水平轴为光轴", 2)
    right = vector_panel("垂直波矢的中心截面", 2)
    left.paths = [
        (ne * np.cos(t), no * np.sin(t), "trajectory"),
        ([0, 1.8 * np.cos(theta)], [0, 1.8 * np.sin(theta)], "vector"),
        (
            np.array([-1, 1]) * (-np.sin(theta)) * n,
            np.array([-1, 1]) * np.cos(theta) * n,
            "section",
        ),
    ]
    right.paths = [(n * np.cos(t), no * np.sin(t), "trajectory")]
    angles = np.linspace(0, 90, 361)
    return Result(
        [left, right],
        Trace(
            angles,
            [
                ("非寻常光", eff(np.deg2rad(angles))),
                ("寻常光", np.full_like(angles, no)),
            ],
            "允许的两个折射率",
            "波矢与光轴夹角 / °",
            "n",
            v["theta"],
        ),
        [("寻常光", f"{no:.3f}"), ("非寻常光", f"{n:.3f}")],
        "虚线标出波矢方向，点划线为中心切面与主截面的交线。",
    )


EXPERIMENTS = (
    Experiment(
        "waveplate",
        "波片与检偏器",
        "教材 §9.2、§10.2 · 课件八",
        "转动波片，看线偏振、椭圆偏振和圆偏振怎样转换。",
        "把延迟设为 90°、快轴设为 45°。旋转检偏器，为什么读数保持不变？",
        "E出 = (uuᵀ + eⁱᵟvvᵀ) E入；I = |aᵀE出|²",
        "理想完全偏振的水平入射光，u、v 为快慢轴；时间因子 exp(−iωt)，S₃=2 Im(Eₓ*Eᵧ)。",
        (
            Knob("axis", "快轴方向", "°", 0, 180, 1, 32),
            Knob("delay", "相位延迟 δ", "°", 0, 360, 1, 90),
            Knob("analyzer", "检偏器角度", "°", 0, 180, 1, 45),
            Knob("phase", "瞬时时间相位", "°", 0, 360, 1, 30),
        ),
        waveplate,
    ),
    Experiment(
        "crystal",
        "折射率椭球截面",
        "教材 §9.5 · 课件八",
        "转动波矢，查看折射率椭球的主截面和垂直于波矢的切面。",
        "沿光轴传播时，两种折射率会怎样？交换主折射率后再重复观察。",
        "1/n(θ)² = cos²θ/nₒ² + sin²θ/nₑ²",
        "单轴无损晶体。虚线表示波法线，中心截面的半轴长度给出允许的折射率。",
        (
            Knob("theta", "波矢与光轴夹角", "°", 0, 90, 1, 45),
            Knob("no", "主折射率 nₒ", "", 1.2, 1.9, 0.01, 1.65),
            Knob("ne", "主折射率 nₑ", "", 1.2, 1.9, 0.01, 1.48),
        ),
        crystal,
    ),
)
