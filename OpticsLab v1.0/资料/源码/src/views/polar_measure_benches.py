"""Rotary mounts, crossed wedges and integrating detector for polarimetry."""
from math import radians, sin, cos

import numpy as np

from ..experiments.polar_measure import PLATE_TYPES, polarimeter_optics, sensor_reading, train_order


AXIS = 1.25


def mount(s, kind, x, label, angle, knob=None, radius=.40):
    s.part(kind, x, label, radius=radius, angle=angle)
    theta = radians(angle)
    direction = np.array([0., cos(theta), sin(theta)])
    center = np.array([x-.09, 0., AXIS])
    s.path([center-radius*.78*direction, center+radius*.78*direction], "#d1dada", width=1.4)
    if knob:
        rim = center + radius*direction
        tangent = np.array([0., -sin(theta), cos(theta)])*radius*radians(1)
        s.scene.setdefault("handles", []).append((knob, rim, tangent))


def receiver(s, r, analyzer):
    power = sensor_reading(r.panels[0].data)
    s.beam(analyzer, 2.97, power, radius=.042)
    s.screen(2.97, r.panels[0], "积分探头", width=.95, height=.95)


def polarimeter(s, v, r):
    q, angle = polarimeter_optics(v)
    s.part("laser", -2.94, "未知光源")
    if q is not None:
        mount(s, "waveplate", -.92, "λ/4 波片", q, "qaxis" if not v["setting"] else None)
    else:
        s.part("waveplate", (-.92, .98, AXIS), "λ/4 波片 · 抽出", radius=.38, angle=v["qaxis"])
    mount(s, "polarizer", 1.05, "旋转检偏器", angle, "analyzer" if not v["setting"] else None)
    s.beam(-2.94, 1.05, radius=.04)
    receiver(s, r, 1.05)
    return "功率探头积分接收面上的光。转动检偏器，观察出射光和探头的同步变化。"


def wedges(s, position):
    # The outer faces are parallel. The two wedges share a diagonal interface
    # and have crossed optic axes. Moving the pair samples a different thickness difference.
    x = .12
    lateral = position*.062
    center = (x, lateral, AXIS)
    s.part("prism", center, "巴比涅晶楔", triangle=((-.34,-.66),(.34,-.66),(-.34,.66)),
           height=.54, tone="#aad2da")
    s.part("prism", center, "", triangle=((.34,-.66),(.34,.66),(-.34,.66)),
           height=.54, tone="#c5bbd4")
    s.path([(x+.45,-.76,.69),(x+.45,.76,.69)], "#b7babb", width=2)
    for tick in range(-5, 6):
        y = tick*.113
        s.path([(x+.45,y,.69),(x+.51,y,.69)], "#aab0b1", width=1)
    s.scene.setdefault("handles", []).append(("position", (x, lateral-.46, AXIS+.27), (0.,.062,0.)))


def compensator(s, v, r):
    s.part("laser", -3.45, "准直光源")
    if v["mode"]:
        mount(s, "polarizer", -2.34, "起偏 45°", 45, radius=.32)
        if v["insert"]:
            mount(s, "waveplate", -1.23, "未知延迟片", 0, radius=.32)
        else:
            s.part("waveplate", (-1.23,.88,AXIS), "未知片 · 抽出", radius=.32)
        wedges(s, v["position"])
        mount(s, "polarizer", 1.65, "检偏 135°", 135, radius=.36)
        caption = "晶楔沿垂直于光束的方向平移，两楔中的光程差随之改变。在定量分析中可点选位移扫描曲线的暗点。"
    else:
        mount(s, "polarizer", -2.32, "起偏器", v["input"], "input", radius=.32)
        for x, key in zip((-1.18, .26), train_order(v)):
            kind = int(v["plate_"+key])
            if kind == 3:
                continue
            mount(s, "waveplate", x, f"{key.upper()} · {PLATE_TYPES[kind]}",
                  v["axis_"+key], "axis_"+key, radius=.37)
        mount(s, "polarizer", 1.65, "末端检偏器", v["analyzer"], "analyzer", radius=.36)
        x = (-1.76,-.46,.93,2.23)[int(v["station"])]
        ey, ez, _ = r.panels[1].paths[0]
        s.path(np.c_[np.full_like(ey, x), .31*np.asarray(ey), AXIS+.31*np.asarray(ez)],
               "#f0f0ed", width=2)
        caption = "白线描出所选光站的电场端点轨迹。快轴标线随波片转动，交换顺序会调换两个镜架的位置。"
    s.beam(-3.45, 1.65, radius=.034)
    receiver(s, r, 1.65)
    return caption


SCENES = {"polarimeter": polarimeter, "compensator": compensator}
