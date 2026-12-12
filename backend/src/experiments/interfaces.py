import numpy as np
from ..model import Experiment, Knob, Result, Trace, choice, panel, wave_knob


def coefficients(theta, n1, n2, pol):
    c1 = np.cos(theta)
    c2 = np.sqrt(1 - (n1 * np.sin(theta) / n2) ** 2 + 0j)
    if pol == 0:
        return (
            (n1 * c1 - n2 * c2) / (n1 * c1 + n2 * c2),
            2 * n1 * c1 / (n1 * c1 + n2 * c2),
            c2,
        )
    return (
        (n2 * c1 - n1 * c2) / (n2 * c1 + n1 * c2),
        2 * n1 * c1 / (n2 * c1 + n1 * c2),
        c2,
    )


def interface(v):
    n1, n2, pol = v["n1"], v["n2"], v["pol"]
    theta = np.deg2rad(v["angle"])
    r, t, ct = coefficients(theta, n1, n2, pol)
    x = np.linspace(-2.5, 2.5, 650)
    y = np.linspace(-1.5, 1.5, 231)
    # Interface normal +y; s: Ey(out of plane), p: use transverse H for a consistent scalar.
    ky = 2 * np.pi * n1 * np.cos(theta)
    phasor = np.exp(2j * np.pi * n1 * np.sin(theta) * x)
    pos = y >= 0
    field = np.empty((len(y), len(x)))
    field[~pos] = (
        (np.exp(1j * ky * y[~pos]) + r * np.exp(-1j * ky * y[~pos]))[:, None] * phasor
    ).real
    amp = t if pol == 0 else t * n2 / n1
    field[pos] = (amp * np.exp(2j * np.pi * n2 * ct * y[pos, None]) * phasor).real
    angles = np.linspace(0, 89, 501)
    rs = abs(coefficients(np.deg2rad(angles), n1, n2, 0)[0]) ** 2
    rp = abs(coefficients(np.deg2rad(angles), n1, n2, 1)[0]) ** 2
    p = panel(
        field / 2, "界面两侧瞬时场 · y = 0 为界面", x, y, "x / λ₀", "y / λ₀", "signed"
    )
    p.paths = [(np.array([x[0], x[-1]]), np.zeros(2), "line")]
    return Result(
        [p],
        Trace(
            angles,
            [("s 偏振", rs), ("p 偏振", rp)],
            "菲涅尔反射率",
            "入射角 / °",
            "R",
            v["angle"],
        ),
        [
            ("反射率 R", f"{abs(r)**2:.3f}"),
            ("透射率 T", f"{1-abs(r)**2:.3f}"),
            ("布儒斯特角", f"{np.rad2deg(np.arctan(n2/n1)):.1f}°"),
        ],
        "s 显示电场，p 显示磁场。黑、灰、白对应入射场振幅的 −2、0、+2 倍。",
    )


def film(v):
    wavelengths = np.linspace(400, 740, 721)
    n = v["n"]
    r01 = (1 - n) / (1 + n)
    r12 = (n - 1.52) / (n + 1.52)

    def reflect(w, d):
        phi = np.exp(4j * np.pi * n * d / w)
        return abs((r01 + r12 * phi) / (1 + r01 * r12 * phi)) ** 2

    thickness = np.linspace(0, 450, 180)
    p = panel(
        reflect(wavelengths[None, :], thickness[:, None]),
        "膜厚–波长反射率图",
        wavelengths,
        thickness,
        "nm",
        "nm",
    )
    p.paths = [(wavelengths[[0, -1]], np.full(2, v["d"]), "line")]
    return Result(
        [p],
        Trace(
            wavelengths,
            [("反射率", reflect(wavelengths, v["d"]))],
            "当前膜厚的反射谱",
            "波长 / nm",
            "R",
            v["w"],
        ),
        [
            ("当前反射率", f"{reflect(v['w'],v['d']):.3f}"),
            ("四分之一波厚", f"{v['w']/(4*n):.1f} nm"),
        ],
    )


EXPERIMENTS = (
    Experiment(
        "interface",
        "折射、反射与倏逝场",
        "教材 §3.3 · 课件三",
        "扫过布儒斯特角和临界角，查看界面上下的场及两种偏振的反射率。",
        "让入射介质的折射率更高。越过临界角以后，第二种介质内的场在哪里？",
        "R = |r|²，T = 1 − R",
        "理想无损、非磁性、半无限介质。入射区 y<0，场图为瞬时剖面，坐标单位为真空波长。",
        (
            Knob("angle", "入射角 θ", "°", 0, 85, 0.1, 42),
            Knob("n1", "入射介质 n₁", "", 1, 2.2, 0.01, 1.5),
            Knob("n2", "透射介质 n₂", "", 1, 2.2, 0.01, 1),
            choice("pol", "入射偏振", ("s 偏振", "p 偏振")),
        ),
        interface,
    ),
    Experiment(
        "film",
        "单层光学薄膜",
        "教材 §3.4 · 课件三",
        "扫描薄膜厚度和折射率，定位反射谱中的减反波长。",
        "怎样同时选择折射率和厚度，让 532 nm 光的反射最小？",
        "r = (r₀₁ + r₁₂ e²ⁱᵝ)/(1 + r₀₁r₁₂ e²ⁱᵝ)",
        "空气正入射，玻璃基底折射率 1.52；各层无损且不计材料色散。",
        (
            wave_knob(),
            Knob("n", "膜折射率 n", "", 1.1, 2.4, 0.01, 1.23),
            Knob("d", "膜厚 d", "nm", 0, 450, 1, 108),
        ),
        film,
    ),
)
