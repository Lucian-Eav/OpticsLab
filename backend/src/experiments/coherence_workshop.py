"""Polarized Young fringes, virtual sources and localized fringes. Lengths in mm."""
import numpy as np

from ..model import Experiment, Knob, Result, Trace, choice, panel, wave_knob


def slit_terms(v):
    """Real Jones vectors from two polarizers illuminated by one 45° field."""
    axes = np.deg2rad([v["p1"], v["p2"]])
    amplitudes = np.cos(axes - np.pi / 4) * [1, np.sqrt(v["ratio"])]
    if v["shutter"]:
        amplitudes[int(v["shutter"]) - 1] = 0
    if v["analyzer"]:
        fields = (amplitudes * np.cos(axes - np.deg2rad(v["axis"])))[:, None]
    else:
        fields = amplitudes[:, None] * np.column_stack((np.cos(axes), np.sin(axes)))
    # Remove numerically residual transmission at exact extinction.
    fields[np.abs(fields) < 1e-14] = 0
    powers = (fields * fields).sum(axis=1)
    return *powers, 2 * fields[0].dot(fields[1])


def youngpol(v):
    i1, i2, cross = slit_terms(v)
    period = v["w"] * 1e-6 * 1000 / .40
    x, y = np.linspace(-6, 6, 801), np.linspace(-2.5, 2.5, 101)

    def signal(position):
        return np.maximum(0., i1 + i2 + cross * np.cos(2 * np.pi * position / period))

    line = signal(x)
    fp = panel(np.broadcast_to(line / 4, (len(y), len(x))), "双缝观察屏", x, y)
    fp.paths = [([v["probe"], v["probe"]], y[[0, -1]], "section")]
    fp.pick_x = "probe"
    tr = Trace(x, [("探针光强", line)], "沿屏扫描明、暗纹", "屏上位置 x / mm", "I / I₀", v["probe"])
    tr.pick_x = "probe"
    visibility = f"{abs(cross) / (i1 + i2):.3f}" if i1 + i2 else "无光"
    return Result([fp], tr, [("单路 I₁ / I₂（单位 I₀）", f"{i1:.3f} / {i2:.3f}"),
                            ("探针 I / I₀", f"{signal(v['probe']):.3f}"),
                            ("条纹可见度 V", visibility)],
                  "点击屏或截线放置探针。I₀ 为第一缝入射强度，屏图统一以 4I₀ 为满量程。")


ARM = 200.0                  # Source to splitter (Lloyd: source to near mirror edge).
HALF_APERTURE = 1.20         # Projected clear width of each half of a wavefront splitter.


def virtual_sources(v):
    """Half separation h and axial setback a of the effective point sources."""
    angle = v["angle"] * .001
    mode = int(v["device"])
    if mode == 2:
        return v["height"], ARM
    if mode == 1:
        return ARM * (.50 * angle), ARM  # Thin biprism, n=1.50.
    return ARM * np.sin(angle), ARM * np.cos(angle)


def overlap_bounds(v, distance, tilt=0):
    """Four illuminated edges in screen coordinates u, including finite half apertures.

    A ray from (−a,s) through the aperture edge (0,q) reaches x=q+m z.
    The screen is x=u cos(t), z=L+u sin(t).
    """
    h, a = virtual_sources(v)
    cosine, sine = np.cos(np.radians(tilt)), np.sin(np.radians(tilt))

    def edge(q, s):
        slope = (q - s) / a
        return (q + slope * distance) / (cosine - slope * sine)

    if v["device"] == 2:
        # Mirror runs from z=0 to beyond the detector. Direct light fills x>=0.
        return (0., np.inf), (0., edge(0, -h))
    return (edge(0, h), edge(HALF_APERTURE, h)), (edge(-HALF_APERTURE, -h), edge(0, -h))


def path_difference(x, y, z, h, setback):
    """r_minus − r_plus, rationalized for accuracy close to the central fringe."""
    rest = (z + setback)**2 + y**2
    return 4 * h * x / (np.sqrt(rest + (x + h)**2) + np.sqrt(rest + (x - h)**2))


def virtual(v):
    h, a = virtual_sources(v)
    lam = v["w"] * 1e-6
    length, tilt = v["distance"], np.radians(v["tilt"])
    u, y = np.linspace(-5, 5, 741), np.linspace(-2.4, 2.4, 111)
    x, z = u * np.cos(tilt), length + u * np.sin(tilt)
    bounds = overlap_bounds(v, length, v["tilt"])
    lit1, lit2 = [(u >= low) & (u <= high) for low, high in bounds]
    reflection_sign = -1 if v["device"] == 2 else 1
    phase = 2 * np.pi * path_difference(x, y[:, None], z, h, a) / lam
    camera = .25 * (lit1.astype(float) + lit2 + 2 * reflection_sign * (lit1 & lit2) * np.cos(phase))
    fp = panel(camera, "观察面上的照度与交叠边界", u, y, "屏内坐标 u / mm", "高度 y / mm")
    lo = max(edge[0] for edge in bounds)
    hi = min(edge[1] for edge in bounds)
    fp.paths = [([edge, edge], y[[0, -1]], "section") for edge in (lo, hi) if -5 <= edge <= 5]

    # Meridional section displays geometrical OPD, including the region where
    # a physical half-aperture or mirror blocks one branch.
    depth, transverse = np.linspace(170, 1130, 361), np.linspace(-5, 5, 301)
    opd = path_difference(transverse[:, None], 0., depth, h, a)
    meridian = panel(.5 + .5 * np.cos(2 * np.pi * opd / lam), "等光程差面 · 轴截面 y=0", depth,
                     transverse, "轴向 z / mm", "横向 x / mm")
    b1, b2 = overlap_bounds(v, depth)
    extent = np.ones_like(depth)
    meridian.paths = [(depth, np.maximum(b1[0], b2[0]) * extent, "line"),
                      (depth, np.minimum(b1[1], b2[1]) * extent, "line"),
                      (length + np.array([-5., 5.]) * np.tan(tilt), [-5, 5], "section")]
    meridian.pick_x = "distance"
    trace = Trace(u, [("相机中央行", camera[len(y)//2])], "穿过交叠区的屏面截线",
                  "屏内坐标 u / mm", "I / 双束峰值")
    spacing = lam * np.hypot(length + a, h) / (2 * h * np.cos(tilt))
    return Result([fp, meridian], trace, [("等效光源间距", f"{2*h:.3f} mm"),
                                         ("交叠区宽（沿屏）", f"{max(0., hi-lo):.3f} mm"),
                                         ("中心附近条纹间距", f"{spacing:.3f} mm")],
                  "轴截面的亮线表示几何光程差为整波长，实线夹住可干涉区域，点划线为当前观察面。")


FOCAL = 50.0
PUPIL_RMS = 3.0
FIELD_RMS = 4.0
REFERENCE_RADIUS = 1.5
WEDGE_SLOPE = .00025
WEDGE_CENTRE = .00798
GLASS_INDEX = 1.5
PLATE = .532


def localized_field(v, distance, x, y):
    """Mean phasor and illumination envelope at a pixel of the moving sensor.

    In each meridian, the ray vector is Gaussian and the sensor coordinate
    is its linear paraxial projection. Conditional averaging of exp(i phase)
    over all rays at a pixel is the incoherent sum of their two-beam images.
    """
    lam = v["w"] * 1e-6
    sigma_sq = (v["source"] * .001)**2
    pupil_sq = PUPIL_RMS**2
    z = np.asarray(distance)
    A = 1 - z / FOCAL
    radius_sq = x*x + y*y
    if v["mode"] == 0:
        # Thin lens after a wedge at object distance 2f. Gaussian pupil
        # transmission weights the ray at q=u+2f*eta.
        B = 2 * FOCAL - z
        norm = pupil_sq + FIELD_RMS**2 + (2*FOCAL)**2 * sigma_sq
        vu = FIELD_RMS**2 * (pupil_sq + (2*FOCAL)**2 * sigma_sq) / norm
        ve = sigma_sq * (pupil_sq + FIELD_RMS**2) / norm
        cov = -FIELD_RMS**2 * 2 * FOCAL * sigma_sq / norm
        vx = A*A*vu + 2*A*B*cov + B*B*ve
        conditional_var = B*B * FIELD_RMS**2 * sigma_sq * pupil_sq / (norm * vx)
        mean_u = (A*vu + B*cov) * x / vx
        slope = 4 * np.pi * WEDGE_SLOPE / lam
        phasor = np.exp(-.5 * slope**2 * conditional_var +
                        1j * (4*np.pi*WEDGE_CENTRE/lam + slope * mean_u))
    else:
        # Parallel plate: x = z*theta + A*q. Its angular phase through O(theta²)
        # is phi0 − c|theta|². Average the quadratic phase in both meridians.
        vx = z*z * sigma_sq + A*A * pupil_sq
        conditional_var = sigma_sq * A*A * pupil_sq / vx
        mean_sq = (z * sigma_sq / vx)**2 * radius_sq
        c = 2*np.pi*PLATE / (GLASS_INDEX * lam)
        factor = 1 + 2j * c * conditional_var
        phasor = np.exp(1j * 4*np.pi*GLASS_INDEX*PLATE/lam - 1j*c*mean_sq/factor) / factor
    return phasor, np.exp(-radius_sq / (2*vx))


def localization(v):
    x, y = np.linspace(-4, 4, 421), np.linspace(-2.1, 2.1, 191)
    position = v["focus"]
    phasor, light = localized_field(v, position, x[None, :], y[:, None])
    cam = panel(np.clip(.5 * light * (1 - phasor.real), 0, 1), "移动相机 · 反射条纹", x, y)
    cam.equal = True
    distance = np.linspace(35, 120, 341)
    focus = FOCAL * (2 if v["mode"] == 0 else 1)
    reference, _ = localized_field(v, distance, REFERENCE_RADIUS, 0)
    now, _ = localized_field(v, position, REFERENCE_RADIUS, 0)
    trace = Trace(distance, [("参考像素可见度", abs(reference))], "相机导轨上的调焦曲线",
                  "透镜至相机 z / mm", "局部可见度 V", position)
    trace.pick_x = "focus"
    name = "劈尖像面" if v["mode"] == 0 else "透镜后焦面"
    return Result([cam], trace, [("定域面在相机导轨上", f"{name} {focus:.0f} mm"),
                                ("相机离焦量", f"{position-focus:+.1f} mm"),
                                ("参考像素 V", f"{abs(now):.4f}")],
                  "可见度取相机 (1.50 mm, 0) 处的局部相位调制度。每张相机图按当前照明包络峰值曝光。")


EXPERIMENTS = (
    Experiment("youngpol", "杨氏双缝偏振与可见度", "第四章课件第 3–17、23–24 页",
               "转动两缝后的偏振片，分别挡住每条光路，再插入检偏器观察能否恢复干涉。",
               "何时两个缝都透光，明暗纹仍完全消失？恢复条纹后，平均光强会怎样改变？",
               "I = I₁ + I₂ + 2(E₁·E₂) cos δ，V = (Imax−Imin)/(Imax+Imin)",
               "同一束 45° 线偏振单色光照明，缝距 0.40 mm，屏距 1.00 m。理想极窄缝、傍轴中央视场，忽略单缝包络。",
               (wave_knob(), Knob("p1", "缝一偏振轴", "°", 0, 180, 1, 45),
                Knob("p2", "缝二偏振轴", "°", 0, 180, 1, 45),
                Knob("ratio", "入射强度比 I₂₀/I₁₀", "", .05, 1., .01, 1.),
                choice("shutter", "遮光片", ("双缝全开", "挡住缝一", "挡住缝二")),
                choice("analyzer", "公共检偏器", ("移出", "插入")),
                Knob("axis", "检偏器方位", "°", 0, 180, 1, 45),
                Knob("probe", "测光探针 x", "mm", -6, 6, .001, 0)), youngpol),
    Experiment("virtual", "分波前干涉与虚光源", "第四章课件第 12–20、25–30 页",
               "替换双面镜、双棱镜或洛埃镜，移动并倾斜同一块观察屏，核对等光程差面与屏的交线。",
               "在哪些位置能同时收到两路光？洛埃镜的零几何光程差处为什么是暗纹？",
               "Δ = r₋ − r₊，Δx ≈ λD/d，洛埃镜另加反射相位 π",
               "单色相干点源。双分束件取投影半孔径 1.20 mm，小角度近似。洛埃镜理想等幅、掠入射反射相移 π。照度忽略视场内微小的球面扩散差。",
               (choice("device", "分波前装置", ("菲涅耳双面镜", "菲涅耳双棱镜", "洛埃镜")),
                wave_knob(), Knob("angle", "双镜夹角／棱镜底角", "mrad", 1, 6, .1, 4.),
                Knob("height", "洛埃镜源高 h", "mm", .20, 1.0, .01, .40),
                Knob("distance", "器件至屏中心 L", "mm", 200, 1100, 1, 600),
                Knob("tilt", "观察屏倾角", "°", -55, 55, 1, 0)), virtual),
    Experiment("localization", "条纹定域与调焦", "第四章课件第 33–54 页 · 第五章课件第 2–7 页",
               "给薄膜换上不同角宽的扩展光源，在透镜后移动相机，寻找等倾环或等厚直纹最清楚的位置。",
               "同一透镜后面，为什么劈尖须对焦在薄膜的像面，平板却须对焦在透镜的后焦面？",
               "x = (1−z/f)q + zθ，V(x,z) = |⟨exp(iδ)⟩像素|",
               "理想薄透镜 f=50 mm，圆对称高斯光源、光瞳与薄膜照明。傍轴两束等幅反射，不同照明方向作强度叠加，忽略衍射、像差与多次反射。",
               (choice("mode", "薄膜与条纹", ("空气劈尖 · 等厚", "平行玻璃板 · 等倾")),
                wave_knob(), Knob("source", "光源角宽 σ（单轴 RMS）", "mrad", 2, 65, 1, 32),
                Knob("focus", "透镜至相机 z", "mm", 35, 120, .1, 100)), localization),
)

PRESETS = {
    "youngpol": (("平行偏振 · 等强", {}), ("正交 · 无条纹", {"p1": 0, "p2": 90}),
                 ("正交后插入 45° 检偏器", {"p1": 0, "p2": 90, "analyzer": 1}),
                 ("不等强 · 1∶4", {"ratio": .25})),
    "virtual": (("双面镜 · 对称亮纹", {}), ("双棱镜 · 有限交叠", {"device": 1}),
                ("洛埃镜 · 边缘暗纹", {"device": 2}), ("斜屏截取等程差面", {"tilt": 45})),
    "localization": (("劈尖 · 膜的清晰像", {}), ("劈尖 · 宽源离焦", {"focus": 80}),
                     ("劈尖 · 窄源离焦", {"focus": 80, "source": 3}),
                     ("平板 · 后焦面圆环", {"mode": 1, "focus": 50}),
                     ("平板 · 相机离焦", {"mode": 1, "focus": 65})),
}
SCAN_KEYS = {"youngpol": "probe", "virtual": "distance", "localization": "focus"}
ENABLED = {"youngpol": lambda v: {"axis": bool(v["analyzer"])},
           "virtual": lambda v: {"angle": v["device"] != 2, "height": v["device"] == 2}}
