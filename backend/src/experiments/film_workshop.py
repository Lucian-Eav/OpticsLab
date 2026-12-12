"""Experiments on multiple reflections, thin-film colours and dielectric mirrors."""

from functools import lru_cache

import numpy as np

from ..model import Experiment, Knob, Result, Trace, choice, panel
from .layer_optics import illuminant, reflected_rgb, stack_field, stack_solution


def _ring(x, y, rx, ry):
    phi = np.linspace(0, 2*np.pi, 41)
    return x + rx*np.cos(phi), y + ry*np.sin(phi), "marker"


def plate_terms(wavelength, n, thickness, angle, orders):
    """First-surface term followed by light returned after 1 ... N round trips."""
    theta = np.deg2rad(angle)
    y0 = np.cos(theta)
    yf = np.sqrt(n**2 - np.sin(theta)**2)
    r = (y0 - yf) / (y0 + yf)
    phase = np.exp(4j*np.pi * yf * thickness / np.asarray(wavelength))
    terms = [np.full_like(phase, r, dtype=complex)]
    first = -(1 - r*r) * r * phase
    ratio = r*r * phase
    for _ in range(int(orders)):
        terms.append(first)
        first = first * ratio
    return np.asarray(terms)


def plate(v):
    n, d, theta, w, count = (v[k] for k in ("n", "d", "angle", "w", "orders"))
    terms = plate_terms(w, n, d, theta, count)
    ends = np.r_[0j, np.cumsum(terms)]
    exact, _, reflect, transmit = stack_solution(w, [(n, d)], angle=theta)
    radius = max(.08, 1.2*max(abs(ends).max(), abs(exact)))
    poly = panel(np.zeros((2, 2)), "逐束首尾相接的反射电场",
                 [-radius, radius], [-radius, radius], "Re(Eᵣ/E₀)", "Im(Eᵣ/E₀)", "vector")
    poly.equal = True
    poly.paths = [(ends.real, ends.imag, "trajectory"),
                  ([0, exact.real], [0, exact.imag], "vector"),
                  _ring(exact.real, exact.imag, .035*radius, .035*radius)]
    for start, tip in zip(ends[:-1], ends[1:]):
        segment = tip - start
        if abs(segment) < .035*radius:
            continue
        wing = min(.10*radius, .24*abs(segment)) * segment / abs(segment)
        arrow = np.array([tip - wing*(1+.44j), tip, tip - wing*(1-.44j)])
        poly.paths.append((arrow.real, arrow.imag, "line"))
    if int(v["view"]) == 0:
        xs = np.arange(400., 751.)
        partial = abs(plate_terms(xs, n, d, theta, count).sum(axis=0))**2
        full = stack_solution(xs, [(n, d)], angle=theta)[2]
        trace = Trace(xs, [("有限束 R", partial), ("精确 R", full)],
                      "有限反射束与完整反射谱", "波长 / nm", "反射率", w)
        trace.pick_x = "w"
    else:
        xs = np.arange(17)
        partial = abs(plate_terms(w, n, d, theta, xs[-1]).cumsum(axis=0))**2
        trace = Trace(xs, [("有限束 R", partial), ("精确 R", np.full(xs.size, reflect))],
                      "随返回束数的收敛", "内部返回束数 N", "反射率", count)
        trace.pick_x = "orders"
    optical_path = 2*d*np.sqrt(n**2 - np.sin(np.deg2rad(theta))**2)
    below = max(1, int(optical_path/w))
    order = min((below, below+1), key=lambda m: abs(optical_path/m-w))
    return Result([poly], trace, [
        ("有限束 R", f"{abs(ends[-1])**2:.6f}"), ("精确 R / T", f"{reflect:.6f} / {transmit:.6f}"),
        ("最近共振 λ", f"{optical_path/order:.2f} nm（m={order}）"),
        ("遗漏场 |Δr|", f"{abs(ends[-1]-exact):.3g}")],
        "箭头按返回顺序相接，虚线与空心圆标出无限束复振幅。所有电场以入射场归一。")


FILM_SAMPLES = (610., 875.)
FILM_WAVE = np.arange(380., 781., 2.)


def film_thickness(v, x):
    mode = int(v["sample"])
    if mode >= 2:
        return np.full_like(x, FILM_SAMPLES[mode-2], dtype=float)
    return v["d"] + np.asarray(x) * (v["slope"] if mode == 1 else 0.)


def unpolarized_film(wavelength, n, depth, angle):
    layers = [(n, depth)]
    s = stack_solution(wavelength, layers, angle=angle)[2]
    if angle == 0:
        return s
    p = stack_solution(wavelength, layers, angle=angle, polarization="p")[2]
    return .5*(s+p)


@lru_cache(maxsize=8)
def _film_image(mode, d, slope, n, source, angle):
    x = np.linspace(0, 6, 241)
    depth = film_thickness(dict(sample=mode, d=d, slope=slope), x)
    power = unpolarized_film(FILM_WAVE[None, :], n, depth[:, None], angle)
    stripe = reflected_rgb(FILM_WAVE, power, source)
    return np.broadcast_to(stripe, (81, len(x), 3))


def spectral_minima(wavelength, signal):
    """Refine interior, sampled local minima with a 3-point quadratic fit."""
    idx = np.flatnonzero((signal[1:-1] < signal[:-2]) & (signal[1:-1] <= signal[2:])) + 1
    a, b, c = signal[idx-1], signal[idx], signal[idx+1]
    return wavelength[idx] + .5*(wavelength[1]-wavelength[0])*(a-c)/(a-2*b+c)


def filmcolor(v):
    n, mode, x, w = v["n"], int(v["sample"]), v["probe_x"], v["w"]
    depth = film_thickness(v, x)
    angle = v["angle"]
    image = _film_image(mode, v["d"], v["slope"], n, int(v["source"]), angle)
    colour = panel(image, "反射色与取样点", [0, 6], [-1, 1], "mm", "mm", "rgb")
    colour.pick_x = "probe_x"
    colour.paths = [_ring(x, 0, .080, .080), ([x, x], [-.27, -.12], "marker")]
    wl = np.arange(380., 780.5, .5)
    refl = unpolarized_film(wl, n, depth, angle)
    weighted = refl * illuminant(wl, v["source"])
    trace = Trace(wl, [("反射率 R", refl), ("反射谱 S·R", weighted)],
                  "该位置的反射谱", "波长 / nm", "相对值", w)
    trace.pick_x = "w"
    mins = spectral_minima(wl, refl)
    estimate = np.nan
    if len(mins):
        nearest = mins[np.argmin(abs(mins-w))]
        estimate = v["order"]*nearest/(2*np.sqrt(n**2 - np.sin(np.deg2rad(angle))**2))
        valley = f"{nearest:.2f} nm"
    else:
        valley = "可见范围无内部谷"
    readings = [("位置 x", f"{x:.2f} mm"), ("距游标最近的谱谷", valley),
                (f"按 m={int(v['order'])} 反演", f"{estimate:.1f} nm" if len(mins) else "—")]
    if mode < 2 or v["reveal"]:
        readings.append(("局部膜厚", f"{depth:.1f} nm"))
    else:
        readings.append(("未知样品", "完成反演后可揭示真值"))
    return Result([colour], trace, readings,
                  "反射色按近似 CIE 1931 观察者积分，各位置共用曝光。S 为峰值归一的光源谱。点击色带取样，点击曲线选择附近的反射率谷。")


def bragg_layers(v):
    high, low = (v["nh"], v["dh"]), (v["nl"], v["dl"])
    pairs = int(v["pairs"])
    if int(v["defect"]):
        left = pairs // 2
        layers = [high, low]*left + [(v["nh"], v["dd"])] + [low, high]*(pairs-left)
    else:
        layers = [high, low]*pairs
    return layers[::-1] if v["reverse"] else layers


@lru_cache(maxsize=12)
def _bragg_spectrum(layers, substrate):
    wavelength = np.arange(400., 850.01, .25)
    _, _, refl, trans = stack_solution(wavelength, layers, substrate=substrate)
    return wavelength, refl, trans


def high_bands(wavelength, reflectance, threshold=.90):
    """Continuous above-threshold runs, interpolating crossings inside the scan."""
    above = reflectance >= threshold
    starts = np.flatnonzero(above & np.r_[True, ~above[:-1]])
    ends = np.flatnonzero(above & np.r_[~above[1:], True])

    def crossing(i, j):
        return wavelength[i] + (threshold-reflectance[i]) * (
            wavelength[j]-wavelength[i]) / (reflectance[j]-reflectance[i])

    return [(wavelength[i] if i == 0 else crossing(i-1, i),
             wavelength[j] if j == len(above)-1 else crossing(j, j+1))
            for i, j in zip(starts, ends)]


def bragg(v):
    layers = bragg_layers(v)
    sub = v["sub"]
    w, probe = v["w"], v["probe"]
    _, _, refl, trans = stack_solution(w, layers, substrate=sub)
    spectrum_w, spectrum_r, spectrum_t = _bragg_spectrum(tuple(layers), sub)
    # Include the exact selected wavelength in the sampled curve, also for a narrow defect.
    if not np.any(spectrum_w == w):
        loc = np.searchsorted(spectrum_w, w)
        spectrum_w, spectrum_r, spectrum_t = (np.insert(array, loc, value) for array, value in
                                             zip((spectrum_w, spectrum_r, spectrum_t), (w, refl, trans)))
    bands = high_bands(spectrum_w, spectrum_r)
    if bands:
        left, right = min(bands, key=lambda span: max(span[0]-w, w-span[1], 0))
        band_width = f"{right-left:.1f} nm"
        details = f"最近高反段为 {left:.1f}–{right:.1f} nm，扫描窗内共 {len(bands)} 段。"
        if left == spectrum_w[0] or right == spectrum_w[-1]:
            band_width = "≥"+band_width
            details += "该段延伸至扫描边界，带宽为下限。"
    else:
        band_width = "无达标波段"
        details = "400–850 nm 范围内没有达到 90% 的波段。"
    trace = Trace(spectrum_w, [("R", spectrum_r), ("T", spectrum_t),
                              ("90% 阈值", np.full(spectrum_w.shape, .9))],
                  "多层膜反射和透射", "波长 / nm", "功率比", w)
    trace.pick_x = "w"
    depth = np.linspace(0, 100, 761)
    field, owner = stack_field(w, layers, depth, sub)
    at_probe, layer = stack_field(w, layers, probe, sub)
    height = max(1, np.max(field), at_probe)*1.1
    indices = np.asarray([n for n, _ in layers])
    # Fixed grays are proportional to n, preserving contrast when indices approach.
    layer_shades = np.tile(.015 + .10*(indices[owner]-1)/1.55, (20, 1))
    view = panel(layer_shades, "层内电场与膜层位置", [0, 100], [0, height], "深度 / %", "|E/E₀|²")
    view.pick_x = "probe"
    view.paths = [(depth, field, "trajectory"), ([probe]*2, [0,height], "section"),
                  _ring(probe, at_probe, .7, .024*height)]
    total = sum(d for _, d in layers)
    return Result([view], trace,
                  [("该波长 R / T", f"{refl:.5f} / {trans:.5f}"),
                   ("探针深度", f"{probe*total/100:.1f} nm（第 {layer+1} 层）"),
                   ("局部 |E/E₀|²", f"{at_probe:.4g}"),
                   ("最近高反段宽 R≥90%", band_width)],
                  "背景亮度标示折射率，白线为局部场强平方。"+details)


EXPERIMENTS = (
    Experiment("plate", "平行平板的逐束叠加", "第三章课件第 64–75 页、第四章课件第 63–73 页",
               "从前表面的第一束反射开始，逐次加入板内折返的光束，在复平面观察它们如何抵消或增强。",
               "共振时平板的精确反射为什么为零？只保留一次返回时还剩多少反射？",
               "rᴺ = r₀₁ + Σ aⱼ，δ = 4πnd cosθ₁ / λ",
               "空气中对称无耗平板，s 偏振宽平面波。各返回束在同一远场方向重叠。",
               (Knob("w", "入射波长 λ", "nm", 400, 750, 1, 600),
                Knob("n", "平板折射率", "", 1.05, 3.5, .01, 2.4),
                Knob("d", "平板厚度", "nm", 60, 1400, 1, 320),
                Knob("angle", "空气中入射角", "°", 0, 65, 1, 35),
                Knob("orders", "内部返回束数 N", "", 0, 16, 1, 2),
                choice("view", "曲线内容", ("反射光谱", "逐束收敛"))), plate),
    Experiment("filmcolor", "白光薄膜色与测厚", "第四章课件第 46–54 页、第五章课件第 10–13 页",
               "在均匀膜或楔形膜上移动取样点，比较反射色与局部反射谱，再给未知膜测厚。",
               "同一处薄膜换灯后为什么变色？只凭一个反射率谷能唯一确定厚度吗？",
               "2nd cos θ₁ = mλₘ，(X,Y,Z) ∝ ∫ S(λ)R(λ)(x̄,ȳ,z̄) dλ",
               "空气包围透明自支撑膜，非偏振照明，忽略吸收和色散。缓变楔形膜按局部平板计算 s、p 两种偏振的平均反射率。",
               (choice("sample", "样品", ("均匀膜", "楔形膜", "未知均匀膜 A", "未知均匀膜 B"), 1),
                Knob("n", "已知膜折射率", "", 1.15, 2.2, .01, 1.5),
                Knob("d", "左端膜厚", "nm", 50, 1350, 1, 135),
                Knob("slope", "楔形厚度梯度", "nm/mm", 0, 160, 1, 100),
                Knob("angle", "膜面倾角 / 入射角", "°", 0, 60, 1, 0),
                choice("source", "照明光谱", ("6500 K 黑体", "2856 K 钨丝近似", "等能白光")),
                Knob("probe_x", "取样位置 x", "mm", 0, 6, .01, 3),
                Knob("w", "选谷游标 λ", "nm", 380, 780, .5, 550),
                Knob("order", "假设暗纹级次 m", "", 1, 24, 1, 2),
                choice("reveal", "未知样品真值", ("隐藏", "揭示"))), filmcolor),
    Experiment("bragg", "布拉格反射镜与缺陷层", "第三章课件 · 平行平板与多界面折反射",
               "逐项设定高低折射率层的厚度和对数，组装反射镜，在阻带内用缺陷引入透射峰。",
               "镜面反射最强的波段内，加入半波缺陷后，能量如何分布在镜内？",
               "nᴴdᴴ = nᴸdᴸ = λ₀/4，λᴮ ≈ 2(nᴴdᴴ+nᴸdᴸ)",
               "正入射、各向同性、无耗、无色散。空气入射，基底半无限。局部场强平方和净能流分别测量。",
               (Knob("nh", "高层折射率 nH", "", 1.75, 2.55, .01, 2.4),
                Knob("nl", "低层折射率 nL", "", 1.25, 1.75, .01, 1.5),
                Knob("dh", "高层厚度 dH", "nm", 35, 150, .5, 62.5),
                Knob("dl", "低层厚度 dL", "nm", 55, 200, .5, 100),
                Knob("pairs", "总膜对数 N", "", 1, 12, 1, 6),
                choice("defect", "层列", ("周期 (HL)ᴺ", "双镜夹中央 H 缺陷")),
                Knob("dd", "中央缺陷厚度", "nm", 35, 400, .5, 125),
                choice("reverse", "膜层顺序", ("正向", "翻转膜列")),
                Knob("sub", "基底折射率", "", 1, 1.8, .01, 1),
                Knob("w", "单色探测 λ", "nm", 400, 850, .1, 600),
                Knob("probe", "层内深度", "%", 0, 100, .1, 50)), bragg),
)

PRESETS = {
    "plate": (("斜入射 · 观察矢量转向", {}), ("半波共振 · 加入返回束",
              {"n": 3., "angle": 0, "d": 300, "w": 600, "orders": 1, "view": 1}),
              ("反共振 · 比较反射谱", {"n": 3., "angle": 0, "d": 350, "w": 600, "orders": 2})),
    "filmcolor": (("在楔形膜上移动取样点", {}), ("更换均匀膜的光源", {"sample": 0, "d": 260}),
                  ("倾斜 45° 的均匀膜", {"sample": 0, "d": 610, "angle": 45, "w": 538, "order": 3}),
                  ("测未知膜 A", {"sample": 2, "w": 610, "order": 1}),
                  ("测未知膜 B", {"sample": 3, "w": 525, "order": 1})),
    "bragg": (("600 nm 四分之一波反射镜", {}), ("600 nm 对称缺陷腔", {"defect": 1, "pairs": 8, "probe": 45.6}),
              ("设计移到 720 nm 的阻带", {"dh": 75, "dl": 120, "w": 720}),
              ("弱折射率反差 · 测高反带宽", {"nh": 1.8, "nl": 1.7, "dh": 83.5, "dl": 88.0}),
              ("在玻璃基底上翻转膜列", {"sub": 1.52, "pairs": 3})),
}

SCAN_KEYS = {"plate": "orders", "filmcolor": "probe_x", "bragg": "w"}
ENABLED = {
    "filmcolor": lambda v: {"d": v["sample"] < 2, "slope": v["sample"] == 1,
                            "reveal": v["sample"] >= 2},
    "bragg": lambda v: {"dd": bool(v["defect"])},
}
