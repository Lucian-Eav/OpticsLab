"""Reflection metrology benches. Source, specimen, reference and receiver share optical paths."""

import numpy as np

from ..experiments.surface_workshop import RADII_MM, WIRES_UM


def _handle(s, key, point, scale):
    s.scene.setdefault("handles", []).append((key, tuple(point), tuple(scale)))


def _marker(s, key, point, label, scale):
    s.part("marker", point, label, radius=.058, tone="#eeeeee")
    _handle(s, key, point, scale)


def wedge(s, v, result):
    z = 1.30
    splitter = (-.55, 0, z)
    source = (-.55, -2.04, z)
    s.part("laser", source, "单色光源", yaw=90)
    s.beam(source, splitter, radius=.044)
    s.part("splitter", splitter, "分光板", yaw=135, width=.89, height=.82)

    contact, right = -.98, .43 + .012 * v["length"]
    front = 1.37
    ray_end = (front, 0, z)
    s.beam(splitter, ray_end, .52, radius=.05)
    mode = int(v["mode"])
    if mode < 2:
        # The plates are upright. The magnified air gap opens along table y.
        angle = WIRES_UM[int(v["sample"])] / v["length"] * .27
        depth = angle * (right - contact)
        s.part("sample", (front + .10, (contact+right)/2, z), "检验平板",
               length=.15, width=right-contact, height=.96)
        outline = np.array([[front+.025, contact], [front+.025-depth, right],
                            [front-.055-depth, right], [front-.055, contact]])
        centre = outline.mean(axis=0)
        s.part("prism", (*centre, z), "上玻璃板", height=.96,
               polygon=[tuple(p - centre) for p in outline])
        wire = (front+.025-depth/2, right, z)
        s.path([(wire[0], right, z-.51), (wire[0], right, z+.51)], "#e1e1e1", width=3.6)
        _marker(s, "length", (wire[0], right, z+.50), "细丝支点", (0, .012, 0))
        if mode == 1:
            lateral = np.linspace(-.64, .64, 65)
            height_scale = .00045
            curve = front + .025 - v["bump"] * height_scale * np.exp(-.5 * (lateral / .20)**2)
            s.path(np.column_stack((curve, lateral, np.full_like(lateral, z))), "#f5f5f5", width=1.8)
            _marker(s, "bump", (curve[len(curve)//2], 0, z), "面形中心", (-height_scale, 0, 0))
    else:
        s.part("sample", (front+.10, 0, z), "平玻璃板", length=.12, width=1.52, height=1.34)
        # Meridians of the convex face, with one flat rear face.
        radius = .59
        angles = np.linspace(0, 2*np.pi, 81)
        edge = front + .04 - .24 * 760 / RADII_MM[int(v["sample"])]
        back = edge - .15
        for x in (back, edge):
            s.path(np.column_stack((np.full_like(angles, x), radius*np.cos(angles),
                                    z+radius*np.sin(angles))), "#ccdbdf", width=1.6)
        t = np.linspace(-1, 1, 65)
        for angle in np.linspace(0, np.pi, 8, endpoint=False):
            s.path(np.column_stack((front+.04 - (front+.04-edge)*t**2,
                                    radius*t*np.cos(angle), z+radius*t*np.sin(angle))),
                   "#d2e2e7", width=1.2)
        s.part("marker", (back, 0, z+.55), "平凸透镜", radius=.042, tone="#d5dfe0")
    s.beam(ray_end, splitter, .45, radius=.044)
    receiver = (-2.68, 0, z)
    s.part("lens", (-1.46, 0, z), "读数显微物镜", radius=.32)
    s.beam(splitter, receiver, .26, radius=.064)
    width = 1.66
    s.screen(receiver, result.panels[0], "标定像面", yaw=180, width=width, height=width*5.5/9)
    for key, sign in (("a", 1), ("b", -1)):
        y = v[key] * width / 9
        tip = (receiver[0]+.045, y, z+sign*.50)
        s.path([tip, (tip[0], y, z+sign*.20)], "#dedede", width=1.4)
        _marker(s, key, tip, "游标 " + key.upper(), (0, width/9, 0))
    return ("同轴反射显微镜 · 在标定像面拖动 A、B 测量直径" if mode == 2 else
            "空气隙厚度放大显示 · 拖动细丝改变接触棱至支点的距离，拖动像面游标测量条纹")


def _tilt_plate(s, x, z, sign, label):
    # Forty-five-degree folding optic in the vertical x-z plane.
    outline = [(x+u, w, z+sign*u) for u, w in
               ((-.22,-.34), (.22,-.34), (.22,.34), (-.22,.34), (-.22,-.34))]
    s.path(outline, "#c7d9dd", width=2.3)
    s.part("marker", outline[2], label, radius=.044, tone="#cecece")


def whitescan(s, v, result):
    x = -.18
    lower = .76 - .044 * v["z"]
    top = 2.20
    s.part("source", (-2.65, 0, top), "白光照明")
    s.part("lens", (-1.64, 0, top), "准直镜", radius=.29)
    s.beam((-2.65, 0, top), (x, 0, top), radius=.052)
    _tilt_plate(s, x, top, -1, "照明分光镜")
    # Hollow wire rings leave the coaxial reference mirror and separator visible.
    angles = np.linspace(0, 2*np.pi, 65)
    for height, radius in ((1.91,.41), (1.81,.38), (1.69,.34)):
        s.path(np.column_stack((x+radius*np.cos(angles), radius*np.sin(angles),
                                np.full_like(angles, height))), "#c3d5db", width=2)
    s.part("marker", (x, .38, 1.81), "Mirau 物镜", radius=.044, tone="#d1dbdd")
    s.part("sample", (x, 0, 1.27), "分光片", width=.69, length=.66, height=.045)
    s.part("chip", (x, 0, 1.57), "内置参考镜", length=.23, width=.23, height=.045)
    s.part("chip", (x, 0, lower), "PZT 样品台", length=1.22, width=1.00, height=.12)
    _marker(s, "z", (x+.54, -.44, lower+.018), "扫描旋钮", (0, 0, -.044))
    # Coaxial arms use marginal rays separated slightly for legibility.
    for lateral in (-.075, .075):
        s.beam((x+lateral, 0, top), (x+lateral, 0, 1.27), .50, radius=.019)
        s.beam((x+lateral, 0, 1.27), (x+lateral, 0, lower), .28, radius=.020)
    s.beam((x, 0, 1.27), (x, 0, 1.57), .42, radius=.029)
    upper = 2.91
    s.beam((x, 0, top), (x, 0, upper), .50, radius=.04)
    _tilt_plate(s, x, upper, 1, "折转镜")
    receiver = (2.33, 0, upper)
    s.part("lens", (1.04, 0, upper), "成像透镜", radius=.29)
    s.beam((x, 0, upper), receiver, .50, radius=.054)
    width = 1.56
    s.screen(receiver, result.panels[0], "CCD 标定像面", width=width, height=width*.75)
    for key in ("a", "b"):
        point = (receiver[0]-.045, -v[key+"x"]*width/48, upper+v[key+"y"]*width/48)
        # The horizontal component is draggable here; both components are
        # independently chosen by a single click on the physical camera panel.
        _marker(s, key+"x", point, "像素 " + key.upper(), (0, -width/48, 0))
    return "沿法线拖动 PZT 扫描旋钮；扫描坐标 z 增大时样品台下降。CCD 十字选点由标定像面决定。"


SCENES = {"wedge": wedge, "whitescan": whitescan}
