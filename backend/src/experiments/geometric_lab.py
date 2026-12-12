"""Geometrical optics. Lengths are millimetres; public angles are degrees."""

import numpy as np
from scipy.ndimage import gaussian_filter
from scipy.optimize import brentq, minimize_scalar

from ..model import Experiment, Knob, Panel, Result, Trace, choice


class Diagram:
    """Additive antialiased ray raster, shared by the field view and bench texture."""

    def __init__(self, xlim, ylim, shape=(220, 320)):
        self.xlim, self.ylim = xlim, ylim
        self.pixels = np.zeros(shape, dtype=float)

    def points(self, x, y, weight=1):
        ny, nx = self.pixels.shape
        x = (np.asarray(x) - self.xlim[0]) * (nx - 1) / np.ptp(self.xlim)
        y = (np.asarray(y) - self.ylim[0]) * (ny - 1) / np.ptp(self.ylim)
        x, y = np.broadcast_arrays(x, y)
        valid = (x >= 0) & (x < nx - 1) & (y >= 0) & (y < ny - 1)
        x, y = x[valid], y[valid]
        i, j = x.astype(int), y.astype(int)
        for a in (0, 1):
            for b in (0, 1):
                np.add.at(
                    self.pixels,
                    (j + b, i + a),
                    weight * (1 - abs(x - i - a)) * (1 - abs(y - j - b)),
                )

    def line(self, a, b, weight=1, dashed=False):
        a, b = np.asarray(a), np.asarray(b)
        # Clip before sampling, especially for near-afocal conjugates.
        lo, hi = 0.0, 1.0
        for j, limits in enumerate((self.xlim, self.ylim)):
            delta = b[j] - a[j]
            if abs(delta) < 1e-14:
                if not limits[0] <= a[j] <= limits[1]:
                    return
            else:
                u, v = sorted((np.asarray(limits) - a[j]) / delta)
                lo, hi = max(lo, u), min(hi, v)
        if lo > hi:
            return
        length = np.max(
            abs(b - a)
            * (hi - lo)
            * self.pixels.shape[::-1]
            / np.array([np.ptp(self.xlim), np.ptp(self.ylim)])
        )
        t = np.linspace(lo, hi, max(2, int(2 * length) + 1))
        if dashed:
            t = t[np.arange(t.size) // 7 % 2 == 0]
        self.points(*(a[:, None] + (b - a)[:, None] * t), weight)

    def path(self, points, weight=1):
        for a, b in zip(points, points[1:]):
            self.line(a, b, weight)

    def panel(self, title):
        p = np.log1p(gaussian_filter(self.pixels, 0.65))
        return Panel(
            (p / max(1e-12, p.max())).astype("float32"),
            title,
            self.xlim,
            self.ylim,
            "mm",
            "mm",
        )


def mm(x):
    return f"{x:.4f} mm"


def snell_depth(v):
    n, m, h, angle = (v[k] for k in ("n1", "n2", "depth", "angle"))
    critical = np.degrees(np.arcsin(min(1, m / n)))

    def refract(a):
        i = np.radians(a)
        t = np.arcsin(np.clip(n / m * np.sin(i), -1, 1))
        return t, h * m / n * (np.cos(t) / np.cos(i)) ** 3

    x = np.linspace(0, min(85, critical), 220)
    t, dep = refract(x)
    i = np.radians(angle)
    out, depth = refract(angle)
    hit = h * np.tan(i)
    g = Diagram((-0.35 * h, max(1.8 * h, hit + 1.1 * h)), (-1.18 * h, 0.82 * h))
    g.line((g.xlim[0], 0), (g.xlim[1], 0), 1.4)
    for a in np.unique(np.clip(angle + np.linspace(-12, 12, 13), -85, 85)):
        b = h * np.tan(np.radians(a))
        t1, _ = refract(a)
        g.line((0, -h), (b, 0), 0.7)
        if abs(a) > critical:
            g.line((b, 0), (2 * b, -h), 1)
        else:
            d = h * np.array([np.sin(t1), np.cos(t1)])
            g.line((b, 0), (b, 0) + 2 * d)
            g.line((b, 0), (b, 0) - 2 * d, 0.35, True)
    tir = angle > critical
    c, ct = np.cos(i), np.cos(out)
    rs = 1 if tir else ((n * c - m * ct) / (n * c + m * ct)) ** 2
    rp = 1 if tir else ((m * c - n * ct) / (m * c + n * ct)) ** 2
    lateral = hit - h * m / n * np.cos(out) ** 2 * np.sin(out) / np.cos(i) ** 3
    return Result(
        [g.panel("界面折射与反向延长线")],
        Trace(
            x,
            [("折射角 / °", np.degrees(t)), ("斜视深 / mm", dep)],
            "透射支（止于临界角）",
            "入射角 / °",
            "° 或 mm",
            angle,
            "angle",
        ),
        [
            ("折射角", "全反射" if tir else f"{np.degrees(out):.3f}°"),
            ("临界角", f"{critical:.3f}°" if n > m else "无"),
            ("近轴视深", mm(h * m / n)),
            ("斜视视深", "无透射像" if tir else mm(depth)),
            ("焦散横移", "无透射像" if tir else mm(lateral)),
            ("反射率 s / p", f"{rs:.4f} / {rp:.4f}"),
        ],
    )


def fermat_path(v):
    n, m, b, trial = (v[k] for k in ("n1", "n2", "xB", "x_hit"))
    reflection = bool(v["mode"])
    m = n if reflection else m

    def opl(x):
        return n * np.hypot(x + 50, 50) + m * np.hypot(b - x, 50)

    def slope(x):
        return n * (x + 50) / np.hypot(x + 50, 50) - m * (b - x) / np.hypot(b - x, 50)

    best = brentq(slope, -50, b)
    x = np.linspace(-80, 80, 241)
    g = Diagram((-85, max(85, b + 8)), (-62, 62))
    g.line((-85, 0), (b + 90, 0), 0.5)
    for point, power in [(trial, 0.45), (best, 2)]:
        g.path([(-50, 50), (point, 0), (b, 50 if reflection else -50)], power)
    g.line((best, -35), (best, 35), 0.35, True)
    deriv = slope(x)
    tr = Trace(
        x,
        [("光程 / mm", opl(x)), ("归一化导数", deriv / max(abs(deriv)))],
        "光程驻值",
        "折点 / mm",
        "mm 或相对值",
        trial,
        "x_hit",
        [("驻点", best)],
    )
    return Result(
        [g.panel("试探路径与驻值路径")],
        tr,
        [
            ("试探光程", mm(opl(trial))),
            ("极小光程", mm(opl(best))),
            ("精确折点", mm(best)),
            ("试探残差", f"{abs(slope(trial)):.5f}"),
            ("驻点残差", f"{abs(slope(best)):.2e}"),
        ],
    )


def thin_lens(v):
    f = v["f_abs"] * (-1 if v["mode"] else 1)
    s, h, ap = (v[k] for k in ("s", "h", "ap"))
    image = None if s == f else f * s / (s - f)
    width = min(5 * max(s, abs(f)), abs(image or 2 * f))
    y = max(ap, h, min(4 * ap, abs((image or 0) * h / s))) * 1.25
    g = Diagram(
        (
            -1.12 * max(s, abs(f), width if (image or 0) < 0 else 0),
            1.15 * max(width, abs(f)),
        ),
        (-y, y),
    )
    g.line((g.xlim[0], 0), (g.xlim[1], 0), 0.35)
    g.line((0, -ap), (0, ap), 2)

    def arrow(z, height):
        g.line((z, 0), (z, height), 2)
        dz = 0.012 * np.ptp(g.xlim)
        g.path([(z - dz, 0.83 * height), (z, height), (z + dz, 0.83 * height)], 1.6)

    arrow(-s, h)
    for focus in (-f, f):
        g.line((focus, -0.05 * y), (focus, 0.05 * y), 1.7)
    principal = [0, h] + ([] if image is None else [-h * f / (s - f)])
    for p in np.unique(np.r_[np.linspace(-ap, ap, 11), principal]):
        if abs(p) > ap:
            continue
        slope = (p - h) / s - p / f
        end = g.xlim[1]
        w = 1.5 if p in principal else 0.45
        g.path([(-s, h), (0, p), (end, p + slope * end)], w)
        if image is not None and image < 0:
            g.line((0, p), (image, -image * h / s), 0.45, True)
    if image is not None:
        arrow(image, -image * h / s)
    # Show only the connected conjugate branch, never join across the pole.
    x = np.linspace(20, 320, 501)
    x = x[(x < f) if 0 < s < f else (x > f)] if f > 0 else x
    sp = f * x / (x - f)
    m = None if image is None else -image / s
    return Result(
        [g.panel("薄透镜共轭光线图")],
        Trace(
            x,
            [("像距 / mm", sp), ("|m|", abs(sp / x))],
            "高斯共轭（当前分支）",
            "物距 / mm",
            "mm 或倍率",
            s,
            "s",
        ),
        [
            ("像距", "无穷远" if image is None else mm(image)),
            (
                "像性质",
                "出射平行" if m is None else ("实像·倒立" if m < 0 else "虚像·正立"),
            ),
            ("横向放大率", "无有限像" if m is None else f"{m:.4f}"),
            ("轴向导数", "无有限像" if m is None else f"{-m*m:.4f}"),
            ("牛顿积 / f²", "极限为 1" if m is None else f"{(s-f)*(image-f)/f**2:.4f}"),
        ],
    )


def thick_lens(v):
    n, d = v["n"], v["d"]
    c1 = 1 / v["r1"]
    c2 = (-1, 0, 1)[int(v["shape"])] / v["r2_abs"]
    p, q = (n - 1) * c1, (1 - n) * c2

    def matrix(t):
        return 1 - t * p / n, t / n, -p - q + t * p * q / n, 1 - t * q / n

    A, B, C, D = matrix(d)
    power = abs(C) > 1e-12
    f, bfl, ffl, h1, h2 = (
        (-1 / C, -A / C, D / C, (D - 1) / C, (1 - A) / C) if power else (None,) * 5
    )
    ap = min(0.28 * v["r1"], 0.28 * v["r2_abs"], np.sqrt(d / (abs(c1) + abs(c2))))
    extent = max(2 * d, min(400, abs(bfl or 150)))
    g = Diagram((-extent, d + extent), (-1.5 * ap, 1.5 * ap))
    height = np.linspace(-ap, ap, 101)
    for z, c in [(0, c1), (d, c2)]:
        sag = c * height**2 / (1 + np.sqrt(1 - (c * height) ** 2))
        g.path(np.c_[z + sag, height], 0.7)
    for y in np.linspace(-0.9 * ap, 0.9 * ap, 9):
        g.path(
            [(-extent, y), (0, y), (d, A * y), (d + extent, (A + C * extent) * y)], 0.8
        )
    if power:
        for z in (h1, d + h2):
            g.line((z, -ap), (z, ap), 0.8, True)
        for z in (ffl, d + bfl):
            g.line((z, -0.12 * ap), (z, 0.12 * ap), 2)
    x = np.linspace(0, 80, 241)
    a, _, c, _ = matrix(x)
    ok = abs(c) > 1e-10
    if power:
        ok &= c * C > 0
    fmt = lambda z: "无焦" if z is None else mm(z)
    return Result(
        [g.panel("球面轮廓与一阶主面光线")],
        Trace(
            x[ok],
            [("EFL / mm", -1 / c[ok]), ("BFL / mm", -a[ok] / c[ok])],
            "厚度与焦距",
            "中心厚度 / mm",
            "mm",
            d,
            "d",
        ),
        [
            (name, fmt(z))
            for name, z in zip(
                ("有效焦距", "后截距", "前截距", "前主面偏移", "后主面偏移"),
                (f, bfl, ffl, h1, h2),
            )
        ]
        + [("det M", f"{A*D-B*C:.6f}")],
    )


def mirror_caustic(v):
    R = v["R"]
    a = np.radians(v["angle"])
    ap = min(v["ap"], 0.985 * R)
    inc = np.array([-np.cos(a), np.sin(a)])

    def bounce(h):
        normal = np.c_[-np.sqrt(1 - (h / R) ** 2), h / R]
        pos = normal * R + [R, 0]
        return pos, inc - 2 * (normal @ inc)[:, None] * normal

    h = np.linspace(-ap, ap, 401)
    pos, r = bounce(h)
    valid = abs(r[:, 1]) > 1e-8
    axis = pos[valid, 0] - pos[valid, 1] * r[valid, 0] / r[valid, 1]
    # Radius is half the meridional bundle width, measured about its midline.
    forward = r[:, 0] > 0.01
    slope = r[forward, 1] / r[forward, 0]
    intercept = pos[forward, 1] - slope * pos[forward, 0]
    radius = lambda z: np.ptp(intercept + slope * z) / 2
    best = minimize_scalar(radius, bounds=(0, R), method="bounded")
    g = Diagram((-0.08 * R, 1.2 * R), (-R, R))
    g.path(pos, 1)
    ps, rs = bounce(np.linspace(-ap, ap, int(v["rays"])))
    for p, u in zip(ps, rs):
        g.line(p - 1.6 * R * inc, p, 0.25)
        g.line(p, p + 1.8 * R * u, 1.2)
    # Envelope p+t*r: det(p'+t*r',r)=0, with mirror polar parameter.
    phi = np.arcsin(h / R)
    tangent = np.c_[np.sin(phi), np.cos(phi)]
    normal = (pos - [R, 0]) / R
    dr = -2 * ((tangent @ inc)[:, None] * normal + (normal @ inc)[:, None] * tangent)
    cross = lambda u, w: u[:, 0] * w[:, 1] - u[:, 1] * w[:, 0]
    caustic = pos - r * (R * cross(tangent, r) / cross(dr, r))[:, None]
    g.path(caustic, 1.3)
    return Result(
        [g.panel("球面镜反射与焦散包络")],
        Trace(h[valid], [("交轴位置", axis)], "镜面截高与交轴位置", "截高 / mm", "mm"),
        [
            ("近轴焦距", mm(R / 2)),
            ("正边缘交轴", mm(axis[-1])),
            ("边缘纵向偏差", mm(R / 2 - axis[-1])),
            ("最小弥散面（前向束）", mm(best.x)),
            ("半宽", mm(best.fun)),
        ],
    )


def _prism_ray(kind, rot, n, offset):
    tan22 = np.tan(np.pi / 8)
    polygons = (
        ((-45, -10), (45, -10), (25, 10), (-25, 10)),
        (
            (-22, -16),
            (10 - 16 * tan22, -16),
            (10 + 22 * tan22, 22),
            (-5 + 7 / tan22, 22),
            (-22, 15 - 17 * tan22),
        ),
        ((-20, -30), (10, 0), (-20, 30)),
    )
    poly = np.array(polygons[kind])
    a = 0 if kind == 0 else np.radians(rot)
    u = np.array([np.cos(a), np.sin(a)])
    center = np.array([-20.0, (-7 if kind == 2 else 0) + offset])
    p = center - 80 * u
    path = [p]
    inside = False
    margins = []
    coated = {1, 3} if kind == 1 else set()
    cross = lambda x, y: x[..., 0] * y[..., 1] - x[..., 1] * y[..., 0]
    edge = np.roll(poly, -1, axis=0) - poly
    for _ in range(10):
        den = cross(u, edge)
        ok = abs(den) > 1e-10
        t = np.full(len(poly), np.inf)
        side = np.zeros(len(poly))
        t[ok] = cross(poly - p, edge)[ok] / den[ok]
        side[ok] = cross(poly - p, u)[ok] / den[ok]
        t[(t < 1e-7) | (side < 0) | (side > 1)] = np.inf
        face = int(np.argmin(t))
        if not np.isfinite(t[face]):
            break
        p = p + t[face] * u
        path.append(p)
        normal = np.array([-edge[face, 1], edge[face, 0]]) / np.linalg.norm(edge[face])
        normal *= -1 if normal @ u > 0 else 1
        ci = np.clip(-normal @ u, 0, 1)
        eta = n if inside else 1 / n
        rad = 1 - eta**2 * (1 - ci**2)
        if inside and (rad < 0 or face in coated):
            margins.append(np.degrees(np.arccos(ci) - np.arcsin(1 / n)))
            u = u + 2 * ci * normal
        else:
            u = eta * u + (eta * ci - np.sqrt(max(0, rad))) * normal
            inside = not inside
            if not inside:
                break
    path.append(p + 65 * u)
    initial = np.array([np.cos(a), np.sin(a)])
    dev = np.degrees(np.arctan2(abs(cross(initial, u)), initial @ u))
    return poly, path, dev, margins


def tir_prisms(v):
    kind = int(v["prism"])
    rot, n, off = v["rot"], v["n"], v["offset"]
    g = Diagram((-75, 75), (-55, 55))
    poly, p, dev, margins = _prism_ray(kind, rot, n, off)
    g.path(np.vstack([poly, poly[0]]), 1.5)
    for h in np.linspace(-3, 3, 7):
        g.path(_prism_ray(kind, rot, n, off + h)[1], 0.8)
    # Dove roll: rotate the transverse reflection operator, not the incidence angle.
    theta = np.radians(rot if not kind else 0)
    rot2 = np.array([[np.cos(theta), -np.sin(theta)], [np.sin(theta), np.cos(theta)]])
    transform = rot2 @ np.diag([1, (-1) ** len(margins)]) @ rot2.T
    for pos, M in [((-52, 36), np.eye(2)), ((52, 36), transform)]:
        for stroke in [[(-3, -6), (-3, 6), (4, 6)], [(-3, 1), (2, 1)]]:
            g.path(np.array(stroke) @ M.T + pos, 2)
    x = np.linspace(-45, 45, 181)
    curve = 2 * x if not kind else np.array([_prism_ray(kind, b, n, off)[2] for b in x])
    design = len(margins) == (1 if not kind else 2)
    return Result(
        [g.panel("棱镜实迹与横截面 F 标记")],
        Trace(
            x,
            [("像转角" if not kind else "实际偏向角", curve)],
            "有限棱镜的角响应",
            "转角 / °",
            "角度 / °",
            rot,
            "rot",
        ),
        [
            ("总偏向角", f"{dev:.3f}°"),
            ("相对零滚转的像转角", f"{2*rot if not kind and design else 0:.3f}°"),
            ("内反射次数", str(len(margins))),
            ("最小全反射余量", f"{min(margins):.3f}°" if margins else "无内反射"),
            ("相对传播坐标的手性", "镜像" if len(margins) % 2 else "正手"),
            ("设计光路", "通过" if design else "偏离设计面序"),
        ],
    )


K = Knob


def _exp(fn, title, group, description, equation, assumption, *knobs):
    return Experiment(
        fn.__name__,
        title,
        group,
        description,
        "改变控制量，" + description + "如何变化？",
        equation,
        assumption,
        knobs,
        fn,
    )


BASIC, ABERR, SYSTEM = "基本定律与成像", "经典像差", "光学系统与光阑"


def _experiments():
    return (
        _exp(
            snell_depth,
            "斯涅耳折射与视深",
            BASIC,
            "虚像焦散的位置",
            r"n_1\sin i=n_2\sin t",
            "均匀透明介质，平面界面",
            K("n1", "入射侧折射率", "", 1, 2, 0.001, 1.333),
            K("n2", "出射侧折射率", "", 1, 2, 0.001, 1),
            K("angle", "入射角", "°", 0, 85, 0.1, 30),
            K("depth", "实际水深", "mm", 10, 200, 1, 100),
        ),
        _exp(
            fermat_path,
            "费马原理与最短光程",
            BASIC,
            "路径的光程",
            r"dL/dx=0",
            "平面分界，两端点固定",
            K("n1", "上层折射率", "", 1, 2, 0.01, 1),
            K("n2", "下层折射率", "", 1, 2.5, 0.01, 1.5),
            K("x_hit", "试探折点", "mm", -80, 80, 1, 15),
            K("xB", "终点位置", "mm", 20, 120, 1, 70),
            choice("mode", "路径", ("折射最小光程", "反射等角验证")),
        ),
        _exp(
            thin_lens,
            "薄透镜高斯成像与牛顿公式",
            BASIC,
            "共轭像的位置",
            r"1/s+1/s\prime=1/f",
            "理想近轴薄透镜",
            choice("mode", "透镜", ("凸透镜 (+f)", "凹透镜 (−f)")),
            K("f_abs", "焦距绝对值", "mm", 25, 200, 1, 80),
            K("s", "物距", "mm", 20, 320, 1, 140),
            K("h", "物高", "mm", 5, 40, 1, 20),
            K("ap", "半口径", "mm", 10, 50, 1, 30),
        ),
        _exp(
            thick_lens,
            "厚透镜主面与 ABCD 矩阵",
            BASIC,
            "焦距与主面",
            r"f=-1/C",
            "近轴约化角坐标；平凸取后表面为平面",
            K("r1", "前表面半径", "mm", 30, 300, 1, 80),
            K("r2_abs", "后表面半径绝对值", "mm", 30, 300, 1, 100),
            choice("shape", "镜型", ("双凸", "平凸", "正弯月")),
            K("d", "中心厚度", "mm", 2, 80, 1, 25),
            K("n", "玻璃折射率", "", 1.3, 2, 0.01, 1.52),
        ),
        _exp(
            mirror_caustic,
            "球面镜成像与焦散面",
            BASIC,
            "反射光线的包络",
            r"\mathbf{r}=\mathbf{d}-2(\mathbf{d}\cdot\mathbf{n})\mathbf{n}",
            "截高以镜面为准；弥散半宽取前向子午截面",
            K("R", "曲率半径", "mm", 60, 200, 1, 120),
            K("ap", "入射束半宽", "mm", 10, 110, 1, 85),
            K("angle", "离轴倾角", "°", -25, 25, 0.1, 0),
            K("rays", "显示光线数", "", 9, 41, 1, 25),
        ),
        _exp(
            spherical_aberration,
            "球差与非球面最小弥散斑",
            ABERR,
            "有效瞳区内的球差",
            r"z=cr^2/(1+\sqrt{1-(1+k)c^2r^2})",
            "单色平行入射；剔除无实交点、透镜边缘之外及全反射光线",
            K("n", "玻璃折射率", "", 1.45, 1.90, 0.001, 1.517),
            K("f", "近轴焦距", "mm", 50, 200, 1, 100),
            K("ap", "入瞳半口径", "mm", 5, 45, 1, 28),
            K("conic", "圆锥常数", "", -2.5, 1, 0.01, 0),
            choice(
                "orient", "镜面朝向", ("平凸·凸面迎光", "平凸·平面迎光", "双凸对称")
            ),
        ),
        _exp(
            coma_astigmatism,
            "轴外像差：彗差与像散",
            ABERR,
            "点列形状",
            r"\sigma_x^2=\langle(x-\bar{x})^2\rangle",
            "有限入瞳；最佳子午、弧矢面按各自 RMS 极小定义",
            K("field", "视场角", "°", 0, 22, 0.1, 12),
            K("ap", "入瞳半口径", "mm", 5, 30, 1, 18),
            K("defocus", "像面离焦", "mm", -12, 12, 0.1, 0),
            K("n", "玻璃折射率", "", 1.45, 1.90, 0.01, 1.52),
        ),
        _exp(
            field_distortion,
            "场曲与桶形/枕形畸变",
            ABERR,
            "主光线像高",
            r"D=y/(f\tan\theta)-1",
            "厚球面镜追迹；场曲同时给出指定薄镜参考",
            K("stop_z", "光阑位置", "mm", -60, 60, 1, -25),
            K("f", "焦距", "mm", 60, 180, 1, 100),
            K("n", "玻璃折射率", "", 1.45, 1.85, 0.01, 1.52),
            K("max_field", "最大视场角", "°", 5, 30, 0.1, 22),
        ),
        _exp(
            stops_pupils,
            "孔径光阑、入瞳与渐晕",
            SYSTEM,
            "有效瞳面积",
            r"N=f/D_{EP}",
            "薄透镜；均匀圆瞳，以轴上通量归一化",
            K("stop_z", "光阑位置", "mm", 30, 190, 1, 130),
            K("stop_r", "光阑半径", "mm", 4, 30, 1, 14),
            K("lens_r", "透镜半口径", "mm", 15, 40, 1, 28),
            K("field", "视场角", "°", 0, 24, 0.1, 14),
        ),
        _exp(
            grin_mirage,
            "渐变折射率与海市蜃楼",
            SYSTEM,
            "连续介质中的弯曲轨迹",
            r"y^{\prime\prime}=(1+y^{\prime 2})\partial_y\ln n",
            "分层介质；大气模式以 14 mm 为入射参考高度，地面吸收",
            choice("mode", "介质", ("自聚焦 GRIN 棒透镜", "沙漠下蜃景", "海面上蜃景")),
            K("grad", "梯度强度", "", 0.2, 2, 0.01, 1),
            K("y0", "入射相对高度", "mm", -12, 12, 0.1, 6),
            K("angle", "入射倾角", "°", -18, 18, 0.1, 0),
        ),
        _exp(
            tir_prisms,
            "全反射折转棱镜组",
            SYSTEM,
            "有限口径棱镜的出射方向",
            r"\theta_c=\arcsin(1/n)",
            "道威棱镜绕光轴滚转；其余改变入射方向。五角棱镜两折转面镀反射膜。",
            choice(
                "prism",
                "棱镜",
                ("道威棱镜 (像旋转 2θ)", "五角棱镜 (恒定 90°)", "普罗棱镜 (180° 回射)"),
            ),
            K("rot", "棱镜转动或入射偏角", "°", -45, 45, 0.1, 15),
            K("n", "玻璃折射率", "", 1.45, 1.90, 0.01, 1.52),
            K("offset", "光束偏心", "mm", -12, 12, 0.1, 0),
        ),
    )


def _surface(origin, direction, vertex, c, k, eta):
    """Intersect the vertex sheet of c(r²+(1+k)z²)-2z=0, then refract."""
    o = origin - [0, 0, vertex]
    metric = np.array([1, 1, 1 + k])
    u = direction
    A = c * np.sum(u * u * metric, axis=1)
    B = 2 * (c * np.sum(o * u * metric, axis=1) - u[:, 2])
    C = c * np.sum(o * o * metric, axis=1) - 2 * o[:, 2]
    disc = B * B - 4 * A * C
    with np.errstate(invalid="ignore", divide="ignore"):
        t = -2 * C / (B - np.sqrt(disc))
        p = o + t[:, None] * u
        normal = c * p * metric - [0, 0, 1]
        normal /= np.linalg.norm(normal, axis=1)[:, None]
        ci = -np.sum(normal * u, axis=1)
        rad = 1 - eta**2 * (1 - ci**2)
        out = eta * u + (eta * ci - np.sqrt(rad))[:, None] * normal
    return p + [0, 0, vertex], out


def _lens(x, y, field, n, c1, c2, d, k=0):
    x, y, a = np.broadcast_arrays(x, y, np.radians(field))
    a = a.ravel()
    u = np.c_[np.sin(a), np.zeros_like(a), np.cos(a)]
    o = np.c_[x.ravel(), y.ravel(), np.zeros_like(a)]
    p, u = _surface(o, u, 0, c1, k, 1 / n)
    q, w = _surface(p, u, d, c2, k, n)
    valid = (q[:, 2] >= p[:, 2]) & (w[:, 2] > 0)
    w[~valid] = np.nan
    return q, w


def _symmetric(n, f, d):
    # Small-curvature root of the thick lensmaker equation.
    c = 1 / ((n - 1) * f * (1 + np.sqrt(1 - d / (n * f))))
    return c, -c, d + (1 - d * (n - 1) * c / n) * f


def _spot(x, y, title):
    scale = max(np.max(abs(x)), np.max(abs(y)), 1e-8) * 1.12
    g = Diagram((-scale, scale), (-scale, scale), (240, 240))
    g.points(x, y, 6)
    p = g.panel(title)
    p.equal = True
    return p


def spherical_aberration(v):
    n, f, ap, k, orient = (v[key] for key in ("n", "f", "ap", "conic", "orient"))
    d = 0.28 * f
    c1, c2, zf = _symmetric(n, f, d)
    if orient != 2:
        c1, c2 = (1 / ((n - 1) * f), 0) if not orient else (0, -1 / ((n - 1) * f))
        zf = d + f * (1 - d * (n - 1) * c1 / n)
    h = np.linspace(ap / 160, ap, 160)
    q, w = _lens(h, 0, 0, n, c1, c2, d, k)
    ok = np.isfinite(w).all(axis=1)
    q, w, h = q[ok], w[ok], h[ok]
    m = w[:, 0] / w[:, 2]
    b = q[:, 0] - q[:, 2] * m
    focus = -b / m
    transverse = b + zf * m
    # Area weight for equal-width annuli of a uniformly filled circular pupil.
    best = -np.sum(h * b * m) / np.sum(h * m * m)
    r = b + best * m
    rms = np.sqrt(np.average(r * r, weights=h))
    span = max(0.04 * f, max(abs(focus - zf)) * 1.2)
    zlim = (zf - span, zf + span * 0.4)
    radius = max(0.0001, np.max(abs(b + m * zlim[0])), np.max(abs(b + m * zlim[1])))
    g = Diagram(zlim, (-radius, radius))
    g.line((best, -radius), (best, radius), 0.8, True)
    for i in np.linspace(0, len(h) - 1, 17).astype(int):
        for sign in (-1, 1):
            g.line(
                (zlim[0], sign * (b[i] + m[i] * zlim[0])),
                (zlim[1], sign * (b[i] + m[i] * zlim[1])),
                0.65,
            )
    theta = np.arange(144) * 2 * np.pi / 144
    spot = _spot(
        (r[:, None] * np.cos(theta)).ravel(),
        (r[:, None] * np.sin(theta)).ravel(),
        "最佳均方根像面 · 旋转对称点列",
    )
    return Result(
        [g.panel("焦区子午光线与最佳像面"), spot],
        Trace(
            h,
            [("纵向焦移", focus - zf), ("横向像差", transverse)],
            "孔径像差",
            "入瞳半径 / mm",
            "mm",
        ),
        [
            ("有效边缘 LSA", mm(focus[-1] - zf)),
            ("最佳 RMS 面半径", mm(max(abs(r)))),
            ("RMS 斑半径", mm(rms)),
            ("圆锥常数", f"{k:.3f}"),
            ("有效追迹半径", mm(h[-1])),
            ("最佳焦面", mm(best)),
        ],
    )


def coma_astigmatism(v):
    n, ap = v["n"], v["ap"]
    d = 14.0
    c1, c2, zf = _symmetric(n, 100, d)
    x, y = np.meshgrid(*[np.linspace(-ap, ap, 31)] * 2)
    mask = x * x + y * y <= ap * ap
    q, w = _lens(x[mask], y[mask], v["field"], n, c1, c2, d)
    ok = np.isfinite(w).all(axis=1)
    q, w = q[ok], w[ok]
    m = w[:, :2] / w[:, 2, None]
    b = q[:, :2] + (zf - q[:, 2, None]) * m
    cen = b.mean(axis=0)
    mean_m = m.mean(axis=0)
    b -= cen
    m -= mean_m
    best = -np.mean(b * m, axis=0) / np.mean(m * m, axis=0)
    dz = v["defocus"]
    dots = b + dz * m
    x = np.linspace(min(-12, *best), max(12, *best), 181)
    widths = np.sqrt(np.mean((b + x[:, None, None] * m) ** 2, axis=1))
    chief, u = _lens(0, 0, v["field"], n, c1, c2, d)
    ref = chief[0, 0] + (zf + dz - chief[0, 2]) * u[0, 0] / u[0, 2]
    return Result(
        [_spot(*dots.T, "以重心为原点的偏轴点列图")],
        Trace(
            x,
            [("子午 RMS", widths[:, 0]), ("弧矢 RMS", widths[:, 1])],
            "点列宽度与离焦",
            "离焦 / mm",
            "mm",
            dz,
            "defocus",
        ),
        [
            ("子午焦移", mm(best[0])),
            ("弧矢焦移", mm(best[1])),
            ("像散差", mm(abs(np.diff(best)[0]))),
            ("RMS 斑半径", mm(np.linalg.norm(dots) / np.sqrt(len(dots)))),
            ("重心相对主光线", mm(cen[0] + dz * mean_m[0] - ref)),
        ],
    )


def field_distortion(v):
    n, f, z = v["n"], v["f"], v["stop_z"]
    d = 0.12 * f
    c1, c2, zf = _symmetric(n, f, d)
    angle = np.linspace(0, v["max_field"], 161)
    tan = np.tan(np.radians(angle))
    entrance = -z * tan

    def project(h):
        q, u = _lens(h, 0, angle, n, c1, c2, d)
        m = u[:, 0] / u[:, 2]
        if z >= d:
            at_stop = q[:, 0] + (z - q[:, 2]) * m
        elif z > 0:
            inc = np.c_[np.sin(np.radians(angle)), 0 * tan, np.cos(np.radians(angle))]
            p, w = _surface(np.c_[h, 0 * tan, 0 * tan], inc, 0, c1, 0, 1 / n)
            at_stop = p[:, 0] + (z - p[:, 2]) * w[:, 0] / w[:, 2]
        else:
            at_stop = h + z * tan
        return at_stop, q[:, 0] + (zf - q[:, 2]) * m

    if z > 0:
        for _ in range(18):
            err, _ = project(entrance)
            inc, _ = project(entrance + 0.0001)
            with np.errstate(invalid="ignore", divide="ignore"):
                entrance -= np.clip(err * 0.0001 / (inc - err), -2, 2)
    err, h = project(entrance)
    good = np.logical_and.accumulate(np.isfinite(h) & (abs(err) < 1e-5))
    angle, tan, h = angle[good], tan[good], h[good]
    ideal = f * tan
    distortion = np.zeros_like(h)
    distortion[1:] = 100 * (h[1:] / ideal[1:] - 1)
    rp = -n * f
    sag = -(ideal**2) / (abs(rp) + np.sqrt(rp * rp - ideal**2))
    extent = max(ideal[-1], h[-1], 1e-6) * 1.08
    g = Diagram((-extent, extent), (-extent, extent), (240, 240))
    half = ideal[-1] / np.sqrt(2)
    line = np.linspace(-half, half, 61)
    for a in np.linspace(-half, half, 11):
        r = np.hypot(line, a)
        scale = 1 + np.interp(r, ideal, distortion) / 100
        for pts in (np.c_[line, 0 * line + a], np.c_[0 * line + a, line]):
            g.line(pts[0], pts[-1], 0.32, True)
            g.path(pts * scale[:, None], 1.1)
    i = np.argmax(abs(distortion))
    val = distortion[i]
    return Result(
        [g.panel("理想虚线网格与主光线像")],
        Trace(
            angle,
            [("畸变 / %", distortion), ("场曲矢高 / mm", sag)],
            "可达视场内的畸变与场曲",
            "视场角 / °",
            "% 或 mm",
        ),
        [
            ("最大相对畸变", f"{val:.3f}%"),
            (
                "畸变类型",
                "近零" if abs(val) < 0.05 else ("枕形" if val > 0 else "桶形"),
            ),
            ("匹兹瓦尔半径（薄镜参考）", mm(rp)),
            ("边缘场曲矢高", mm(sag[-1])),
            ("有效边缘视场", f"{angle[-1]:.3f}°"),
        ],
    )


def stops_pupils(v):
    z, a, r, field = (v[k] for k in ("stop_z", "stop_r", "lens_r", "field"))
    f = 80.0
    t = z - 100
    factor = 1 - max(t, 0) / f
    # Project iris acceptance back onto lens plane: two displaced circles.
    iris_ep = a / abs(factor) if abs(factor) > 1e-12 else np.inf
    iris_limits = iris_ep < r
    ep = min(r, iris_ep)
    ep_z = 100 + (t / factor if t > 0 else t) if iris_limits else 100
    xp = a if iris_limits else r
    xp_z = z if iris_limits else 100
    if iris_limits and t < 0:
        xp = a / abs(1 + t / f)
        xp_z = 100 + t / (1 + t / f)
    angles = np.linspace(0, 24, 181)

    def throughput(theta):
        shift = abs(t) * np.tan(np.radians(theta))
        R = r * abs(factor)
        small = min(R, a)
        if R < 1e-12:
            return (shift <= a).astype(float)
        out = np.zeros_like(shift)
        out[shift <= abs(R - a)] = 1
        both = (shift > abs(R - a)) & (shift < R + a)
        b = shift[both]
        if len(b):
            c = np.clip((b * b + R * R - a * a) / (2 * b * R), -1, 1)
            e = np.clip((b * b + a * a - R * R) / (2 * b * a), -1, 1)
            out[both] = (
                R * R * np.arccos(c) + a * a * np.arccos(e) - b * R * np.sqrt(1 - c * c)
            ) / (np.pi * small**2)
        return np.clip(out, 0, 1)

    eta = throughput(angles)
    g = Diagram(
        (min(0, ep_z - 5, xp_z - 5), max(210, ep_z + 5, xp_z + 5)), (-2 * r, 2 * r)
    )
    g.line((100, -r), (100, r), 1.6)
    for sign in (-1, 1):
        g.line((z, sign * a), (z, sign * 2 * r), 2)
    for zz, rr in [(ep_z, ep), (xp_z, xp)]:
        g.line((zz, -rr), (zz, rr), 0.45, True)
    for ang in (0, field):
        m = np.tan(np.radians(ang))
        for y in np.linspace(-r, r, 15):
            start = (0, y - 100 * m)
            after = m - y / f
            hit = factor * y + t * m
            end = (210, y + 110 * after)
            clipped = abs(hit) > a
            power = 0.25 if clipped else 0.85
            if t < 0 and clipped:
                g.line(start, (z, hit), power)
                continue
            g.path([start, (100, y), (z, hit) if clipped else end], power)
    fn = f / (2 * ep)
    fraction = throughput(np.array([field]))[0]
    return Result(
        [g.panel("轴上与斜束的通光截面")],
        Trace(
            angles,
            [("未遮挡比例", eta), ("相对照度", eta * np.cos(np.radians(angles)) ** 4)],
            "瞳重叠与相对照度",
            "视场角 / °",
            "相对值",
            field,
            "field",
        ),
        [
            ("轴上孔径光阑", "可变光阑" if iris_limits else "透镜边框"),
            ("入瞳位置 / 直径", f"{ep_z:.3f} / {2*ep:.3f} mm"),
            ("出瞳位置 / 直径", f"{xp_z:.3f} / {2*xp:.3f} mm"),
            ("F 数", f"{fn:.4f}"),
            ("像方 NA", f"{np.sin(np.arctan(ep/f)):.5f}"),
            ("渐晕通过率", f"{100*fraction:.2f}%"),
        ],
    )


def grin_mirage(v):
    mode = int(v["mode"])
    grad = v["grad"]
    g = 0.035 * grad
    H = 12.0
    delta = 0.0003 * grad
    n0 = 1.52 if not mode else 1.0003

    def index(y):
        if not mode:
            return n0 / np.cosh(g * y), -g * np.tanh(g * y)
        term = (-1 if mode == 1 else 1) * delta * np.exp(-np.maximum(y, 0) / H)
        n = n0 + term
        return n, -term / (H * n)

    length = 2 * np.pi / g if not mode else 1300.0
    z = np.linspace(0, length, 401)
    dz = z[1]
    y = v["y0"] + (0 if not mode else 14)
    state = np.array(
        [y + np.linspace(-2, 2, 9), np.full(9, np.tan(np.radians(v["angle"])))]
    )

    def rhs(s):
        return np.array([s[1], (1 + s[1] ** 2) * index(s[0])[1]])

    track = [state.copy()]
    active = np.ones(9, bool)
    last = np.full(9, len(z) - 1)
    for i in range(1, len(z)):
        a = rhs(state)
        b = rhs(state + dz * a / 2)
        c = rhs(state + dz * b / 2)
        e = rhs(state + dz * c)
        nxt = state + dz * (a + 2 * b + 2 * c + e) / 6
        if mode:
            ground = active & (nxt[0] < 0)
            last[ground] = i
            nxt[0, ground] = 0
            active[ground] = False
        state = np.where((active | (last == i))[None, :], nxt, state)
        track.append(state.copy())
    track = np.array(track)
    y = track[:, 0]
    lo, hi = y.min() - 2, y.max() + 2
    pic = Diagram((0, length), (lo, hi))
    bg = index(np.linspace(lo, hi, 220))[0]
    pic.pixels += 0.45 * ((bg - bg.min()) / max(np.ptp(bg), 1e-15))[:, None]
    for j in range(9):
        end = last[j] + 1
        pic.path(np.c_[z[:end:2], y[:end:2, j]], 1.5 if j == 4 else 0.5)
    end = last[4] + 1
    yc = y[:end, 4]
    n = index(yc)[0]
    return Result(
        [pic.panel("折射率分层与 RK4 光线")],
        Trace(
            z[:end],
            [("高度 / mm", yc), ("局部折射率", n)],
            "中央光线沿程记录",
            "传播距离 / mm",
            "mm 或折射率",
        ),
        [
            (
                "节距" if not mode else "最低离地高度",
                mm(length if not mode else min(yc)),
            ),
            ("终点高度", mm(yc[-1])),
            ("终点倾角", f"{np.degrees(np.arctan(track[end-1,1,4])):.4f}°"),
            ("参考折射率", f"{n0:.6f}"),
            ("终止条件", "地面" if end < len(z) else "观察面"),
        ],
    )


EXPERIMENTS = _experiments()
