"""Optical geometry for the window camera and the electromagnetic boundary probes."""

import numpy as np

from ..experiments.interface_measure import (
    SAMPLE_INDICES, SAMPLE_NAMES, component_waves, probe_field, wave_vectors, window_powers,
)


AXIS = 1.25
HIT = np.array((0., 0., AXIS))


def _yaw(direction):
    return float(np.rad2deg(np.arctan2(direction[1], direction[0])))


def _station(direction, reach=2.6):
    """Fit the ray endpoint to the rectangular optical table."""
    distance = min(reach, 1.65 / max(abs(direction[1]), 1e-8))
    return HIT + distance * direction


def _axis(s, centre, direction, width, colour):
    s.path([centre-width*direction, centre+width*direction], colour, width=1.35)


def window(s, v, result):
    # Fix the camera on +X; rotate the sample and both scene directions.
    # The forward refracted ray from the interior and the reflected exterior
    # ray reach the same entrance pupil. The entrance polarizer is normal to X.
    theta = np.deg2rad(v["angle"])
    n = SAMPLE_INDICES[int(v["sample"])]
    normal = np.array((np.cos(theta), np.sin(theta), 0.))
    tangent = np.array((np.sin(theta), -np.cos(theta), 0.))
    outgoing = np.array((1., 0., 0.))
    outdoor = 2*np.cos(theta)*normal - outgoing
    st = np.sin(theta) / n
    indoor = -(np.sqrt(1-st**2)*normal + st*tangent)
    glass = -(0.04*normal) + HIT
    s.part("sample", glass, SAMPLE_NAMES[int(v["sample"])], yaw=v["angle"],
           depth=0.08, width=1.42, height=1.23)
    bout, bin_ = v["outside"]/100, v["inside"]/100
    out_source = _station(outdoor, 2.5)
    in_source = _station(indoor)
    if v["angle"] < 13:
        # The source and camera share the same axis at normal incidence.
        # Represent diffuse illumination arriving from the scene off-camera.
        s.part("marker", out_source + (0, 0, 0.24), "同轴室外照明", radius=0.08, tone="#c4c4c4")
    else:
        s.part("source", out_source, "室外楼阁", radius=0.16)
    s.part("source", in_source, "室内咖啡杯", radius=0.16)
    s.beam(out_source, HIT, bout, radius=0.042)
    s.beam(in_source, HIT, bin_, radius=0.04)
    # Beam opacity uses the average scene-independent power coefficient.
    bare_r, bare_t = window_powers(v["angle"], v["axis"], n, False)
    filt_r, filt_t = window_powers(v["angle"], v["axis"], n, bool(v["analyzer"]))
    first, camera = 1.75, 2.88
    if v["analyzer"]:
        axis = np.deg2rad(v["axis"])
        s.part("polarizer", first, "镜前检偏镜", angle=90-v["axis"], radius=0.38)
        _axis(s, np.array((first-0.095, 0., AXIS)),
              np.array((0., np.sin(axis), np.cos(axis))), 0.31, "#ffffff")
        s.beam(HIT, first, bout*bare_r + bin_*bare_t)
        s.beam(first, camera, bout*filt_r + bin_*filt_t)
    else:
        s.beam(HIT, camera, bout*bare_r + bin_*bare_t)
    s.screen(camera, result.panels[0], "相机取景面", width=1.49, height=0.87)
    return "楼阁的反射光和杯子的透射光共用一条出射光路。镜面白线标出透振轴。"


def _vector(s, point, axis, value, scale, colour):
    """Signed vector with a small open arrowhead at its true end."""
    length = 0.54 * value / scale
    if abs(length) < 0.01:
        return
    tip = point + length*axis
    spread = np.roll(axis, 1)
    base = tip - np.sign(length)*min(abs(length)*0.28, 0.075)*axis
    half = min(abs(length)*0.14, 0.036)*spread
    s.path([point, tip], colour, width=2.2)
    s.path([base+half, tip, base-half], colour, width=1.7)


def boundary(s, v, result):
    # Lab (x,y,z) maps to world (Y,Z,X), preserving handedness. Pupil and
    # normal-cut probe positions lie in the horizontal plane of incidence.
    theta = np.deg2rad(v["angle"])
    incident = np.array((np.cos(theta), np.sin(theta), 0.))
    reflected = np.array((-np.cos(theta), np.sin(theta), 0.))
    lamp = _station(-incident, 2.85)
    s.part("laser", lamp, "入射光源", yaw=_yaw(incident))
    s.part("sample", (0.055, 0., AXIS), "介质 1 | 介质 2", depth=0.11, width=1.66, height=1.28)
    s.beam(lamp, HIT)
    waves = wave_vectors(v["n1"], v["n2"], v["mu2"], theta, v["pol"])
    reflectance = float(np.vdot(waves[1][1], waves[1][1]).real)
    if v["angle"] > 0.01:
        s.beam(HIT, _station(reflected), reflectance)
    if waves[2][0].imag == 0:
        transmitted = np.array((waves[2][0].real, v["n1"]*np.sin(theta), 0.)) / v["n2"]
        s.beam(HIT, _station(transmitted), 1-reflectance)
    kz, amp, symbol = component_waves(v)
    phase = np.exp(-1j*np.deg2rad(v["time"]))
    field_axis = {"x": np.array((0., 1., 0.)), "y": np.array((0., 0., 1.)),
                  "z": np.array((1., 0., 0.))}[symbol[-1]]
    scale = max(1., abs(amp[0])+abs(amp[1]), abs(amp[2]))
    # Origins indicate the same interface point; the two one-sided limits
    # have a slight graphical separation so both arrowheads remain visible.
    for sign, val, name in ((-1, amp[0] + amp[1], "A · 0⁻"), (1, amp[2], "B · 0⁺")):
        tip = np.array((0.08*sign, 0.08*sign, AXIS+0.30))
        body = np.array((0.48*sign, 0.82, AXIS+0.42))
        s.part("marker", body, name, radius=0.08, tone="#d1d1d1")
        s.path([body, tip, HIT], "#858585", width=1.)
        _vector(s, tip, field_axis, (val*phase).real, scale, "#f2f2f2" if sign < 0 else "#aebccc")
    factor = 1.20
    tip = np.array((factor*v["probe"], 0., AXIS))
    body = tip - (0., 0.9, 0.)
    value = (probe_field(v["probe"], kz, amp)*phase).real
    s.detector(body, min(1., abs(value)/scale), "移动探针", yaw=-90, width=0.40, height=0.40)
    s.path([body + (0, 0.12, 0), tip], "#b4b4b4", width=1)
    s.part("marker", tip, radius=0.044, tone="#ededed")
    _vector(s, tip, field_axis, value, scale, "#ffffff")
    s.scene.setdefault("handles", []).append(("probe", tuple(body), factor))
    return f"箭头沿 {symbol[-1]} 轴显示 {symbol} 的方向和相对大小。A、B 在界面处取左右极限。"


SCENES = {"window": window, "boundary": boundary}
