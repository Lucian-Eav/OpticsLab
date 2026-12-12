"""Reflection fringes, ring-diameter metrology and coherence scanning interferometry."""

from dataclasses import dataclass

import numpy as np

from ..model import Experiment, Knob, Result, Trace, choice, panel, wave_knob


# Calibration pieces. The operator sees the nominal values only on reveal.
WIRES_UM = (18.4, 26.8, 33.6)
RADII_MM = (760., 925., 1130.)
SAMPLE = choice("sample", "盲样编号", ("试样甲", "试样乙", "试样丙"))
ACTIVE = choice("active", "图中取点", ("游标 A", "游标 B"), 1)
REVEAL = choice("reveal", "参考值", ("遮盖", "揭示并核对"))


def gap_um(v, x, y):
    """Air thickness in µm. Local camera coordinates x, y are in mm."""
    sample = int(v["sample"])
    if int(v["mode"]) == 2:
        return 1000 * (x*x + y*y) / (2 * RADII_MM[sample])
    # Camera's left edge is the line of contact. L is the distance to the wire.
    thickness = (x + 4.5) * WIRES_UM[sample] / v["length"] + np.zeros_like(y)
    if int(v["mode"]) == 1:
        # An upward bump in the lower plate reduces the air gap at fixed x.
        thickness = thickness - v["bump"] / 1000 * np.exp(-.5 * ((x / .76)**2 + (y / .72)**2))
    return thickness


def _reflected(v, x, y):
    return np.sin(2 * np.pi * gap_um(v, x, y) / (v["w"] / 1000))**2


def record_ring(v, prior=()):
    """Store both actual cursor positions and replace a repeated order."""
    if int(v["mode"]) != 2:
        raise ValueError("请先装上牛顿环测量头。")
    left, right = sorted((float(v["a"]), float(v["b"])))
    if not left < 0 < right:
        raise ValueError("请把两个游标放在圆心两边同一级暗环上。")
    order = int(v["order"])
    rows = [tuple(row) for row in prior if row[0] != order]
    return tuple(sorted([*rows, (order, left, right)]))


def fit_rings(rows, wavelength_nm):
    """Free-intercept least squares using measured D² in mm², returns R in mm."""
    if len(rows) < 2:
        return None
    orders, left, right = np.asarray(rows, dtype=float).T
    if len(np.unique(orders)) < 2:
        return None
    squared = (right - left)**2
    slope, offset = np.polyfit(orders, squared, 1)
    rms = np.sqrt(np.mean((squared - (slope * orders + offset))**2))
    return slope / (4 * wavelength_nm * 1e-6), offset, rms


def wedge(v):
    mode = int(v["mode"])
    x = np.linspace(-4.5, 4.5, 641)
    y = np.linspace(-2.75, 2.75, 233)
    camera = panel(_reflected(v, x[None, :], y[:, None]),
                   ("空气楔 · 反射条纹", "检验平板 · 等厚线", "牛顿环 · 反射暗环")[mode], x, y)
    key = ("a", "b")[int(v["active"])]
    camera.pick_x = key
    camera.probes = [("A", v["a"], 0.), ("B", v["b"], 0.)]
    for cursor, style in (("a", "marker"), ("b", "section")):
        camera.paths.append(([v[cursor]] * 2, y[[0, -1]], style))
    if mode == 2:
        camera.paths.append((x[[0, -1]], [0, 0], "line"))
    distance = abs(v["b"] - v["a"])
    trace = Trace(x, [("中心截线", _reflected(v, x, 0.))], "通过视场中心的强度截线",
                  "横向位置 x / mm", "相对强度", v[key], key)
    hint = "细实线为 A，点划线为 B。选择游标后，在图中点击暗纹中心。"
    if mode < 2:
        intervals = int(v["intervals"])
        pitch = distance / intervals
        estimate = v["length"] * (v["w"] / 1000) / (2 * pitch) if distance else None
        readings = [("跨越间距 / 间隔数", f"{distance:.3f} mm / {intervals}"),
                    ("平均纹距", f"{pitch:.3f} mm"),
                    ("细丝实测直径", f"{estimate:.2f} μm" if estimate is not None else "分开两游标")]
        if mode == 1:
            trace.curves.append(("远离缺陷", _reflected(v, x, y[-1])))
            hint = "中央截线穿过缺陷，另一条截线取自视场上边缘。测丝径请取远离缺陷的暗纹。"
        if v["reveal"]:
            readings.append(("细丝标称直径", f"{WIRES_UM[int(v['sample'])]:.2f} μm"))
    else:
        rows = v.get("_rings", ())
        fit = fit_rings(rows, v["w"])
        readings = [("本次环径 |B−A|", f"{distance:.3f} mm"),
                    ("已记录暗环", "、".join(str(int(row[0])) for row in rows) or "尚无"),
                    ("拟合曲率半径", "需至少两级" if fit is None else f"{fit[0]:.1f} mm"),
                    ("D² 拟合残差 RMS", "需至少三级" if len(rows) < 3 else f"{fit[2]:.4f} mm²")]
        if v["reveal"]:
            readings.append(("透镜标称曲率半径", f"{RADII_MM[int(v['sample'])]:.1f} mm"))
        if v["ringplot"] and len(rows) >= 2:
            orders, left, right = np.asarray(rows, dtype=float).T
            squared = (right - left)**2
            trace = Trace(orders, [("实测 D²", squared),
                                   ("拟合直线", 4 * v["w"] * 1e-6 * fit[0] * orders + fit[1])],
                          "已记录的环径平方与级次", "暗环级次 m", "D² / mm²")
        hint = "在水平中心线上对准同级暗环左右两侧，记录该级，再换一级。重复记录同一级会替换旧值。"
    return Result([camera], trace, readings, hint)


# White light: Gaussian spectral density in wavenumber, centered at 550 nm.
# Heights are signed relative to the zero of the calibrated scan coordinate.
CX = np.linspace(-24, 24, 97)
CY = np.linspace(-18, 18, 73)
Z = np.linspace(-5, 5, 201)
LAMBDA_UM = .550


def sample_height(sample, x, y):
    if sample == 0:
        return -.82 + 1.67 * (x >= 0) + np.zeros_like(y)
    if sample == 1:
        return .054 * x - .035 * y + .18
    return -.63 + 1.24 * (x >= 0) + .038 * x + .014 * y


def _interferogram(z, height, x, y, band):
    # Quoted bandwidth is the k-space FWHM expressed as equivalent wavelength
    # interval about the center. z is a displacement; OPD = 2 (z - h).
    opd = 2 * (z - height)
    sigma_k = (2 * np.pi / LAMBDA_UM**2) * (band / 1000) / np.sqrt(8 * np.log(2))
    visibility = .34 + .065 * np.sin(x / 8) * np.cos(y / 7)
    reflectance_phase = .92 + .34 * np.sin(y / 9)
    return .5 + visibility * np.exp(-.5 * (sigma_k * opd)**2) * np.cos(
        2 * np.pi * opd / LAMBDA_UM + reflectance_phase)


def _camera_frame(sample, band, z):
    x, y = CX[None, :], CY[:, None]
    return _interferogram(z, sample_height(sample, x, y), x, y, band)


def envelope(frames):
    """Magnitude of the analytic AC signal along the equally sampled z axis."""
    frames = np.asarray(frames)
    n = len(frames)
    weights = np.zeros(n)
    weights[1:(n + 1) // 2] = 2
    if n % 2 == 0:
        weights[n // 2] = 1
    weights = weights.reshape((n,) + (1,) * (frames.ndim - 1))
    return np.abs(np.fft.ifft(np.fft.fft(frames, axis=0) * weights, axis=0))


def _peak_positions(z, amplitudes):
    """Interpolate an interior envelope maximum on the calibrated scan axis."""
    n = len(z)
    shape = amplitudes.shape[1:]
    flat = amplitudes.reshape(n, -1)
    column = np.arange(flat.shape[1])
    peak = np.argmax(flat, axis=0)
    k = np.clip(peak, 1, n - 2)
    before, centre, after = flat[k-1, column], flat[k, column], flat[k+1, column]
    denominator = before - 2 * centre + after
    offset = np.divide(.5 * (before - after), denominator, out=np.zeros_like(centre),
                       where=np.abs(denominator) > 1e-12)
    offset = np.where((peak == k), np.clip(offset, -.5, .5), 0)
    return (z[peak] + (z[1] - z[0]) * offset).reshape(shape)


def reconstruct_heights(z, frames):
    """Recover heights from the intensity stack alone; batch rows to bound memory."""
    heights = np.empty(frames.shape[1:], dtype=float)
    for start in range(0, frames.shape[1], 8):
        batch = slice(start, start + 8)
        heights[batch] = _peak_positions(z, envelope(frames[:, batch]))
    return heights


@dataclass
class WhiteScan:
    sample: int
    band: float
    z: np.ndarray
    frames: np.ndarray
    heights: np.ndarray


def acquire_whitescan(v):
    """Acquire a physically calibrated z-stack and perform pixelwise reconstruction."""
    sample, band = int(v["sample"]), float(v["band"])
    frames = np.empty((len(Z), len(CY), len(CX)), dtype=np.float32)
    for k, z in enumerate(Z):
        frames[k] = _camera_frame(sample, band, z)
    return WhiteScan(sample, band, Z, frames, reconstruct_heights(Z, frames))


def _pixel(v, key):
    x, y = v[key + "x"], v[key + "y"]
    return int(np.argmin(abs(CY - y))), int(np.argmin(abs(CX - x)))


def _crosshair(camera, x, y, style):
    camera.paths.extend([(np.array([x - 1.2, x + 1.2]), [y, y], style),
                         ([x, x], np.array([y - 1.2, y + 1.2]), style)])


def whitescan(v):
    sample, band, z = int(v["sample"]), float(v["band"]), v["z"]
    scan = v.get("_white_scan")
    acquired = isinstance(scan, WhiteScan) and (scan.sample, scan.band) == (sample, band)
    camera = panel(_camera_frame(sample, band, z), "CCD · 当前扫描高度的干涉图", CX, CY, "μm", "μm")
    selected = ("a", "b")[int(v["active"])]
    camera.pick_x, camera.pick_y = selected + "x", selected + "y"
    panels = [camera]
    pixels = [_pixel(v, key) for key in ("a", "b")]
    camera.probes = [(label, float(CX[ix]), float(CY[iy]))
                     for label, (iy, ix) in zip(("A", "B"), pixels)]
    for (iy, ix), style in zip(pixels, ("line", "section")):
        _crosshair(camera, CX[ix], CY[iy], style)
    if acquired:
        topography = panel(scan.heights, "包络峰重建 · 表面高度 / μm", CX, CY, "μm", "μm", "height")
        topography.pick_x, topography.pick_y = camera.pick_x, camera.pick_y
        topography.paths = list(camera.paths)
        topography.probes = list(camera.probes)
        panels.append(topography)
        curves, peaks = [], []
        for key, (iy, ix) in zip(("A", "B"), pixels):
            raw = scan.frames[:, iy, ix]
            amplitudes = envelope(raw)
            peaks.append(float(_peak_positions(scan.z, amplitudes)))
            curves.append((key, amplitudes if v["traceview"] else raw))
        if not v["traceview"]:
            iy, ix = pixels[int(v["active"])]
            raw = scan.frames[:, iy, ix]
            curves.append((selected.upper() + " 上包络", raw.mean() + envelope(raw)))
        trace = Trace(scan.z, curves, "所选两像素的轴向" + ("调制度包络" if v["traceview"] else "干涉信号"),
                      "PZT 扫描坐标 z / μm", "调制度" if v["traceview"] else "相对强度", z, "z")
        readings = [("A 包络峰位置", f"{peaks[0]:+.3f} μm"), ("B 包络峰位置", f"{peaks[1]:+.3f} μm"),
                    ("两点高度差 B−A", f"{peaks[1]-peaks[0]:+.3f} μm")]
        hint = f"已采 {len(scan.z)} 帧，步距 0.05 μm。曲线取自十字标记处保存的像素，点击曲线移动 PZT。"
    else:
        iy, _ = pixels[int(v["active"])]
        trace = Trace(CX, [("当前像素行", camera.data[iy])], "实时横截线 · 采集完整序列后显示轴向曲线",
                      "像素横坐标 x / μm", "相对强度", v[selected + "x"], selected + "x")
        readings = [("PZT 坐标", f"{z:+.2f} μm"),
                    ("像素 A 当前强度", f"{camera.data[pixels[0]]:.3f}"),
                    ("像素 B 当前强度", f"{camera.data[pixels[1]]:.3f}")]
        hint = "先改变 PZT 坐标寻找条纹，再采集完整轴向序列并重建。移动 A、B 可比较视场内任意两个像素。"
    if v["reveal"]:
        readings.append(("盲样校验", ("台阶 +1.670 μm", "坡度 x +0.054，y −0.035",
                                     "台阶 +1.240 μm；坡度 x +0.038，y +0.014")[sample]))
    return Result(panels, trace, readings, hint)


EXPERIMENTS = (
    Experiment("wedge", "空气劈尖与牛顿环测量", "教材 §5.3.1–2 · 第五章课件第 10–20 页",
               "用双游标跨纹测量未知细丝直径，检验平板局部起伏，再记录多个暗环的直径拟合透镜曲率。",
               "两条同类暗纹之间跨过几段膜厚变化？怎样用整圈的左右读数减小找圆心带来的误差？",
               "2t = mλ；d = Lλ/(2Δx)；Dₘ² = 4Rλm + b",
               "近法向反射，两束等振幅，空气折射率为 1。牛顿环采用球面薄层近似，物面坐标以 mm 标定。",
               (choice("mode", "测量装置", ("空气劈尖 · 盲测细丝", "平板检验 · 条纹弯曲", "牛顿环 · 拟合曲率")),
                SAMPLE, wave_knob(), Knob("length", "接触棱至细丝 L", "mm", 25, 70, .5, 45),
                Knob("bump", "下板局部凸起（负值为凹）", "nm", -450, 450, 5, 210),
                ACTIVE, Knob("a", "游标 A", "mm", -4.5, 4.5, .001, -3.35),
                Knob("b", "游标 B", "mm", -4.5, 4.5, .001, .52),
                Knob("intervals", "跨越暗纹间隔数", "", 1, 50, 1, 5),
                Knob("order", "当前暗环级次 m", "", 1, 40, 1, 4),
                choice("ringplot", "定量曲线", ("中心强度截线", "实测 D² 对级次")), REVEAL), wedge),
    Experiment("whitescan", "白光干涉显微形貌测量", "教材 §5.5 · 第五章课件第 34–35 页",
               "操作 PZT 扫描白光干涉图，比较任选两像素的波包，从各像素的包络峰重建台阶或斜面。",
               "哪些像素在同一 z 处出现条纹？如果相邻载波峰都很亮，如何从波包确定表面高度？",
               "δ = 2(z−h)；I = I₀ + V·|γ(δ)| cos(k₀δ+φ)；ĥ = z包络峰",
               "单次反射，中心波长 550 nm，波数高斯谱。理想成像、每像素单一反射面；忽略边缘混光与多次反射。",
               (choice("sample", "未知表面", ("台阶试样", "斜面试样", "倾斜台阶")),
                Knob("band", "等效光谱带宽 FWHM", "nm", 65, 140, 5, 100),
                Knob("z", "PZT 扫描坐标 z", "μm", -5, 5, .05, -.8), ACTIVE,
                Knob("ax", "A 点 x", "μm", -24, 24, .5, -10), Knob("ay", "A 点 y", "μm", -18, 18, .5, 0),
                Knob("bx", "B 点 x", "μm", -24, 24, .5, 10), Knob("by", "B 点 y", "μm", -18, 18, .5, 0),
                choice("traceview", "已采曲线", ("两点干涉信号", "两点调制度包络")), REVEAL), whitescan),
)

PRESETS = {
    "wedge": (("盲测细丝", {}), ("观察凸起", {"mode": 1, "bump": 250}),
              ("观察凹陷", {"mode": 1, "bump": -250}),
              ("测量牛顿暗环", {"mode": 2, "a": -1.22, "b": 1.32})),
    "whitescan": (("未知台阶两侧", {}), ("斜面上相隔 20 μm", {"sample": 1}),
                  ("倾斜台阶", {"sample": 2}), ("比较较窄光谱", {"band": 65})),
}
SCAN_KEYS = {"wedge": "b", "whitescan": "z"}
ENABLED = {"wedge": lambda v: {"intervals": v["mode"] < 2, "length": v["mode"] < 2,
                                "bump": v["mode"] == 1, "order": v["mode"] == 2,
                                "ringplot": v["mode"] == 2}}
