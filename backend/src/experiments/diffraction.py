import numpy as np
from scipy.special import fresnel, j1

from ..model import Experiment, Knob, Result, Trace, axes, choice, panel, wave_knob


def fresnel_slit(v):
    x, y = axes(1.8, 0.4, 1201, 101)
    wavelength = v["w"] * 1e-6
    distance, width = v["z"], v["a"]
    factor = np.sqrt(2 / (wavelength * distance))
    s1, c1 = fresnel(factor * (x - width / 2))
    s2, c2 = fresnel(factor * (x + width / 2))
    near = ((s2 - s1) ** 2 + (c2 - c1) ** 2) / 2
    far = (
        width**2
        / (wavelength * distance)
        * np.sinc(width * x / (wavelength * distance)) ** 2
    )
    img = np.tile(near / near.max(), (len(y), 1))
    return Result(
        [panel(img, "菲涅尔衍射接收屏", x, y)],
        Trace(
            x,
            [("菲涅尔积分", near / near.max()), ("远场近似", far / far.max())],
            "近场解与远场近似",
            "屏上位置 / mm",
            "I / I峰",
        ),
        [
            ("菲涅尔数 a²/(4λz)", f"{width**2/(4*wavelength*distance):.3f}"),
            ("传播距离", f"{distance:.0f} mm"),
        ],
        "两条曲线分别按各自峰值归一化",
    )


def grating(v):
    x, y = axes(12, 3, 1801, 101)
    # x on focal plane, focal length in mm.
    sintheta = x / np.hypot(120, x)
    beta = v["d"] * sintheta / (v["w"] * 0.001)
    # Evaluate using wrapped phase to eliminate 0/0 at all orders.
    folded = beta - np.rint(beta)
    env = np.sinc(v["a"] * sintheta / (v["w"] * 0.001)) ** 2
    intensity = env * (np.sinc(v["count"] * folded) / np.sinc(folded)) ** 2
    return Result(
        [panel(np.tile(intensity, (len(y), 1)), "焦平面多缝图样", x, y)],
        Trace(
            x,
            [("多缝光强", intensity), ("单缝包络", env)],
            "光栅的主极大与包络",
            "焦面位置 / mm",
            "I / I₀",
        ),
        [
            ("照明缝数", f"{v['count']:.0f}"),
            ("一级角度", f"{np.rad2deg(np.arcsin(v['w']*.001/v['d'])):.2f}°"),
        ],
    )


def airy(v):
    x, y = axes(9, 5)
    radius = 0.61 * v["w"] * 0.001 / v["na"]

    def psf(dx):
        rho = np.hypot(dx[None, :], y[:, None])
        u = 2 * np.pi * v["na"] * rho / (v["w"] * 0.001)
        val = np.ones_like(u)
        np.divide(2 * j1(u), u, out=val, where=u != 0)
        return val**2

    image = (psf(x - v["s"] / 2) + psf(x + v["s"] / 2)) / 2
    return Result(
        [panel(image, "两个非相干点源的像", x, y, "μm", "μm")],
        Trace(
            x,
            [("合成强度", image[len(y) // 2])],
            "两点像的中心剖面",
            "像面位置 / μm",
            "相对光强",
        ),
        [("瑞利间距", f"{radius:.2f} μm"), ("点距 / 瑞利间距", f"{v['s']/radius:.2f}")],
    )


def abbe(v):
    size = 256
    coord = np.arange(size) / size
    # Integer periods in the sampled field avoid spectral leakage.
    stripe = (np.cos(2 * np.pi * v["cycles"] * coord) > 0.2).astype(float)
    obj = np.outer(stripe, stripe)
    spec = np.fft.fftshift(np.fft.fft2(obj))
    freq = np.arange(-size // 2, size // 2)
    fx, fy = np.meshgrid(freq, freq)
    inside = np.hypot(fx, fy) <= v["cut"]
    masks = (
        inside,
        inside & (fy == 0),
        inside & (fx == 0),
        (fx == 0) & (fy == 0),
        inside & ((fx != 0) | (fy != 0)),
    )
    passed = spec * masks[int(v["mask"])]
    img = abs(np.fft.ifft2(np.fft.ifftshift(passed))) ** 2
    use = slice(96, 161)
    spectrum = np.log1p(abs(passed[use, use])) / np.log1p(np.max(abs(spec)))
    panels = [
        panel(obj, "物面 · 网格", coord, coord, "mm", "mm"),
        panel(spectrum, "频谱面 · 滤波后", freq[use], freq[use], "mm⁻¹", "mm⁻¹"),
        panel(img / max(img.max(), 1e-12), "像面 · 重建", coord, coord, "mm", "mm"),
    ]
    for p in panels:
        p.equal = True
    return Result(
        panels,
        Trace(
            coord,
            [("像面", img[0]), ("物面", obj[0])],
            "物面与像面剖面",
            "横向位置 / mm",
            "相对强度",
        ),
        [
            ("网格周期", f"{1000/v['cycles']:.0f} μm"),
            ("通过的谱能量", f"{100*np.sum(abs(passed)**2)/np.sum(abs(spec)**2):.1f}%"),
        ],
        "频谱按对数显示，像面图按峰值显示，曲线保留相对强度",
    )


EXPERIMENTS = (
    Experiment(
        "fresnel",
        "单缝近场与远场",
        "教材 §6.2–6.3 · 课件六",
        "移动接收屏，比较菲涅尔积分与远场近似给出的图样。",
        "哪一段传播距离内，两条曲线已经很难区分？",
        "U ∝ ΔC + iΔS；远场 I ∝ sinc²(πax/λz)",
        "单色均匀平面波，长直单缝，标量傍轴传播。视野固定，曲线单独归一化以比较形状。",
        (
            wave_knob(),
            Knob("a", "缝宽 a", "mm", 0.05, 0.8, 0.01, 0.34),
            Knob("z", "屏距 z", "mm", 15, 1800, 1, 100),
        ),
        fresnel_slit,
    ),
    Experiment(
        "grating",
        "多缝与光栅",
        "教材 §8.1–8.2 · 课件七",
        "逐步增加缝数，观察宽包络内的主峰和次峰。",
        "保持周期不变，增加缝数时，主峰间距和宽度如何变化？",
        "I ∝ sinc²(πa sinθ/λ) [sin(Nβ)/(N sinβ)]²",
        "等宽、等间距离散长缝，垂直入射；透镜焦距 120 mm。β=πd sinθ/λ。",
        (
            wave_knob(),
            Knob("count", "缝数 N", "", 1, 20, 1, 6),
            Knob("d", "光栅周期 d", "μm", 12, 35, 0.5, 22),
            Knob("a", "缝宽 a", "μm", 2, 10, 0.5, 5),
        ),
        grating,
    ),
    Experiment(
        "airy",
        "圆孔与两点分辨",
        "教材 §6.4 · 课件六",
        "分开两个点像，或改变数值孔径，检查何时能分辨它们。",
        "当点距等于瑞利间距时，合成曲线中心是否已经降到零？",
        "I点 ∝ [2J₁(u)/u]²；d瑞利 ≈ 0.61λ/NA",
        "圆形无像差光瞳，两个等亮非相干点源、单位放大率，叠加光强。",
        (
            wave_knob(),
            Knob("na", "数值孔径 NA", "", 0.08, 0.5, 0.01, 0.18),
            Knob("s", "点源间距", "μm", 0, 6, 0.05, 2.2),
        ),
        airy,
    ),
    Experiment(
        "abbe",
        "阿贝–波特空间滤波",
        "教材 §7.5.2 · 课件七",
        "在同一窗口查看网格、滤波后的频谱和重建像。",
        "只让水平一排频点通过，像面留下哪个方向的条纹？",
        "U像 = ℱ⁻¹{H(fₓ,fᵧ) ℱ[U物]}",
        "理想相干 4f 系统，用周期物体的二维 FFT 计算。按统一物方方向显示，已校正倒像。",
        (
            choice(
                "mask",
                "频谱面光阑",
                ("圆形通光孔", "只留水平一排", "只留竖直一列", "只留零级", "遮住零级"),
            ),
            Knob("cut", "截止频率", "mm⁻¹", 2, 32, 1, 22),
            Knob("cycles", "每毫米网格周期数", "", 3, 12, 1, 6),
        ),
        abbe,
    ),
)
