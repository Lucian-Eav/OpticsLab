"""Unregistered Pack-1A bench layouts. Screens use the actual solver raster."""

import numpy as np

from ..experiments.geometric_lab import _prism_ray


def interface(s, v, result):
    n = v["n1"] / v["n2"]
    a = np.radians(v["angle"])
    st = n * np.sin(a)
    start = (-2 * np.cos(a), -2 * np.sin(a), 1.25)
    end = (
        (-2 * np.cos(a), 2 * np.sin(a), 1.25)
        if st > 1
        else (2 * np.sqrt(1 - st * st), 2 * st, 1.25)
    )
    s.part("source", start, "水中点源")
    s.part("sample", 0, "平界面")
    s.beam(start, 0)
    s.beam(0, end)
    s.screen(3, result.panels[0], "视深剖面")
    return "虚线为出射光反向延长线，深度自界面量起。"


def fermat(s, v, result):
    a = (-2, -1, 1.25)
    b = (v["xB"] / 42, -1 if v["mode"] else 1, 1.25)
    hit = (v["x_hit"] / 42, 0, 1.25)
    s.part("source", a, "端点 A")
    s.part("sample", 0, "分界面")
    s.detector(b, 1, "端点 B")
    s.path([a, hit, b], power=0.35)
    best = (result.trace.marks[0][1] / 42, 0, 1.25)
    s.path([a, best, b], power=1)
    s.screen(3.5, result.panels[0], "光程比较")
    return "亮线通过驻值折点。"


def _imaging(kind):
    names = {
        "thin_lens": "薄透镜",
        "thick_lens": "厚透镜",
        "spherical_aberration": "待测非球面",
        "coma_astigmatism": "轴外成像透镜",
        "field_distortion": "畸变测量透镜",
        "stops_pupils": "成像透镜",
    }

    def scene(s, v, result):
        source = (-3, -0.04 * v.get("field", 0), 1.25)
        end = 2.6 + 0.035 * v.get("defocus", 0)
        s.part(
            "source", source, "网格物面" if kind == "field_distortion" else "物方光源"
        )
        s.part("lens", 0, names[kind], radius=0.65)
        if "stop_z" in v:
            z = v["stop_z"] - (100 if kind == "stops_pupils" else 0)
            s.part("aperture", z / 55, "可移光阑")
        for h in (-0.43, 0, 0.43):
            rim = (0, h, 1.25)
            s.beam(source, rim, 0.55)
            s.beam(rim, end, 0.55)
        s.screen(end, result.panels[0], result.panels[0].name)
        return names[kind] + "：屏面显示当前参数的计算结果；台架距离为示意。"

    return scene


def mirror(s, v, result):
    s.part("laser", -2.9, "准直光源")
    s.part("mirror", 1.5, "球面反射镜")
    for h in np.linspace(-0.6, 0.6, 7):
        s.path([(-2.8, h, 1.25), (1.5, h, 1.25), (-1, -0.8 * h, 1.25)], power=0.6)
    s.screen((1.8, 1.4, 1.25), result.panels[0], "反射焦散剖面")
    return "光线从球面镜折返，屏上显示反射线族的包络。"


def grin(s, v, result):
    s.part("source", -3, "入射狭束")
    s.part("sample", 0, ("GRIN 棒", "热地层", "冷海面")[int(v["mode"])])
    x = result.trace.x
    y = result.trace.curves[0][1]
    z = 1.25 + 0.65 * y / max(12, max(abs(y)))
    s.path(np.c_[-2.8 + 5.4 * x / max(x[-1], 1), 0 * x, z])
    s.screen(2.8, result.panels[0], "分层介质光路")
    return "台架中央光线取自沿程积分结果。"


def prism(s, v, result):
    poly, points, _, _ = _prism_ray(int(v["prism"]), v["rot"], v["n"], v["offset"])
    xy = np.array(points) / 35
    s.part("prism", 0, ("道威棱镜", "五角棱镜", "普罗棱镜")[int(v["prism"])])
    s.part("laser", (*xy[0], 1.25), "入射束")
    outline = np.vstack([poly, poly[0]]) / 35
    s.path(np.c_[outline, np.full(len(outline), 1.25)], "#8597ab")
    s.path(np.c_[xy, np.full(len(xy), 1.25)])
    s.screen(3.1, result.panels[0], "光路与像向")
    return "亮线按实际相交的棱面折射或反射。"


SCENES = {
    key: _imaging(key)
    for key in (
        "thin_lens",
        "thick_lens",
        "spherical_aberration",
        "coma_astigmatism",
        "field_distortion",
        "stops_pupils",
    )
}
SCENES.update(
    snell_depth=interface,
    fermat_path=fermat,
    mirror_caustic=mirror,
    grin_mirage=grin,
    tir_prisms=prism,
)
