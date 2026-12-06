"""Scalar dielectric TE guide experiments and exact empty PEC guide modes.

The dielectric calculations use micrometres internally. The PEC calculation
uses mm, GHz, and η₀ H in electric-field units throughout.
"""

from functools import lru_cache

import numpy as np
from scipy.integrate import trapezoid
from scipy.optimize import brentq

from ..model import Experiment, Knob, Result, Trace, choice, panel
from .guides import slab as single_slab, slab_roots


def input_gaussian(x, waist, offset):
    """Unit squared-field integral, waist is the 1/e field radius."""
    return (2 / np.pi)**.25 / np.sqrt(waist) * np.exp(-((x - offset)/waist)**2)


def _slab_shapes(x, a, roots):
    """Exact normalization includes the evanescent tails all the way to infinity."""
    shapes = []
    for m, (u, decay, _) in enumerate(roots):
        odd = m % 2
        trig = np.sin if odd else np.cos
        boundary = trig(u)
        tail = boundary * np.exp(-decay * np.maximum(abs(x)/a - 1, 0))
        if odd:
            tail *= np.sign(x)
        core_norm = a * (1 + (-1)**odd * np.sinc(2*u / np.pi))
        norm = core_norm + a * boundary**2 / decay
        shapes.append(np.where(abs(x) <= a, trig(u*x/a), tail) / np.sqrt(norm))
    return np.array(shapes)


def slab_launch(v, x):
    """Return β (rad/μm), L²-normalized TE fields and their overlap amplitudes."""
    wave = v["w"] / 1000
    a = v["d"] / 2
    roots = slab_roots(v["d"], wave)
    beta = 2*np.pi/wave * np.array([neff for _, _, neff in roots])
    waist, offset = v["waist"], v["offset"]
    # Integrate over the incident field's support, independently of the picture.
    grid = offset + waist * np.linspace(-7, 7, 2049)
    shapes = _slab_shapes(grid, a, roots)
    coefficients = trapezoid(shapes * input_gaussian(grid, waist, offset), grid)
    return beta, _slab_shapes(x, a, roots), coefficients


def _end_camera(x, intensity):
    # The slab is invariant along y. Tiles preserve the actual transverse
    # footprint and let the camera use physical coordinates in both directions.
    y = np.linspace(-2., 2., 65)
    return panel(np.broadcast_to(intensity, (len(y), len(x))),
                 "输出端面相机 · 强度", x, y, "μm", "μm")


def slab(v):
    if int(v["mode"]) == 1:
        result = single_slab(v)
        x = result.trace.x
        result.panels.append(_end_camera(x, result.trace.curves[0][1]**2))
        return result

    x = np.linspace(-4.5, 4.5, 321)
    beta, modes, coeff = slab_launch(v, x)
    delta = beta - beta[0]  # carrier phase cancels in intensity
    beat = 2*np.pi/abs(delta[1]) if len(beta) > 1 else None
    extent = min(300., 2.1 * beat) if beat is not None else 100.
    z = np.linspace(0, max(extent, v["z"], v["ref"]), 481)
    weighted = coeff[:, None] * modes
    # Real modes and real launch amplitudes give a sum of pairwise cosines.
    # The expression also avoids launching a BLAS thread pool on each slider move.
    intensity = np.broadcast_to(np.sum(weighted**2, axis=0)[:, None],
                                (x.size, z.size)).copy()
    for m in range(len(beta)):
        for n in range(m):
            cross = 2 * weighted[m] * weighted[n]
            intensity += cross[:, None] * np.cos((beta[m] - beta[n])*z)
    incoming = input_gaussian(x, v["waist"], v["offset"])**2
    def plane(position):
        return abs(np.sum(weighted * np.exp(1j * delta[:, None]*position), axis=0))**2

    output = plane(v["z"])
    peak = max(np.sum(abs(weighted), axis=0).max()**2, incoming.max(), 1e-15)
    picture = panel(np.maximum(intensity, 0)/peak, "束缚导模叠加 · 沿程强度",
                    z, x, "z / μm", "x / μm")
    picture.pick_x = ("z", "ref")[int(v["cursor"])]
    picture.paths = [(z[[0, -1]], [edge]*2, "line") for edge in (-v["d"]/2, v["d"]/2)]
    picture.paths.extend([([v["ref"]]*2, x[[0, -1]], "section"),
                          ([v["z"]]*2, x[[0, -1]], "marker")])
    captured = sum(coeff**2)
    readings = [("TE 导模数", str(len(beta))),
                ("导模捕获份额", f"{captured:.2%}"),
                ("未入导模份额", f"{max(0., 1-captured):.2%}"),
                ("各模份额 / 入射", "  ".join(f"TE{m} {c*c:.1%}" for m, c in enumerate(coeff))),
                ("两探测面间距", f"{abs(v['z']-v['ref']):.2f} μm"),
                ("TE₀–TE₁ 理论拍长", f"{beat:.2f} μm" if beat else "仅有基模")]
    return Result([picture, _end_camera(x, output/peak)],
                  Trace(x, [("入射光斑", incoming), ("探测面输出", output),
                            ("参考面输出", plane(v["ref"]))],
                        "端面横向强度比较", "x / μm", "归一化强度 / μm⁻¹"),
                  readings, "实线为探测面，点划线为参考面。两幅图共用强度刻度，端面沿 y 均匀。")


PAIR_WIDTH = .85
PAIR_WAVELENGTH = .85
N_CORE, N_CLAD = 1.50, 1.45


@lru_cache(maxsize=64)
def _pair_constants(gap):
    """Parity and both TE interface conditions determine the lowest two roots."""
    k0 = 2*np.pi/PAIR_WAVELENGTH
    h_max = k0*np.sqrt(N_CORE**2-N_CLAD**2)
    constants = []
    for odd in (False, True):
        def slope(gamma):
            if odd:
                return gamma/np.tanh(gamma*gap/2) if gamma else 2/gap
            return gamma*np.tanh(gamma*gap/2)

        def residual(h):
            gamma = np.sqrt(max(0., h_max**2-h**2))
            return h*PAIR_WIDTH - np.arctan2(slope(gamma), h) - np.arctan2(gamma, h)

        h = brentq(residual, 0, h_max, xtol=1e-14)
        gamma = np.sqrt(h_max**2 - h**2)
        p = slope(gamma)/h
        edge = np.cos(h*PAIR_WIDTH) + p*np.sin(h*PAIR_WIDTH)
        # Half-space norm: inner gap, core, and exterior evanescent tail.
        t = gap/2
        if odd:
            gap_norm = (np.sinh(2*gamma*t)/(4*gamma) - t/2)/np.sinh(gamma*t)**2
        else:
            gap_norm = (np.sinh(2*gamma*t)/(4*gamma) + t/2)/np.cosh(gamma*t)**2
        core_norm = (PAIR_WIDTH*(1+p*p)/2
                     + (1-p*p)*np.sin(2*h*PAIR_WIDTH)/(4*h)
                     + p*np.sin(h*PAIR_WIDTH)**2/h)
        norm = np.sqrt(2*(gap_norm + core_norm + edge**2/(2*gamma)))
        beta = np.sqrt((N_CORE*k0)**2 - h**2)
        constants.append((beta, h, gamma, p, edge, norm))
    return constants


def pair_modes(gap, x):
    """Return β_even, β_odd (rad/μm) and normalized transverse mode profiles."""
    s = abs(x) - gap/2
    shapes, beta = [], []
    for odd, (b, h, gamma, p, edge, norm) in enumerate(_pair_constants(gap)):
        inner_fn = np.sinh if odd else np.cosh
        inner = inner_fn(gamma*np.minimum(abs(x), gap/2)) / inner_fn(gamma*gap/2)
        core = np.cos(h*s) + p*np.sin(h*s)
        outer = edge*np.exp(-gamma*np.maximum(s - PAIR_WIDTH, 0))
        shape = np.where(s <= 0, inner, np.where(s <= PAIR_WIDTH, core, outer))/norm
        shapes.append(shape * np.sign(x) if odd else shape)
        beta.append(b)
    return np.array(beta), np.array(shapes)


def coupler(v):
    by_gap = int(v["model"]) == 0
    x = np.linspace(-5, 5, 241)
    if by_gap:
        beta, shapes = pair_modes(v["gap"], x)
        split = (beta[0] - beta[1])*1000  # radians/mm
        theta = np.pi/4
    else:
        split = np.hypot(2*v["k"], v["delta"])
        theta = .5*np.arctan2(2*v["k"], v["delta"])
    c, s = np.cos(theta), np.sin(theta)
    launch = int(v["launch"])
    # Eigenvectors in port basis are (c, s) and (s, -c).
    u, w = ((c, s), (1., 0.), (0., 1.))[launch]
    first_peak = np.pi/split
    extent = max(min(4 * first_peak, 25.), v["z"]) if by_gap else max(8., v["z"])
    # At large z in a tightly spaced pair, keep enough pixels per beat.
    start = max(0., extent - 24*first_peak)
    z = np.linspace(start, extent, 801)

    def powers(distance):
        phase = np.cos(split*distance)
        p1 = (u*c)**2 + (w*s)**2 + 2*u*w*c*s*phase
        p2 = (u*s)**2 + (w*c)**2 - 2*u*w*c*s*phase
        return np.clip(p1, 0, 1), np.clip(p2, 0, 1)

    p1, p2 = powers(z)
    now1, now2 = powers(v["z"])
    if by_gap:
        even, odd = shapes
        image = ((u*even)**2 + (w*odd)**2)[:, None] + (
            2*u*w*even*odd)[:, None]*np.cos(split*z)
        pic = panel(np.maximum(image, 0)/image.max(), "双芯导模叠加强度",
                    z, x, "z / mm", "x / μm")
        edges = (-v["gap"]/2-PAIR_WIDTH, -v["gap"]/2, v["gap"]/2, v["gap"]/2+PAIR_WIDTH)
        pic.paths = [(z[[0, -1]], [edge]*2, "line") for edge in edges]
        profile = panel(np.zeros((2, 2)), "横向场 · 上偶 / 下奇", x, np.array([-2., 2.]),
                        "x / μm", "分列显示", "vector")
        for mode, level in zip(shapes, (1, -1)):
            profile.paths.extend([(x[[0, -1]], [level]*2, "line"),
                                  (x, level + .75*mode/max(abs(mode)), "trajectory")])
        panels = [pic, profile]
        readings = [("β偶 / β奇", f"{beta[0]:.7f} / {beta[1]:.7f} μm⁻¹")]
    else:
        image = np.exp(-((x[:, None] - 1.25)/.3)**2)*p1 + np.exp(-((x[:, None]+1.25)/.3)**2)*p2
        pic = panel(image, "两通道功率示意", z, x, "z / mm", "示意位置")
        panels, readings = [pic], []
    pic.paths.append(([v["z"]]*2, x[[0, -1]], "marker"))
    pic.pick_x = "z"
    trace = Trace(z, [("端口 1", p1), ("端口 2", p2)], "两端口的沿程功率",
                  "传播距离 / mm", "P / P入", v["z"], "z")
    readings.extend([("超模传播常数差", f"{split:.4f} mm⁻¹"),
                     ("单端首次转移峰", f"{first_peak:.4f} mm"),
                     ("单端最大转移率", f"{np.sin(2*theta)**2:.2%}"),
                     ("端口 1 功率", f"{now1:.2%}"), ("端口 2 功率", f"{now2:.2%}")])
    return Result(panels, trace, readings,
                  "实线标记探测位置。端口功率按局域正交模投影，单端转移峰为 π/Δβ。")


# m, n label the sinusoidal variations across the broad and narrow sides.
RECT_MODES = (("TE", 1, 0), ("TE", 2, 0), ("TE", 0, 1), ("TE", 1, 1), ("TM", 1, 1))
LIGHT_MM_GHZ = 299.792458


def pec_fields(v):
    """Return x, y, E, η₀H, β (rad/mm) and cutoff frequency (GHz) at z=0.

    Convention exp(iβz-iωt). The longitudinal field amplitude is one,
    including at and below cutoff. Square roots use the decaying branch.
    """
    family, m, n = RECT_MODES[int(v["mode"])]
    a, b = v["a"], v["b"]
    x, y = np.linspace(0, a, 121), np.linspace(0, b, 91)
    kx, ky = m*np.pi/a, n*np.pi/b
    kc2 = kx**2 + ky**2
    fc = LIGHT_MM_GHZ*np.sqrt(kc2)/(2*np.pi)
    k = 2*np.pi*v["f"]/LIGHT_MM_GHZ
    beta = 0j if np.isclose(v["f"], fc, rtol=2e-14, atol=0) else np.sqrt(complex(k*k-kc2))
    cx, sx = np.cos(kx*x), np.sin(kx*x)
    cy, sy = np.cos(ky*y)[:, None], np.sin(ky*y)[:, None]
    if family == "TE":
        hz = cy*cx
        dx, dy = -kx*cy*sx, -ky*sy*cx
        E = (1j*k*dy/kc2, -1j*k*dx/kc2, np.zeros_like(hz))
        H = (1j*beta*dx/kc2, 1j*beta*dy/kc2, hz)
    else:
        ez = sy*sx
        dx, dy = kx*sy*cx, ky*cy*sx
        E = (1j*beta*dx/kc2, 1j*beta*dy/kc2, ez)
        H = (-1j*k*dy/kc2, 1j*k*dx/kc2, np.zeros_like(ez))
    return x, y, E, H, beta, fc


def axial_flux(E, H):
    return (E[0]*np.conj(H[1]) - E[1]*np.conj(H[0])).real/2


def rect_guide(v):
    x, y, E, H, beta, fc = pec_fields(v)
    flux = axial_flux(E, H)
    what = int(v["field"])
    if what == 2:
        base = flux
        label = "平均轴向能流"
    else:
        components = (E, H)[what]
        base = np.sqrt(sum(abs(component)**2 for component in components))
        label = ("电场幅值 |E|", "磁场幅值 |H|")[what]
    base = base / max(base.max(), 1e-15)
    z = np.linspace(0, 80, 401)
    decay = beta.imag*(2 if what == 2 else 1)
    section = panel(base*np.exp(-decay*v["z"]), label + " · 横截面",
                    x, y, "mm", "mm")
    profile = trapezoid(base, y, axis=0)/(y[-1] - y[0])
    view = panel(profile[:, None]*np.exp(-decay*z), "沿程分布 · 沿 y 平均", z, x,
                 "z / mm", "x / mm")
    view.pick_x = "z"
    view.paths = [([v["z"]]*2, x[[0, -1]], "marker")]
    cuts = trapezoid(profile, x)/(x[-1]-x[0]) * np.exp(-decay*z)
    trace = Trace(z, [("截面平均值", cuts)], label + "的截面平均值",
                  "传播距离 / mm", "相对入口峰值", v["z"], "z")
    status = "传播" if beta.real else ("截止以下 · 倏逝" if beta.imag else "截止临界")
    readings = [("状态", status), ("截止频率 fc", f"{fc:.4f} GHz"),
                ("相位常数 β", f"{beta.real:.5f} rad/mm"),
                ("衰减常数 α", f"{beta.imag:.5f} mm⁻¹"),
                ("导波波长", f"{2*np.pi/beta.real:.2f} mm" if beta.real else "无沿程相位推进"),
                ("截面平均轴向能流", f"{trapezoid(trapezoid(flux, x), y)/(v['a']*v['b']):.4f} 相对单位")]
    return Result([section, view], trace, readings,
                  "场幅值含横向和纵向分量，各图以同一频率下所选量在入口处的峰值为单位。")


EXPERIMENTS = (
    Experiment(
        "slab", "平板波导端面激发与导模拍频", "教材 §11.2 · 课件九",
        "改变入射光斑的宽度和偏移，分解束缚导模，再用两个探测面测量拍长。",
        "将光斑对准芯层中心再向一侧移动，哪一阶导模开始接受能量？两次同侧亮斑相距多远？",
        "cₘ = ∫ψₘ* E入 dx，E导 = Σcₘψₘ exp(iβₘz)，L拍 = 2π/|β₀−β₁|",
        "对称平板 TE 束缚本征模。芯层 1.50，包层 1.45。按弱导近似用平方场积分估计功率份额，忽略端面反射及辐射场传播。",
        (choice("mode", "实验操作", ("端面光斑注入", "单个导模与截止")),
         Knob("offset", "端面光斑偏移", "μm", -2, 2, .02, .50),
         Knob("d", "芯层厚度", "μm", .4, 3, .02, 1.8),
         Knob("waist", "入射光斑半径", "μm", .15, 2.5, .01, .65),
         Knob("m", "单模观察阶数", "", 0, 5, 1, 1),
         Knob("w", "真空波长", "nm", 500, 1550, 5, 850),
         choice("cursor", "点击设置", ("探测面", "参考面")),
         Knob("z", "探测面位置", "μm", 0, 300, .1, 0),
         Knob("ref", "参考面位置", "μm", 0, 300, .1, 0)), slab),
    Experiment(
        "coupler", "双波导超模与定向耦合", "教材 §11.3 · 课件九",
        "调节两个芯层之间的距离，比较单端输入、单一超模输入时的两路功率。",
        "用偶、奇模传播常数差预测完全转移距离，再把探测面放到那里。激发单一超模后如何变化？",
        "L转 = π/(β偶−β奇)，Ω² = κ²+(Δβ/2)²，P₂ = (κ/Ω)²sin²(Ωz)",
        "间距模式求两个相同无损平板的最低阶 TE 偶、奇超模。芯宽与真空波长都是 0.85 μm，芯/包层折射率为 1.50/1.45。手动模式用无损双模耦合方程。",
        (choice("model", "模型", ("按芯层间距求超模", "手动 κ 与失配")),
         Knob("gap", "芯边间距", "μm", .15, 3.5, .01, 1.5),
         choice("launch", "输入态", ("单端口 1", "高 β 超模（匹配时偶）", "低 β 超模（匹配时奇）")),
         Knob("z", "探测面位置", "mm", 0, 25, .001, 0),
         Knob("k", "手动耦合系数 κ", "mm⁻¹", .2, 2, .02, .85),
         Knob("delta", "手动失配 Δβ", "mm⁻¹", 0, 4, .05, 0)), coupler),
    Experiment(
        "rect_guide", "矩形金属波导的场与截止", "波导专题 · 理想导体边界",
        "选择 TE 或 TM 模式，调频率或截面尺寸，探测电场、磁场和轴向能流。",
        "把频率从截止以上降到以下，移动探测面，比较电场和平均轴向能流。",
        "f꜀ = c√[(m/a)² + (n/b)²]/2，β² = k₀² − k꜀²，⟨Sz⟩ = Re(E×H*)z/2",
        "真空填充、理想导体直波导。入口给定一个 TE 或 TM 模，取正向传播或沿程衰减解。纵向场入口幅值固定。",
        (choice("mode", "截面模式", ("TE₁₀", "TE₂₀", "TE₀₁", "TE₁₁", "TM₁₁")),
         choice("field", "观察量", ("电场幅值 |E|", "磁场幅值 |H|", "时间平均轴向能流")),
         Knob("f", "工作频率", "GHz", 3, 45, .01, 10),
         Knob("a", "横向尺寸 a", "mm", 12, 40, .01, 22.86),
         Knob("b", "纵向尺寸 b", "mm", 5, 25, .01, 10.16),
         Knob("z", "探测面位置", "mm", 0, 80, .1, 0)), rect_guide),
)


PRESETS = {
    "slab": (("偏心注入 · 两模拍频", {}),
             ("居中注入 · 检查奇模", {"offset": 0}),
             ("半拍 · 亮斑移到对侧", {"z": 16.6}),
             ("一整拍 · 比较两个端面", {"z": 33.2}),
             ("选 TE₁ · 降低芯厚至截止", {"mode": 1, "m": 1, "d": 1.0})),
    "coupler": (("单端注入 · 测转移距离", {}),
                ("第一峰 · 读取端口 2", {"z": .364}),
                ("增大间距 · 重新找峰", {"gap": 2, "z": .364}),
                ("只激发偶超模", {"launch": 1}),
                ("只激发奇超模", {"launch": 2}),
                ("手动失配 · 峰值减半", {"model": 1, "k": 1, "delta": 2, "z": 1.111})),
    "rect_guide": (("TE₁₀ · 高于截止", {}),
                   ("TE₁₀ · 截止以下探测", {"f": 5, "z": 8}),
                   ("倏逝场的平均能流", {"f": 5, "field": 2, "z": 8}),
                   ("TE₂₀ · 双瓣能流", {"mode": 1, "f": 18, "field": 2}),
                   ("TM₁₁ · 观察截面电场", {"mode": 4, "f": 22})),
}
SCAN_KEYS = {"slab": lambda v: "d" if v["mode"] else "z",
             "coupler": "z", "rect_guide": "f"}
ENABLED = {"slab": lambda v: {"m": bool(v["mode"]),
                              **{key: not v["mode"] for key in ("waist", "offset", "cursor", "z", "ref")}},
           "coupler": lambda v: {"gap": not v["model"], "k": bool(v["model"]), "delta": bool(v["model"])}}
