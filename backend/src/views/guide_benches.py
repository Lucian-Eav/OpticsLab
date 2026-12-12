"""Waveguide benches. Table x is propagation z; table -y is transverse x."""

import numpy as np

from ..experiments.guide_modes import PAIR_WIDTH


HEIGHT = 1.27
START, END = -1.90, 2.14
METAL = "#adb5bd"
GUIDE = "#85abc2"
PROBE = "#f0d5a1"
REFERENCE = "#98cbd6"


def _marker(scene, key, anchor, slope, label, colour=PROBE):
    scene.part("marker", anchor, label, radius=.067, tone=colour, height=.12)
    scene.scene.setdefault("handles", []).append((key, tuple(anchor), tuple(slope)))


def _longitudinal(z, first_span, maximum):
    """Magnify the first beat, retaining a continuous, draggable full range."""
    knee = min(first_span, maximum)
    frac = 1 if knee == maximum else .71
    scale1 = (END - START)*frac/knee
    scale2 = (END - START)*(1-frac)/(maximum-knee) if knee < maximum else scale1
    z = np.asarray(z)
    x = START + np.minimum(z, knee)*scale1 + np.maximum(0, z-knee)*scale2
    return x, np.where(z <= knee, scale1, scale2)


def _transverse_probe(s, key, value, first_span, maximum, side, label, colour):
    pos, slope = _longitudinal(value, first_span, maximum)
    anchor = (pos, side, HEIGHT+.20)
    s.path([(pos, -side, HEIGHT+.035), (pos, side, HEIGHT+.035), anchor],
           colour, width=1.3)
    _marker(s, key, anchor, (slope, 0, 0), label, colour)


def slab(s, v, r):
    lateral = .43
    single = bool(v["mode"])
    camera = r.panels[1]
    launch_y = 0 if single else -v["offset"]*lateral
    source = (-3.16, launch_y, HEIGHT)
    s.part("laser", source, "模式激励" if single else "横移端面光源")
    if not single:
        s.scene.setdefault("handles", []).append(("offset", source, (0, -lateral, 0)))
    s.beam(source, (START, launch_y, HEIGHT), radius=.043,
           spread=.07 if single else lateral*v["waist"])
    s.part("chip", ((START+END)/2, 0, HEIGHT-.07), "平板波导",
           length=END-START, width=2.08, height=.15)
    half = lateral*v["d"]/2
    for side in (-half, half):
        s.path([(START, side, HEIGHT), (END, side, HEIGHT)], GUIDE, width=2)
    _marker(s, "d", (END-.36, -half, HEIGHT), (0, -lateral/2, 0), "芯厚")
    # Texture orientation agrees with the guide: the first image column
    # faces +table y, matching the negative physical x edge of the slab.
    s.screen((3.1, .14, HEIGHT), camera, "端面相机", width=1.97,
             height=1.97*(camera.ylim[1]-camera.ylim[0])/(camera.xlim[1]-camera.xlim[0]))

    if single:
        field = r.trace.curves[0][1]
        for x in np.linspace(START+.10, END-.08, 5):
            s.path(np.column_stack((np.full_like(field, x), -lateral*r.trace.x,
                                    HEIGHT + .49*field**2)), PROBE, width=1.5)
        return f"TE{int(v['m'])} 横截强度与输出端面。拖动芯层边缘可调厚度。" if field.any() else "所选导模截止。拖动芯厚可重新找到导模。"

    image = r.panels[0]
    transverse = np.linspace(*image.ylim, image.data.shape[0])
    # Draw the moment of the *calculated* two-dimensional intensity, including
    # multimode fields for which a single sinusoidal trajectory is insufficient.
    columns = np.linspace(0, image.data.shape[1]-1, 151).astype(int)
    slices = image.data[:, columns]
    centroid = (transverse[:, None]*slices).sum(axis=0)/np.maximum(slices.sum(axis=0), 1e-16)
    positions = np.linspace(*image.xlim, image.data.shape[1])[columns]
    travel, _ = _longitudinal(positions, 70, 300)
    s.path(np.column_stack((travel, -lateral*centroid, np.full_like(travel, HEIGHT+.045))),
           "#f1e1ae", width=2.4)
    for key, side, label, colour in (("ref", .89, "参考面", REFERENCE),
                                     ("z", -.89, "探测面", PROBE)):
        _transverse_probe(s, key, v[key], 70, 300, side, label, colour)
    return "金线为导模合成强度的横向重心。拖动光源和两个探测面可比较输出，远端距离已压缩。"


def coupler(s, v, r):
    geo = not v["model"]
    lateral = .42
    center = lateral*(v["gap"] + PAIR_WIDTH)/2 if geo else .43
    half = lateral*PAIR_WIDTH/2 if geo else .105
    readings = dict(r.readings)
    # Both map the same z on the viewport and give the local drag derivative.
    first_peak = float(readings["单端首次转移峰"].split()[0])
    first_span = max(3*first_peak, .03)
    launch = int(v["launch"])
    name = ("端口 1 输入", "高 β 超模输入", "低 β 超模输入")[launch]
    source_y = -center if not launch else 0.
    s.part("source", (-3.12, source_y, HEIGHT), name, radius=.18)
    s.part("chip", ((START+END)/2, 0, HEIGHT-.065), "双芯波导" if geo else "耦合通道",
           length=END-START, width=max(1.65, 2*(center+half)+.22), height=.14)
    for i, (_, values) in enumerate(r.trace.curves):
        axis = (-1 if i == 0 else 1)*center
        for bound in (axis-half, axis+half):
            s.path([(START, bound, HEIGHT), (END, bound, HEIGHT)], GUIDE, width=1.15)
        p_in = float(i == 0) if launch == 0 else values[0]
        s.beam((-3.12, source_y, HEIGHT), (START, axis, HEIGHT), p_in, radius=.036)
        # Sample only the physical range present in the solver's current
        # viewport. Restrict long-distance drawings to the resolved last beats.
        zz = np.linspace(r.trace.x[0], r.trace.x[-1], 129)
        xx, _ = _longitudinal(zz, first_span, 25)
        powers = np.interp((zz[:-1]+zz[1:])/2, r.trace.x, values)
        for left, right, power in zip(xx, xx[1:], powers):
            s.path([(left, axis, HEIGHT+.02), (right, axis, HEIGHT+.02)],
                   "#fff1c4", power=power, width=3.4)
        power = float(readings[f"端口 {i+1} 功率"].strip("%"))/100
        detector = (3.0, (-1 if i == 0 else 1)*.83, HEIGHT)
        s.detector(detector, power, f"P{i+1}  {power:.1%}", width=.64, height=.64)
    if geo:
        _marker(s, "gap", (START+.48, -(center-half), HEIGHT), (0, -lateral/2, 0), "芯边间距")
    span = center+half+.16
    _transverse_probe(s, "z", v["z"], first_span, 25, -span, "端口取样面", PROBE)
    return "芯线亮度为两路模功率，表头读取同一取样面。沿程近端放大，可拖动取样面。"


def rect_guide(s, v, r):
    # A rectangular cutaway preserves a:b in both the rail and its receiver.
    scale = .050
    w, h = v["a"]*scale, v["b"]*scale
    low, high = HEIGHT-h/2, HEIGHT+h/2
    kind = ("|E|", "|H|", "⟨Sz⟩")[int(v["field"])]
    s.part("source", (-3.13, 0, HEIGHT), "微波激励", radius=.22)
    s.part("chip", ((START+END)/2, 0, low-.10), "金属波导剖视",
           length=END-START+.18, width=w+.22, height=.12)
    for y in (-w/2, w/2):
        for level in (low, high):
            s.path([(START, y, level), (END, y, level)], METAL, width=2.1)

    def frame(x, colour, width):
        s.path([(x, w/2, low), (x, -w/2, low), (x, -w/2, high),
                (x, w/2, high), (x, w/2, low)], colour, width=width)

    for x in (START, END):
        frame(x, METAL, 2.3)
    _marker(s, "a", (END, -w/2, low), (0, -scale/2, 0), "横向尺寸 a", METAL)
    _marker(s, "b", (END, w/2, high), (0, 0, scale/2), "竖向尺寸 b", METAL)
    x_probe = START + (END-START)*v["z"]/80
    frame(x_probe, PROBE, 1.7)
    _marker(s, "z", (x_probe, -w/2, high+.10), ((END-START)/80, 0, 0), "取样面")
    # Each point is the cross-sectional mean from the actual solver. There
    # is no traveling beam or animation in a below-cutoff section.
    x = START + (END-START)*r.trace.x/80
    profile = r.trace.curves[0][1]
    s.path(np.column_stack((x, np.full_like(x, -w/2-.08), low+.67*profile)),
           "#acd9e5", width=2.1)
    factor = min(2.45/v["a"], 1.48/v["b"])
    s.screen((3.12, .28, HEIGHT), r.panels[0], f"截面探头 {kind}",
             width=v["a"]*factor, height=v["b"]*factor)
    status = dict(r.readings)["状态"]
    physics = {"传播": "单向行波具有正向平均能流。",
               "截止临界": "截止临界的平均轴向能流为零。",
               "截止以下 · 倏逝": "局部场沿程衰减，平均轴向能流为零。"}[status]
    return f"{physics}蓝线为 {kind} 的截面平均值，金框可沿轴拖动。"


SCENES = {fn.__name__: fn for fn in (slab, coupler, rect_guide)}
