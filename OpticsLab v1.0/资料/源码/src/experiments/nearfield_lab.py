"""Total internal reflection at lossless glass (n=1.50) / air interfaces."""
from functools import lru_cache

import numpy as np

from ..model import Experiment, Knob, Result, Trace, choice, panel, wave_knob
from .interfaces import coefficients


GLASS = 1.5
CRITICAL = np.degrees(np.arcsin(1 / GLASS))
POL = choice("pol", "入射偏振", ("s 偏振", "p 偏振"))
ANGLE = Knob("angle", "玻璃内入射角 θ", "°", 41.82, 68.0, 0.01, 45.0)


def jones_reflection(angle, mix, count):
    """Unit input Jones vector. Positive input azimuth is measured from s to p."""
    theta, alpha = np.deg2rad([angle, mix])
    rs = coefficients(theta, GLASS, 1, 0)[0]
    rp = coefficients(theta, GLASS, 1, 1)[0]
    return np.array([np.cos(alpha) * rs**count, np.sin(alpha) * rp**count]), rs, rp


def tirpolar(v):
    count = 1 + int(v["bounces"])
    jones, rs, rp = jones_reflection(v["angle"], v["mix"], count)
    cycle = np.exp(-1j * np.linspace(0, 2 * np.pi, 241))
    es, ep = (jones[:, None] * cycle).real
    ellipse = panel(np.zeros((2, 2)), "出射光的偏振椭圆", [-1.08, 1.08], [-1.08, 1.08],
                    "Eₛ / E₀", "Eₚ / E₀", "vector")
    ellipse.equal = True
    point = (jones * np.exp(-1j * np.deg2rad(v["time"]))).real
    ring = np.linspace(0, 2 * np.pi, 33)
    ellipse.paths = [(es, ep, "trajectory"), ([0, point[0]], [0, point[1]], "vector"),
                     (point[0] + .025 * np.cos(ring), point[1] + .025 * np.sin(ring), "marker")]
    angles = np.linspace(CRITICAL, 68, 501)
    ps, pp = [np.degrees(np.angle(coefficients(np.radians(angles), GLASS, 1, pol)[0]))
              for pol in (0, 1)]
    trace = Trace(angles, [("φₛ", ps), ("φₚ", pp), ("累计相差", count * (pp - ps))],
                  "单次反射相位与累计相差", "玻璃内入射角 θ / °", "相位 / °", v["angle"])
    trace.pick_x = "angle"
    axes = np.linalg.svd(np.column_stack((jones.real, jones.imag)), compute_uv=False)
    delta = np.degrees(np.angle(rp / rs)) * count
    return Result([ellipse], trace,
                  [("单次 φₛ / φₚ", f"{np.degrees(np.angle(rs)):.1f}° / {np.degrees(np.angle(rp)):.1f}°"),
                   ("累计 Δφₚ₋ₛ", f"{delta:.1f}°"), ("短轴 / 长轴", f"{axes[1] / axes[0]:.3f}")],
                  "圆点为当前电场端点。相位读数是器件对两偏振分量施加的相移。")


def gap_solution(wavelength, angle, pol, gap=None):
    """Matched scalar (E_s or H_p) plane waves. All lengths are in nm.

    a and ib are the normal admittances, k_z/k0 for TE and k_z/(n² k0)
    for the scalar TM magnetic field. Identical external prisms give T=|t|².
    """
    theta = np.deg2rad(angle)
    gamma = np.sqrt((GLASS * np.sin(theta))**2 - 1)
    a = GLASS * np.cos(theta) / (GLASS**2 if pol else 1)
    b = gamma
    decay = wavelength / (2 * np.pi * gamma)
    if gap is None:
        return decay, (a - 1j * b) / (a + 1j * b), 0j
    u = np.asarray(gap) / decay
    sh = np.sinh(u)
    t = 1 / (np.cosh(u) + .5j * (b / a - a / b) * sh)
    r = -.5j * (a / b + b / a) * sh * t
    return decay, r, t


def gap_field(z, wavelength, angle, pol, gap=None):
    """Complex spatial field along the normal, continuous at both interfaces."""
    decay, r, t = gap_solution(wavelength, angle, pol, gap)
    z = np.asarray(z)
    kz = 2 * np.pi * GLASS * np.cos(np.deg2rad(angle)) / wavelength
    value = np.empty(z.shape, dtype=complex)
    left = z < 0
    value[left] = np.exp(1j * kz * z[left]) + r * np.exp(-1j * kz * z[left])
    if gap is None:
        value[~left] = (1 + r) * np.exp(-z[~left] / decay)
    else:
        right = z >= gap
        middle = ~(left | right)
        distance = (gap - z[middle]) / decay
        ratio = kz * decay / (GLASS**2 if pol else 1)
        value[middle] = t * (np.cosh(distance) - 1j * ratio * np.sinh(distance))
        value[right] = t * np.exp(1j * kz * (z[right] - gap))
    return value


def ftir(v):
    coupled = bool(v["mode"])
    args = v["w"], v["angle"], int(v["pol"])
    gap = v["gap"] if coupled else None
    decay, r, t = gap_solution(*args, gap)
    # Plot depth horizontally so clicking the plot places the probe / second prism.
    z, x = np.linspace(-350, 1250, 501), np.linspace(-490, 490, 161)
    kx = 2 * np.pi * GLASS * np.sin(np.deg2rad(v["angle"])) / v["w"]
    snapshot = (np.exp(1j * kx * x[:, None]) * gap_field(z, *args, gap)).real / 2
    symbol = "面外磁场 H" if v["pol"] else "面外电场 E"
    fp = panel(snapshot, "双棱镜间隙内的场" if coupled else "玻璃界面外的倏逝场",
               z, x, "法向 z / nm", "沿界面 x / nm", "signed")
    key = "gap" if coupled else "probe"
    fp.paths = [([0, 0], x[[0, -1]], "line"), ([v[key], v[key]], x[[0, -1]], "section")]
    fp.pick_x = key
    distances = np.linspace(0, 1000, 501)
    if coupled:
        _, rs, ts = gap_solution(*args, distances)
        trace = Trace(distances, [("反射功率 R", abs(rs)**2), ("透射功率 T", abs(ts)**2)],
                      "两路功率随空气隙的变化", "空气隙 d / nm", "功率 / 入射功率", gap)
        readings = [("振幅衰减长度 ℓ", f"{decay:.1f} nm"), ("反射功率 R", f"{abs(r)**2:.4f}"),
                    ("透射功率 T", f"{abs(t)**2:.4f}")]
    else:
        amp = np.exp(-distances / decay)
        trace = Trace(distances, [("场振幅", amp), ("振幅平方", amp**2)],
                      "空气侧归一化衰减", "探针深度 z / nm", "相对界面值", v[key])
        readings = [("振幅衰减长度 ℓ", f"{decay:.1f} nm"),
                    ("探针振幅 / 界面", f"{np.exp(-v[key] / decay):.4f}"), ("反射 / 透射功率", "1.0000 / 0.0000")]
    trace.pick_x = key
    return Result([fp], trace, readings, f"场图为 {symbol} 瞬时场，以入射振幅的两倍为满刻度。竖线标记界面和取样位置。")


@lru_cache(maxsize=8)
def beam_profile(wavelength, angle, waist, pol):
    """Interface-plane angular spectrum evaluated by FFT, with lengths in µm.

    The input 1/e amplitude footprint W is the projected transverse waist.
    Uniform tangential wavenumbers retain components on both sides of critical.
    The common carrier is omitted because it drops out of the two irradiances.
    """
    theta = np.deg2rad(angle)
    k0 = 2 * np.pi / (wavelength * .001)
    medium_k = GLASS * k0
    footprint = waist / np.cos(theta)
    nfft = 16384
    dq = .008 / footprint
    indices = np.arange(nfft) - nfft // 2
    offset = indices * dq
    q = medium_k * np.sin(theta) + offset
    amplitude = np.exp(-.25 * (footprint * offset)**2)
    propagating = np.abs(q) < medium_k
    amplitude[~propagating] = 0
    kz = np.sqrt(np.maximum(0, medium_k**2 - q**2))
    ka = np.sqrt(k0**2 - q**2 + 0j)
    a = kz / (GLASS**2 if pol else 1)
    reflection = (a - ka) / (a + ka)
    x = indices * (2 * np.pi / (nfft * dq))

    def intensity(spectrum):
        return abs(np.fft.fftshift(np.fft.ifft(np.fft.ifftshift(spectrum))))**2

    geometric = intensity(amplitude)
    reflected = intensity(amplitude * reflection)
    centre = np.sum(x * reflected) / np.sum(reflected)
    norm = geometric.max()
    visible = abs(x) < 3 * footprint
    return (x[visible], geometric[visible] / norm, reflected[visible] / norm, centre,
            reflected.sum() / geometric.sum(), footprint)


def ghshift(v):
    x, geom, refl, centre, power, footprint = beam_profile(v["w"], v["angle"], v["waist"], int(v["pol"]))
    spots = []
    # The perpendicular beam coordinate has its own Gaussian envelope.
    y = np.linspace(-2 * v["waist"], 2 * v["waist"], 91)
    envelope = np.exp(-2 * (y / v["waist"])**2)
    for curve, name, key, reference in ((refl, "反射光斑", "b", centre), (geom, "几何参考光斑", "a", 0)):
        fp = panel(envelope[:, None] * curve, name, x, y, "μm", "μm")
        fp.paths = [([reference, reference], [y[0], y[-1]], "line"),
                    ([v[key], v[key]], [y[0], y[-1]], "section")]
        fp.pick_x = key
        spots.append(fp)
    trace = Trace(x, [("实际反射", refl), ("几何参考", geom)],
                  "界面共轭像面的中央截线", "沿界面坐标 x / μm", "I / 入射峰值", v["b"])
    trace.pick_x = "b"
    return Result(spots, trace,
                  [("反射质心位移", f"{centre:.3f} μm"), ("游标 B − A", f"{v['b'] - v['a']:.3f} μm"),
                   ("反射能量比例", f"{power:.4f}")],
                  "细线标记质心，点划线为手动游标。两幅图的强度均以入射峰值归一。")


EXPERIMENTS = (
    Experiment("tirpolar", "全反射相移与偏振变换", "第三章课件第 57–58 页 · 全反射系数与相位",
               "旋转起偏器配比 s、p 分量，令光束经历一次或两次全反射，再追踪电场端点。",
               "入射光在 s、p 方向等幅时，两次反射能否让电场端点画出一个圆？",
               "J出 = (rₛᴺ cos α, rₚᴺ sin α)，Δφ = N(arg rₚ − arg rₛ)",
               "玻璃 n=1.50、空气 n=1.00；入射为线偏振，采用随光线传播的局部 s、p 基，棱镜出入面取法向通过。",
               (ANGLE, Knob("mix", "起偏器方位 α（从 s 起）", "°", 0, 90, .1, 45),
                choice("bounces", "全反射次数", ("一次反射", "两次反射")),
                Knob("time", "电场时间相位", "°", 0, 360, 1, 0)), tirpolar),
    Experiment("ftir", "倏逝场与受抑全反射", "第三章课件第 55、59、61–62 页 · 教材图 3.15–3.17",
               "将探针移离玻璃界面测振幅，再引入第二棱镜，测量两个输出端的功率。",
               "让振幅降到界面值的 1/e 需要多深？两个相同的棱镜靠近后，失去的反射功率从哪里出现？",
               "ℓ = λ₀ / [2π√(n₁²sin²θ−n₂²)]，R + T = 1",
               "玻璃 n=1.50，空气 n=1.00。双棱镜平行、相同且无耗。单棱镜的相对场强由理想弱探针取样。",
               (choice("mode", "实验装置", ("单棱镜·近场探针", "双棱镜·测两路功率")), wave_knob(), ANGLE, POL,
                Knob("probe", "近场探针深度 z", "nm", 0, 1000, .1, 240),
                Knob("gap", "双棱镜空气隙 d", "nm", 0, 1000, 1, 100)), ftir),
    Experiment("ghshift", "古斯–汉欣位移", "第三章课件第 60 页 · Goos–Hänchen 位移",
               "以有限束宽照射界面，在共轭像面比较实际反射和几何参考光斑，用双游标测量横向位移。",
               "让束心越过临界角，比较窄束与宽束的反射质心。哪个条件下峰值和质心更接近？",
               "Eᵣ(x) = ∫A(q)r(q)exp(iqx)dq，x̄ = ∫xI dx / ∫I dx",
               "玻璃 n=1.50、空气 n=1.00。标量高斯束腰落在界面，沿界面投影束宽为 w₀/cos θ。接收面为界面的等倍率共轭像。",
               (wave_knob(), Knob("angle", "束心入射角 θ", "°", 38, 60, .01, 45), POL,
                Knob("waist", "入射束腰 w₀", "μm", 2, 20, .1, 4),
                Knob("a", "几何参考游标 A", "μm", -12, 12, .01, 0),
                Knob("b", "反射光斑游标 B", "μm", -12, 12, .01, .5)), ghshift),
)

PRESETS = {
    "tirpolar": (("一次全反射", {}), ("双反射近圆偏振", {"angle": 50.23, "bounces": 1}),
                 ("纯 p 偏振", {"mix": 90})),
    "ftir": (("单棱镜·振幅降至 1/e", {"probe": 239.5}), ("双棱镜·100 nm", {"mode": 1, "gap": 100}),
             ("双棱镜·500 nm", {"mode": 1, "gap": 500})),
    "ghshift": (("45° 宽束", {"waist": 15}), ("临界角附近的窄束", {"angle": 41.81, "waist": 2}),
                ("临界角附近的宽束", {"angle": 41.81, "waist": 15})),
}
SCAN_KEYS = {"tirpolar": "time", "ftir": "probe", "ghshift": "angle"}
ENABLED = {"ftir": lambda v: {"gap": bool(v["mode"]), "probe": not v["mode"]}}
