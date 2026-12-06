"""Optical mounts and ray paths for the three film experiments."""

import numpy as np

from ..experiments.film_workshop import bragg_layers, plate_terms
from ..experiments.layer_optics import stack_solution


AXIS = 1.25


def _xyz(pair):
    return (*pair, AXIS)


def plate(s, v, result):
    theta = np.deg2rad(v["angle"])
    normal = np.array([np.cos(theta), np.sin(theta)])
    tangent = np.array([np.sin(theta), -np.cos(theta)])
    thickness = .35 + v["d"]*.00025
    first = np.array([-.16, 0.])
    sample_centre = first + .5*thickness*normal
    internal_angle = np.arcsin(np.sin(theta)/v["n"])
    shift = thickness*np.tan(internal_angle)
    direct = np.array([1., 0.])
    reflected = direct - 2*np.cos(theta)*normal
    yaw_r = np.rad2deg(np.arctan2(reflected[1], reflected[0]))
    amplitude = plate_terms(v["w"], v["n"], v["d"], v["angle"], v["orders"])
    _, _, exact_r, exact_t = stack_solution(v["w"], [(v["n"], v["d"])], angle=v["angle"])
    first_exit = first + thickness*normal + shift*tangent
    s.part("laser", -3.22, "准直激光")
    s.part("sample", _xyz(sample_centre), "平行平板", yaw=v["angle"], width=1.72,
           height=1.27, length=thickness)
    s.beam(-3.22, _xyz(first), radius=.035)
    trans_head = (3.12, first_exit[1], AXIS)
    s.beam(_xyz(first_exit), trans_head, exact_t, radius=.033)
    s.detector(trans_head, exact_t, "透射探头")
    if v["angle"] < 16:
        pickoff = first + 1.08*reflected
        head = (pickoff[0], pickoff[1]-1.04, AXIS)
        s.part("splitter", _xyz(pickoff), "回光取样", yaw=45+yaw_r/2-90,
               width=.56, height=.62)
        s.beam(_xyz(pickoff), head, exact_r, radius=.031)
        s.detector(head, exact_r, "反射探头", yaw=-90, width=.60, height=.60)
        distance = 1.08
    else:
        distance = min(1.84/max(abs(reflected[1]), .1), 2.80)
        s.detector(_xyz(first + distance*reflected), exact_r, "反射探头", yaw=yaw_r)
    s.beam(_xyz(first), _xyz(first + distance*reflected), abs(amplitude[0])**2, radius=.032)
    # Trace only those rays that fit through the magnified cutaway of the plate.
    displayed = 0
    for j in range(1, min(len(amplitude), 5)):
        left = first + 2*(j-1)*shift*tangent
        right = left + thickness*normal + shift*tangent
        back = left + 2*shift*tangent
        if 2*j*shift > .82:
            break
        s.path([_xyz(left), _xyz(right), _xyz(back)], colour="#d7dadd", width=1.5)
        end = back + min(.88, distance)*reflected
        s.path([_xyz(back), _xyz(end)], colour="#b8b9bd", width=1.15)
        displayed = j
    return f"剖面放大，显示 {displayed} 次内部返回。两探头给出完整平板的反射与透射。"


def filmcolor(s, v, result):
    lamp = ("6500 K 黑体光源", "2856 K 钨丝灯", "等能白光光源")[int(v["source"])]
    # The spectral cursor selects a dip without changing the broadband source.
    s.colour = ("#fffaf1", "#ffc089", "#ffffff")[int(v["source"])]
    s.scene.update(beam_color=s.colour, wavelength=None)
    width = 2.85
    centre = np.array([.12, .30])
    angle = np.deg2rad(v["angle"])
    tangent = np.array([np.cos(angle), np.sin(angle)])
    normal = np.array([-np.sin(angle), np.cos(angle)])
    incoming = np.array([0., 1.])
    reflected = incoming - 2*np.cos(angle)*normal
    spot = centre + width*(v["probe_x"]/6 - .5)*tangent - .018*normal
    s.screen(_xyz(centre), result.panels[0], "薄膜表面反射色",
             width=width, height=width/3, yaw=90+v["angle"])
    lamp_pos = spot - incoming*1.52
    s.part("source", _xyz(lamp_pos), lamp, yaw=90, radius=.18)
    s.beam(_xyz(lamp_pos), _xyz(spot), radius=.035)
    image = result.panels[0].data
    pixel = image[0, round(v["probe_x"]/6*(image.shape[1]-1))]
    power = float(pixel @ np.array([.2126, .7152, .0722]))
    if v["angle"] < 12:
        split = spot + reflected*.79
        head = split + np.array([1.16, 0])
        s.part("splitter", _xyz(split), "回光取样", yaw=45, width=.50, height=.54)
        s.beam(_xyz(spot), _xyz(split), power, radius=.030)
        s.beam(_xyz(split), _xyz(head), power, radius=.030)
        yaw = 0
    else:
        head = spot + reflected*1.25
        yaw = np.rad2deg(np.arctan2(reflected[1], reflected[0]))
        s.beam(_xyz(spot), _xyz(head), power, radius=.036)
    s.detector(_xyz(head), power, "光谱仪", yaw=yaw, width=.60, height=.60)
    mark_xy = spot - .048*normal
    marker = _xyz(mark_xy)
    s.path([_xyz(mark_xy - .095*tangent), _xyz(mark_xy + .095*tangent)], "#eee8dd", width=2)
    s.path([(*mark_xy, AXIS-.095), (*mark_xy, AXIS+.095)], "#eee8dd", width=2)
    s.scene.setdefault("handles", []).append(("probe_x", marker, (*tuple(width/6*tangent), 0)))
    return "拖动膜面十字光标选取测量点。光谱仪沿镜面反射方向收光。"


def bragg(s, v, result):
    layers = bragg_layers(v)
    width = 2.75
    sample_centre = .38
    entrance = sample_centre - width/2
    exit_ = sample_centre + width/2
    _, _, reflect, transmit = stack_solution(v["w"], layers, substrate=v["sub"])
    s.part("laser", -3.28, "可调谐光源")
    split = (-1.69, 0, AXIS)
    s.part("splitter", split, "回光取样", yaw=-45, width=.54, height=.65)
    s.part("filmstack", sample_centre, f"{len(layers)} 层膜列", layers=tuple(layers),
           length=width, width=.84, height=.76)
    s.beam(-3.16, entrance, radius=.035)
    s.beam(exit_, 3.17, transmit, radius=.048)
    s.detector(3.17, transmit, "透射探头", width=.71, height=.71)
    s.beam(split, (-1.69, -1.28, AXIS), reflect, radius=.038)
    s.detector((-1.69, -1.28, AXIS), reflect, "反射探头", yaw=-90, width=.59, height=.59)
    depth, field, _ = result.panels[0].paths[0]
    top = AXIS + .48
    s.path(np.column_stack((entrance + width*depth/100, np.zeros_like(depth),
                            top + .53*field/result.panels[0].ylim[1])), "#f4f4f4", width=1.65)
    px = entrance + width*v["probe"]/100
    marker = (px, -.49, top+.07)
    s.part("marker", marker, "场探针", radius=.072, tone="#f2e6cf")
    s.path([marker, (px, -.49, AXIS-.28)], "#d2d2d2", width=1.4)
    s.scene.setdefault("handles", []).append(("probe", marker, width/100))
    return "膜厚按各层物理厚度比例放大。膜列上方白线给出当前波长的局部电场强度分布。"


SCENES = {scene.__name__: scene for scene in (plate, filmcolor, bragg)}
