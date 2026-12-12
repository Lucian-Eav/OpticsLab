import numpy as np
from ..model import Experiment, Knob, Result, Trace, axes, panel, wave_knob


def double_slit(v):
    lam, width, pitch, length = v["w"] * 1e-6, v["a"], v["d"], v["z"] * 1000
    x, y = axes(14, 3.4, 1001)
    phase = 2 * np.pi * pitch * x / (lam * length)
    env = np.sinc(width * x / (lam * length)) ** 2
    # Uniform incoherent source in angle, Gaussian narrowband source in frequency,
    # and independent slit intensity ratio. All visibility factors multiply.
    ratio = v["ratio"]
    spatial = np.sinc(pitch * v["source"] * 1e-3 / lam)
    opd = pitch * x / length
    spectral = np.exp(
        -0.5 * (2 * np.pi * opd * (v["band"] * 1e-6 / 2.355) / lam**2) ** 2
    )
    visibility = 2 * np.sqrt(ratio) / (1 + ratio) * spatial * spectral
    profile = env * (1 + ratio + (1 + ratio) * visibility * np.cos(phase)) / 4
    envelope = env * (1 + ratio) * (1 + np.abs(visibility)) / 4
    # Separable illumination along the long slit axis: a Gaussian of 60 µm
    # 1/e field radius in the aperture remains Gaussian in the far field.
    vertical_radius = lam * length / (np.pi * 0.06)
    image = np.outer(np.exp(-2 * (y / vertical_radius) ** 2), profile)
    return Result(
        [panel(image, "接收屏上的二维光强", x, y)],
        Trace(
            x,
            [("光强", profile), ("包络", envelope)],
            "中心强度剖面",
            "屏上位置 x / mm",
            "I / I₀",
        ),
        [
            ("条纹间距", f"{lam*length/pitch:.2f} mm"),
            ("缝距 / 缝宽", f"{pitch/width:.2f}"),
            ("轴上可见度", f"{abs(visibility[len(x)//2]):.2f}"),
        ],
    )


def michelson(v):
    x, y = axes(7, 4)
    lam = v["w"] * 1e-6

    def intensity(pos, move):
        return (
            1
            + np.cos(2 * np.pi * (2 * move * 0.001 + 2 * pos * v["tilt"] * 0.001) / lam)
        ) / 2

    scan = np.linspace(0, 3, 901)
    image = np.tile(intensity(x, v["move"]), (len(y), 1))
    return Result(
        [panel(image, "虚空气楔的等厚条纹", x, y)],
        Trace(
            scan,
            [("中心探测器", intensity(0, scan))],
            "移镜扫描",
            "镜面位移 / μm",
            "I / I₀",
            v["move"],
        ),
        [
            ("往返光程变化", f"{2*v['move']:.3f} μm"),
            ("累计周期", f"{2*v['move']*1000/v['w']:.2f}"),
        ],
    )


def newton_intensity(rsq, wavelength_nm, radius_m, gap_um):
    """Relative reflected intensity at squared radial distance in mm²."""
    return np.sin(np.pi * (rsq / (radius_m * 1000) + 2 * gap_um * 0.001)
                  / (wavelength_nm * 1e-6)) ** 2


def newton(v):
    x, y = axes(2.5, 1.5)
    lam, radius = v["w"] * 1e-6, v["r"] * 1000
    def intensity(rsq):
        return newton_intensity(rsq, v["w"], v["r"], v["gap"])

    image = intensity(x[None, :] ** 2 + y[:, None] ** 2)
    return Result(
        [panel(image, "反射光中的牛顿环", x, y)],
        Trace(
            x,
            [("光强", intensity(x * x))],
            "直径上的强度分布",
            "径向截线 x / mm",
            "I / I₀",
        ),
        [
            ("接触时第一暗环半径", f"{np.sqrt(lam*radius):.3f} mm"),
            ("中心光强", f"{intensity(0):.3f}"),
        ],
    )


def fabry(v):
    x, y = axes(12, 7)
    lam, gap, reflect = v["w"] * 1e-6, v["gap"], v["r"]
    coeff = 4 * reflect / (1 - reflect) ** 2

    def transmission(delta):
        return 1 / (1 + coeff * np.sin(delta / 2) ** 2)

    # Focal plane of a 100 mm lens. Exact chief ray angle.
    radius = np.hypot(x[None, :], y[:, None])
    image = transmission(4 * np.pi * gap / lam / np.sqrt(1 + (radius / 100) ** 2))
    order = np.linspace(-1.5, 1.5, 1601)
    return Result(
        [panel(image, "透射等倾圆环", x, y)],
        Trace(
            order,
            [("透过率", transmission(2 * np.pi * order))],
            "艾里透射峰",
            "相对干涉级次",
            "T",
        ),
        [
            ("自由光谱范围", f"{299.792458/(2*gap):.1f} GHz"),
            ("反射率", f"{reflect:.2f}"),
        ],
    )


EXPERIMENTS = (
    Experiment(
        "double",
        "杨氏双缝",
        "教材 §4.3、§8.1、附录 D · 课件四、七",
        "改变两条狭缝的尺寸，观察干涉条纹怎样落在衍射包络中。",
        "把缝距设为缝宽的三倍。第三条亮纹去了哪里？再只改变光源宽度，看看消失的是哪一部分。",
        "I ∝ sinc²(πax/λL) [1 + V cos(2πdx/λL)]",
        "远场、傍轴。横向均匀照明，沿缝方向为束腰半径 60 μm 的高斯场。均匀角宽光源与窄带高斯谱只修正干涉项。光强相对等强相干双缝轴上值。sinc(u)=sin(u)/u。",
        (
            wave_knob(),
            Knob("d", "缝中心距 d", "mm", 0.12, 0.6, 0.005, 0.24),
            Knob("a", "单缝宽度 a", "mm", 0.02, 0.10, 0.005, 0.06),
            Knob("z", "传播距离 L", "m", 0.6, 2.4, 0.01, 1.2),
            Knob("source", "光源全角宽", "mrad", 0, 4, 0.05, 0),
            Knob("band", "谱宽 FWHM", "nm", 0, 25, 1, 0),
            Knob("ratio", "两缝强度比", "", 0, 1, 0.01, 1),
        ),
        double_slit,
    ),
    Experiment(
        "michelson",
        "迈克尔逊干涉",
        "教材 §5.4 · 课件五",
        "微移一面反射镜，观察倾斜双臂的条纹和中心探测器。",
        "一次完整的明暗周期需要把镜子移动多远？把波长换掉再试一次。",
        "Δ = 2s + 2αx；I/I₀ = [1 + cos(2πΔ/λ)]/2",
        "空气中单色、等强、近正入射的双臂。初始中心取亮端口，小倾角近似。",
        (
            wave_knob(),
            Knob("move", "镜面位移 s", "μm", 0, 3, 0.005, 0),
            Knob("tilt", "镜面倾角 α", "mrad", 0, 0.45, 0.005, 0.15),
        ),
        michelson,
    ),
    Experiment(
        "newton",
        "牛顿环",
        "教材 §5.3.2 · 课件五",
        "改变曲率半径或中心间隙，观察反射暗环的位置。",
        "从接触开始抬起透镜，中心第一次变亮时，空气层有多厚？",
        "2t ≈ r²/R + 2h；I/I₀ = sin²(2πt/λ)",
        "平凸透镜与玻璃平板之间为空气膜；计入一次半波损失，忽略多次反射。",
        (
            wave_knob(),
            Knob("r", "透镜曲率半径", "m", 0.3, 2, 0.01, 0.9),
            Knob("gap", "中心间隙 h", "μm", 0, 1, 0.005, 0),
        ),
        newton,
    ),
    Experiment(
        "fp",
        "法布里–珀罗干涉",
        "教材 §5.6 · 课件四、五",
        "查看平行平板的透射圆环与扫描一个级次时的透射峰。",
        "提高反射率时，峰的位置、宽度和峰值分别怎样变化？",
        "T = 1 / [1 + 4R sin²(δ/2)/(1−R)²]",
        "无损、对称空气腔，观察透镜焦距 100 mm。曲线以某个共振级次为原点。",
        (
            wave_knob(),
            Knob("r", "镜面反射率 R", "", 0.1, 0.95, 0.01, 0.72),
            Knob("gap", "腔长", "mm", 0.05, 0.5, 0.001, 0.16),
        ),
        fabry,
    ),
)
