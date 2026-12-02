import numpy as np
from scipy.optimize import brentq
from ..model import Experiment, Knob, Result, Trace, panel


def slab_roots(thickness, wavelength):
    """TE transverse roots for a symmetric dielectric slab, half width a."""
    a = thickness / 2
    k = 2 * np.pi / wavelength
    V = k * a * np.sqrt(1.5**2 - 1.45**2)
    roots = []
    for m in range(int(np.ceil(2 * V / np.pi))):
        # Equivalent to the odd/even branches without poles.
        start = m * np.pi / 2
        if start >= V - 1e-12:
            break
        root = brentq(lambda u: u - start - np.arccos(np.clip(u / V, -1, 1)), start, V)
        roots.append(
            (
                root,
                np.sqrt(max(0, V**2 - root**2)),
                np.sqrt(1.5**2 - (root / (k * a)) ** 2),
            )
        )
    return roots


def slab(v):
    a = v["d"] / 2
    roots = slab_roots(v["d"], v["w"] * 0.001)
    m = int(v["m"])
    x = np.linspace(-4, 4, 401)
    z = np.linspace(0, 5, 701)
    if m < len(roots):
        u, w, neff = roots[m]
        func = np.cos if m % 2 == 0 else np.sin
        edge = func(u) * np.where((x < 0) & (m % 2 == 1), -1, 1)
        ex = np.where(
            abs(x) <= a,
            func(u * x / a),
            edge * np.exp(-w * np.maximum(0, abs(x) / a - 1)),
        )
        img = ex[:, None] * np.cos(2 * np.pi * neff * z / (v["w"] * 0.001))
        message = f"{neff:.4f}"
    else:
        img = np.zeros((x.size, z.size))
        ex = np.zeros_like(x)
        message = "所选模式截止"
    field = panel(img, "导模瞬时场 · 水平方向传播", z, x, "z / μm", "x / μm", "signed")
    field.paths = [([0, 5], [a, a], "line"), ([0, 5], [-a, -a], "line")]
    return Result(
        [field],
        Trace(x, [("横向场", ex)], "模式横向场", "横向位置 / μm", "归一化 E"),
        [("TE 导模数", str(len(roots))), ("所选模式有效折射率", message)],
        "黑为负场、灰为零场、白为正场。两条水平实线标出芯层边界。",
    )


def coupler(v):
    z = np.linspace(0, 8, 801)
    k, detune = v["k"], v["delta"] / 2
    omega = np.hypot(k, detune)
    p2 = (k / omega * np.sin(omega * z)) ** 2
    ypos = np.linspace(-2, 2, 141)
    # Schematic: two tracks encode powers, not a solved transverse field.
    image = (
        np.exp(-(((ypos[:, None] - 0.85) / 0.19) ** 2)) * (1 - p2)
        + np.exp(-(((ypos[:, None] + 0.85) / 0.19) ** 2)) * p2
    )
    return Result(
        [panel(image, "两条波导中的功率流", z, ypos, "mm", "示意位置")],
        Trace(
            z,
            [("波导 1", 1 - p2), ("波导 2", p2)],
            "沿传播方向的功率交换",
            "传播距离 / mm",
            "P / P入",
        ),
        [
            ("首次功率转移峰", f"{np.pi/(2*omega):.2f} mm"),
            ("最大转移率", f"{(k/omega)**2:.2f}"),
        ],
        "两条光带的灰度按各自功率的平方根显示。",
    )


def ring(v):
    # Narrowband scan around a resonance, using frequency rather than wavelength.
    fsr = 299792.458 / (v["ng"] * 2 * np.pi * v["r"])  # GHz for micrometres
    freq = np.linspace(-1000, 1000, 4001)
    a, t = v["loss"], np.sqrt(1 - v["K"])

    def powers(detune):
        phase = np.exp(2j * np.pi * detune / fsr)
        den = abs(1 - a * t * phase) ** 2
        return abs(t - a * phase) ** 2 / den, v["K"] / den

    through, inside = powers(freq)
    xx = np.linspace(-1.5, 1.5, 401)
    yy = np.linspace(-1.3, 1.25, 221)
    X, Y = np.meshgrid(xx, yy)
    selected, buildup = powers(v["f"])
    peak = v["K"] / (1 - a * t) ** 2
    image = np.exp(-(((np.hypot(X, Y - 0.12) - 0.77) / 0.045) ** 2)) * buildup / peak
    image += np.exp(-(((Y + 0.83) / 0.055) ** 2)) * np.where(X < 0, 1, selected)
    return Result(
        [panel(image, "环内与直通端光强示意", xx, yy, "归一化位置", "归一化位置")],
        Trace(
            freq,
            [("直通端", through), ("环内 / 共振峰值", inside / peak)],
            "微环的频率响应",
            "频率失谐 / GHz",
            "相对光强",
            v["f"],
        ),
        [
            ("直通端透过率", f"{selected:.3f}"),
            ("环内增强倍数", f"{buildup:.2f}"),
            ("自由光谱范围", f"{fsr:.1f} GHz"),
        ],
        "环内按共振峰值归一化，直波导按输入功率归一化。灰度按光强的平方根显示。",
    )


EXPERIMENTS = (
    Experiment(
        "slab",
        "平板波导模式",
        "教材 §11.2 · 课件九",
        "改变芯层厚度和波长，观察导模数、横向节点与包层衰减。",
        "选 TE₁，逐渐减小芯厚。它什么时候截止？TE₀ 会同时消失吗？",
        "u = mπ/2 + arccos(u/V)；n有效 = β/k₀",
        "对称介质平板，芯层折射率 1.50、包层 1.45；只求束缚 TE 模式。",
        (
            Knob("w", "真空波长", "nm", 500, 1550, 5, 850),
            Knob("d", "芯层厚度", "μm", 0.4, 3, 0.02, 1.8),
            Knob("m", "模式阶数 m", "", 0, 4, 1, 1),
        ),
        slab,
    ),
    Experiment(
        "coupler",
        "双波导定向耦合",
        "教材 §11.3 · 课件九",
        "调节耦合强度和传播常数失配，观察两个波导的功率交换。",
        "只改变失配，第二根波导还能接收全部输入功率吗？",
        "P₂ = (κ/Ω)² sin²(Ωz)，Ω² = κ² + (Δβ/2)²",
        "无损双模耦合，一个输入端激励；图中通道宽度为示意。",
        (
            Knob("k", "耦合系数 κ", "mm⁻¹", 0.2, 2, 0.02, 0.85),
            Knob("delta", "失配 Δβ", "mm⁻¹", 0, 4, 0.05, 0),
        ),
        coupler,
    ),
    Experiment(
        "ring",
        "微环谐振与临界耦合",
        "教材 §12.3 · 课件九",
        "改变耦合和环内损耗，比较直通端和腔内的共振响应。",
        "环内每周场透过率取 0.9 时，怎样调功率耦合比让直通端在共振处熄灭？",
        "T = |(t − aeⁱᶲ)/(1 − ateⁱᶲ)|²，t = √(1 − K)",
        "理想单总线微环，耦合器无损、恒定群折射率；零失谐为共振中心。",
        (
            Knob("K", "功率耦合比 K", "", 0.02, 0.5, 0.01, 0.19),
            Knob("loss", "环程场透过率 a", "", 0.75, 0.98, 0.01, 0.9),
            Knob("f", "探测频率失谐", "GHz", -1000, 1000, 1, 0),
            Knob("r", "微环半径", "μm", 15, 80, 1, 36),
            Knob("ng", "群折射率", "", 2, 4.5, 0.05, 4),
        ),
        ring,
    ),
)
