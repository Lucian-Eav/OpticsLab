"""Camera radiometry and vector boundary probes at a lossless planar interface."""

from functools import lru_cache
from pathlib import Path

import numpy as np

from ..model import Experiment, Knob, Result, Trace, choice, panel
from .interfaces import coefficients


SAMPLE_NAMES = ("标定玻璃 · n=1.50", "未知样品 A", "未知样品 B", "未知样品 C")
SAMPLE_INDICES = (1.50, 1.33, 1.62, 1.78)
COMPONENTS = ("E 切向", "H 切向", "D 法向", "B 法向", "E 法向", "D 切向", "H 法向", "B 切向")
QUANTITIES = ("E", "H", "D", "B", "E", "D", "H", "B")
NORMAL = (False, False, True, True, True, False, True, False)
UNITS = {"E": "E₀", "H": "E₀/Z₀", "D": "ε₀E₀", "B": "E₀/c"}


@lru_cache(maxsize=1)
def window_layers():
    """Return bottom-up, linear RGB scene radiances in the camera's visual coordinates."""
    def linear(encoded):
        a = encoded[::-1].astype(np.float32) / 255
        return np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)

    with np.load(Path(__file__).resolve().parents[1] / "assets" / "window_scenes.npz") as stored:
        outdoor, indoor = linear(stored["outdoor"]), linear(stored["indoor"])
    return outdoor, indoor


def window_powers(angle, axis, index, analyzer=True):
    """Unpolarized source power fractions reaching the camera for reciprocal rays."""
    theta = np.deg2rad(angle)
    rs = np.abs(coefficients(theta, 1., index, 0)[0]) ** 2
    rp = np.abs(coefficients(theta, 1., index, 1)[0]) ** 2
    a = np.deg2rad(axis)
    ws, wp = (0.5 * np.cos(a)**2, 0.5 * np.sin(a)**2) if analyzer else (0.5, 0.5)
    return ws * rs + wp * rp, ws * (1 - rs) + wp * (1 - rp)


def window(v):
    outside, inside = window_layers()
    n = SAMPLE_INDICES[int(v["sample"])]
    has_filter = bool(v["analyzer"])
    wr, wt = window_powers(v["angle"], v["axis"], n, has_filter)
    bout, bin_ = v["outside"] / 100, v["inside"] / 100
    image = np.asarray(outside * np.float32(bout * wr) + inside * np.float32(bin_ * wt))
    h, w = image.shape[:2]
    photo = panel(image, "橱窗取景 · 楼阁倒影与室内咖啡杯", (0, w - 1), (0, h - 1), "px", "px", "rgb")
    estimate = float(np.tan(np.deg2rad(v["measured_angle"])))
    if v["mode"] == 0:
        angles = np.linspace(0, 180, 361)
        wr_scan, wt_scan = window_powers(v["angle"], angles, n, has_filter)
        # Mean linear luminance in the captured frame. Only the two scalar
        # calibrations are cached, so turning the analyzer needs no image sweep.
        mean_out, mean_in = window_luminances()
        reflection = np.broadcast_to(wr_scan * bout * mean_out, angles.shape)
        transmission = np.broadcast_to(wt_scan * bin_ * mean_in, angles.shape)
        trace = Trace(angles, [("楼阁", reflection), ("杯子", transmission),
                               ("合计", reflection + transmission)],
                      "转动检偏镜时的平均亮度", "检偏轴 α / °（0° 透 s，90° 透 p）", "相对亮度", v["axis"])
        if has_filter:
            trace.pick_x = "axis"
        reflected_light, room_light = wr * bout * mean_out, wt * bin_ * mean_in
        total = reflected_light + room_light
        readings = [("楼阁平均亮度", f"{reflected_light:.4f}"),
                    ("杯子平均亮度", f"{room_light:.4f}"),
                    ("倒影占总亮度", f"{100 * reflected_light / total:.1f}%" if total else "无入光")]
        scale = "室外楼阁由玻璃反射，咖啡杯的光从室内透出。曲线和读数为整帧平均的线性亮度。"
    else:
        angles = np.linspace(35, 75, 801)
        rp = np.abs(coefficients(np.deg2rad(angles), 1., n, 1)[0]) ** 2
        current_rp = abs(coefficients(np.deg2rad(v["angle"]), 1., n, 1)[0]) ** 2
        trace = Trace(angles, [("p 反射率", rp)], "标记 p 反射率最低的位置",
                      "从外侧法线量起的入射角 θ / °", "Rₚ", v["measured_angle"])
        trace.pick_x = "measured_angle"
        readings = [("当前角度 Rₚ", f"{100 * current_rp:.3f}%"),
                    ("记录的极小角", f"{v['measured_angle']:.1f}°"), ("反演折射率", f"{estimate:.3f}")]
        scale = ("曲线给出 p 通道的单独标定结果。点击谷底或调整“记录的极小角”得到折射率。"
                 + (f" 样品参考 n={n:.3f}，本次相对偏差 {100*(estimate/n-1):+.2f}%。"
                    if v["reveal"] else " 可在右侧核对样品。"))
    return Result([photo], trace, readings, scale)


@lru_cache(maxsize=1)
def window_luminances():
    weights = np.array((0.2126, 0.7152, 0.0722))
    return tuple(float(layer.mean(axis=(0, 1), dtype=np.float64) @ weights) for layer in window_layers())


def wave_vectors(n1, n2, mu2, theta, pol):
    """Return kz/k0 and normalized E, Z0 H of each wave (incident, reflected, transmitted).

    x-z plane of incidence, +z normal into medium 2, E_i magnitude one.
    H follows from k × E, also for complex transmitted wave vectors.
    """
    s1, c1 = np.sin(theta), np.cos(theta)
    s2 = n1 * s1 / n2
    c2 = np.sqrt(1 - s2**2 + 0j)
    adm1, adm2 = n1, n2 / mu2
    if pol == 0:
        den = adm1 * c1 + adm2 * c2
        r, t = (adm1 * c1 - adm2 * c2) / den, 2 * adm1 * c1 / den
    else:
        den = adm2 * c1 + adm1 * c2
        r, t = (adm2 * c1 - adm1 * c2) / den, 2 * adm1 * c1 / den
    waves = []
    for n, adm, st, ct, amp in ((n1, adm1, s1, c1, 1.), (n1, adm1, s1, -c1, r),
                                (n2, adm2, s2, c2, t)):
        direction = np.array((st, 0, ct))
        e = amp * (np.array((0., 1., 0.)) if pol == 0 else np.array((ct, 0, -st)))
        waves.append((n * ct, e, adm * np.cross(direction, e)))
    return waves


def component_waves(v):
    """Scalar amplitudes on their signed laboratory axes and the three normal wave vectors."""
    index = int(v["component"])
    pol = int(v["pol"])
    field = QUANTITIES[index]
    electric = field in ("E", "D")
    axis = 2 if NORMAL[index] else (1 - pol if electric else pol)
    waves = wave_vectors(v["n1"], v["n2"], v["mu2"], np.deg2rad(v["angle"]), pol)
    amplitudes = []
    for (kz, e, h), n, mu in zip(waves, (v["n1"], v["n1"], v["n2"]), (1, 1, v["mu2"])):
        factor = n**2 / mu if field == "D" else mu if field == "B" else 1.
        amplitudes.append(factor * (e if electric else h)[axis])
    return np.array([w[0] for w in waves]), np.array(amplitudes), field + "xyz"[axis]


def probe_field(z, kz, amplitudes, *, right=None):
    """Complex field on a normal cut. At z=0 either one-sided limit can be requested."""
    z = np.asarray(z)
    medium2 = z >= 0 if right is None else right
    left_depth = np.where(medium2, 0., z)
    right_depth = np.where(medium2, z, 0.)
    a, b, t = amplitudes
    return np.where(medium2, t * np.exp(2j*np.pi*kz[2]*right_depth),
                    a*np.exp(2j*np.pi*kz[0]*left_depth) + b*np.exp(2j*np.pi*kz[1]*left_depth))


def boundary(v):
    kz, amp, symbol = component_waves(v)
    # Duplicate zero to draw the correct jump between the two one-sided limits.
    z = np.r_[np.linspace(-1.5, 0, 301), np.linspace(0, 1.5, 301)]
    side2 = np.arange(z.size) >= z.size // 2
    field = probe_field(z, kz, amp, right=side2)
    phases = np.linspace(0, 360, 145)
    cycle = np.exp(-1j * np.deg2rad(phases))
    phase = np.exp(-1j * np.deg2rad(v["time"]))
    map_z = np.linspace(-1.5, 1.5, 601)
    snapshot = probe_field(map_z, kz, amp)
    bound = max(1., float(abs(amp[0])+abs(amp[1])), float(abs(amp[2])))
    picture = panel((cycle[:, None] * snapshot).real / bound, f"{symbol} · 穿过界面的时间记录",
                    map_z, phases, "z / λ₀", "ωt / °", "signed")
    picture.paths = [([0, 0], picture.ylim, "line"), ([v["probe"]]*2, picture.ylim, "section"),
                     (picture.xlim, [v["time"]]*2, "line")]
    picture.pick_x = "probe"
    unit = UNITS[QUANTITIES[int(v["component"])]]
    trace = Trace(z, [("瞬时场", (field * phase).real), ("振幅", np.abs(field))],
                  "场分量沿法线的剖面", "探针深度 z / λ₀", f"{symbol} / ({unit})", v["probe"])
    trace.pick_x = "probe"
    left, right = ((amp[0] + amp[1]) * phase).real, (amp[2] * phase).real
    value = (probe_field(v["probe"], kz, amp) * phase).real
    def reading(number):
        return f"{0 if abs(number) < 0.0005 else number:+.3f}"

    return Result([picture], trace, [(f"A · {symbol}(0⁻)", reading(left)),
                                     (f"B · {symbol}(0⁺)", reading(right)),
                                     (f"移动探针 · {symbol}", reading(value))],
                  f"同一时刻 B−A = {reading(right-left)}，单位 {unit}。图中黑至白对应 −{bound:.2f} 至 +{bound:.2f}。"
                  " 左侧叠加入射和反射波。z=0 处移动探针取右极限。")


EXPERIMENTS = (
    Experiment("window", "偏振镜拍橱窗与布儒斯特测角", "课件三 第 43–52 页 · 教材第 3 章",
               "转动相机前的检偏镜，比较橱窗上的楼阁倒影和室内咖啡杯，再用反射极小角测未知样品的折射率。",
               "怎样调节检偏轴和拍摄角度，能让杯子清晰而楼阁倒影最暗？",
               "Rₚ(θᴮ) = 0，n₂ = n₁ tan θᴮ",
               "两路光非偏振且互不相干。空气侧 n₁=1。两图表示对应观察方向的场景亮度，忽略色散、背面反射、景深和视角畸变。",
               (choice("mode", "实验任务", ("拍摄橱窗", "测量布儒斯特角")),
                Knob("angle", "相机与外侧法线 θ", "°", 0, 82, 0.1, 56.3),
                Knob("axis", "检偏轴 α（从 s 起）", "°", 0, 180, 1, 0),
                choice("sample", "橱窗样品", SAMPLE_NAMES),
                Knob("measured_angle", "记录的极小角", "°", 35, 75, 0.1, 45),
                Knob("outside", "室外照明", "%", 0, 100, 1, 100),
                Knob("inside", "室内照明", "%", 0, 100, 1, 10),
                choice("analyzer", "镜前检偏镜", ("移开", "装入"), 1),
                choice("reveal", "核对样品", ("暂不显示参考值", "显示参考值与偏差"))), window),
    Experiment("boundary", "界面两侧电磁场探针", "课件三 第 30–43 页 · 教材第 3 章",
               "选取 E、H、D、B 的切向或法向分量，同时读取界面两侧的极限，沿法线移动探针查看完整场。",
               "为什么 p 波的法向电场可以跳变，而同一位置的法向电位移连续？",
               "Eₜ₁ = Eₜ₂，Hₜ₁ = Hₜ₂，Dₙ₁ = Dₙ₂，Bₙ₁ = Bₙ₂",
               "界面无自由面电荷和自由面电流。两均匀介质各向同性、无损。入射面为 xz，介质 2 在 z>0。μᵣ₁=1，εᵣ=n²/μᵣ。",
               (choice("component", "探测场分量", COMPONENTS, 4),
                choice("pol", "入射偏振", ("s · E 沿 y", "p · H 沿 y"), 1),
                Knob("probe", "移动探针 z", "λ₀", -1.5, 1.5, 0.01, 0.20),
                Knob("time", "时间相位 ωt", "°", 0, 360, 1, 0),
                Knob("angle", "入射角 θ", "°", 0, 80, 0.1, 45),
                Knob("n1", "介质 1 折射率", "", 1, 2, 0.01, 1),
                Knob("n2", "介质 2 折射率", "", 1, 2, 0.01, 1.5),
                Knob("mu2", "介质 2 相对磁导率", "", 0.5, 2, 0.01, 1)), boundary),
)

PRESETS = {
    "window": (("看楼阁倒影 · 透 s", {}), ("看室内杯子 · 透 p", {"axis": 90}),
               ("正入射 · 旋转失去作用", {"angle": 0}), ("移开检偏镜", {"analyzer": 0}),
               ("未知样品 A · 寻找反射谷", {"mode": 1, "sample": 1, "axis": 90, "angle": 45}),
               ("未知样品 B · 独立测量", {"mode": 1, "sample": 2, "axis": 90, "angle": 45})),
    "boundary": (("p 波 · E 法向跃变", {}), ("p 波 · D 法向连续", {"component": 2}),
                 ("s 波 · E 切向连续", {"pol": 0, "component": 0}),
                 ("s 波 · H 切向连续", {"pol": 0, "component": 1}),
                 ("磁性介质 · H 法向跃变", {"pol": 0, "mu2": 1.5, "component": 6}),
                 ("全反射 · 检查倏逝场", {"n1": 1.5, "n2": 1, "angle": 55, "pol": 0, "component": 0})),
}
SCAN_KEYS = {"window": "angle", "boundary": "time"}
DEFAULT_VIEWS = {"window": "camera", "boundary": "analysis"}
ENABLED = {"window": lambda v: {"axis": bool(v["analyzer"]),
                                 "measured_angle": bool(v["mode"]), "reveal": bool(v["mode"])}}
