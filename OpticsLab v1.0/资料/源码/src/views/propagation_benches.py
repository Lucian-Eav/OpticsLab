"""Movable near/far receivers, Talbot reference carriage, and aperture stage."""
import numpy as np

from ..experiments.propagation_studio import SHAPES


HEIGHT = 1.25
PLATE = -1.45


def _handle(s, key, point, scale):
    s.scene.setdefault("handles", []).append((key, tuple(point), tuple(scale)))


def _receiver(z, bend, end):
    # A logarithmic rail leaves room to move a sub-mm screen as well as a
    # distant receiver. Its local derivative calibrates the bench drag.
    factor = 3.35 / np.log1p(end / bend)
    return -.58 + factor * np.log1p(z / bend), factor / (z + bend)


def _rail(s, v, result, bend, end):
    x, scale = _receiver(v["z"], bend, end)
    s.part("laser", -2.81, "准直光源")
    s.beam(-2.81, PLATE - .025, radius=.085, spread=.15)
    s.beam(PLATE + .025, x - .025, power=.55, radius=.11, spread=.20)
    s.path([(-.60, 0, .19), (2.8, 0, .19)], "#9a9a9a", width=2.2)
    return x, scale


def talbot(s, v, r):
    x, scale = _rail(s, v, r, .7, 12)
    period = .16 + .004 * (v["d"] - 16)
    s.part("grating", PLATE, "周期振幅光栅", count=5, gap=period,
           opening=period * v["duty"] / 100, width=1.78, height=1.25)
    s.screen(x, r.panels[0], "接收屏 B", width=1.95, height=.98)
    _handle(s, "z", (x, 0, HEIGHT), (scale, 0, 0))
    _handle(s, "z", (x, 0, .3), (scale, 0, 0))
    ref, ref_scale = _receiver(v["a"], .7, 12)
    mark = (ref, -.88, .37)
    s.path([mark, (ref, -.28, .27)], "#d6d6d6", width=2)
    s.part("marker", mark, "参考游标 A", radius=.085, tone="#d5d5d5")
    _handle(s, "a", mark, (ref_scale, 0, 0))
    return "拖动接收屏 B 观察自像，拖动侧面的游标 A 定参考面。导轨采用非等距示意，屏距以毫米读数为准。"


def aperturefield(s, v, r):
    x, scale = _rail(s, v, r, 3, 240)
    shape = int(v["shape"])
    # Share the physical mask from the numerical solution. The texture is
    # top-down, whereas a numerical panel's first row denotes negative y.
    transmittance = r.panels[1].data[::-1]
    hue = np.array([int(s.colour[i:i+2], 16) for i in (1, 3, 5)])
    texture = np.ascontiguousarray(23 + transmittance[:, :, None] * (hue - 23), dtype=np.uint8)
    plate_side = 1.55
    s.part("slit", PLATE, SHAPES[shape], width=plate_side, height=plate_side, texture=texture)
    s.screen(x, r.panels[0], "可移接收屏", width=1.56, height=1.56)
    _handle(s, "z", (x, 0, HEIGHT), (scale, 0, 0))
    _handle(s, "z", (x, 0, .3), (scale, 0, 0))
    # The mask material map covers the central 79% of its instrument face.
    extent = r.panels[1].xlim
    unit = .79 * plate_side / (extent[1] - extent[0])
    for key, pos, direction, label in (
        ("tx", (PLATE-.075, -v["tx"]*unit, HEIGHT-.74), (0, -unit, 0), "横移"),
        ("ty", (PLATE-.075, -.75, HEIGHT+v["ty"]*unit), (0, 0, unit), "升降"),
    ):
        s.part("marker", pos, label, radius=.055, tone="#dbdbdb")
        _handle(s, key, pos, direction)
    theta = np.deg2rad(v["rotate"])
    r0 = .80
    rotation = (PLATE-.085, -r0*np.cos(theta), HEIGHT + r0*np.sin(theta))
    s.part("marker", rotation, "转角", radius=.058, tone="#e3d39d")
    _handle(s, "rotate", rotation, (0, r0*np.sin(theta)*np.pi/180, r0*np.cos(theta)*np.pi/180))
    return "拖动屏架改变距离，拖动孔板边缘的横移、升降或转角旋钮调整孔径。屏上纹理由当前接收强度生成。"


SCENES = {"talbot": talbot, "aperturefield": aperturefield}
