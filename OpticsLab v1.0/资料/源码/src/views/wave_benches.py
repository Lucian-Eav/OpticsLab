"""Tabletop geometry for the wave-measurement experiments.

Traces drawn above the rail are model fields. Mesh dimensions describe the
instruments and never enter the calculation of probe positions or readouts.
"""

import numpy as np

from ..experiments.pulse_lab import beat_fields, pulse_snapshot
from ..experiments.wave_matter_lab import lorentz_susceptibility, scattering_patterns


AXIS = 1.25


def _handle(scene, key, anchor, units_to_x):
    scene.scene.setdefault("handles", []).append((key, tuple(anchor), units_to_x))


def _rail(x, left, right):
    return -2.65 + 5.3 * (np.asarray(x) - left) / (right - left)


def _profile(scene, x, values, colour="#ffffff", width=1.4, offset=0):
    scene.path(np.column_stack((x, np.full_like(x, offset), AXIS + values)),
               colour, width=width)


def _probes(scene, positions):
    # Keep the readout heads beside the field so they do not block either probe.
    for i, (x, name) in enumerate(positions):
        y = (-1 if i == 0 else 1) * 0.63
        scene.detector((x, y, AXIS), 0, name, yaw=(90 if i == 0 else -90),
                       width=0.45, height=0.45)
        scene.path([(x, y * 0.8, AXIS), (x, 0, AXIS)], "#b2b2b2", width=1)


def beats(s, v, r):
    z = np.linspace(0, 12, 481)
    e, envelope, _ = beat_fields(v, z, v["time"])
    x = _rail(z, 0, 12)
    s.part("laser", -3.28, "双频光源" if v["mode"] == 0 else "脉冲光源")
    _profile(s, x, 0.54 * e)
    _profile(s, x, 0.54 * np.abs(envelope), "#999999", 1)
    _profile(s, x, -0.54 * np.abs(envelope), "#999999", 1)
    _probes(s, [(_rail(v[k], 0, 12), name) for k, name in
                (("probe_a", "探针 A"), ("probe_b", "探针 B"))])
    for key, y in (("probe_a", -0.63), ("probe_b", 0.63)):
        _handle(s, key, (_rail(v[key], 0, 12), y, AXIS), 5.3 / 12)
    return "白线：瞬时电场　·　灰线：振幅包络"


def pulse(s, v, r):
    z, field, intensity = pulse_snapshot(v)
    x = _rail(z, 0, v["length"])
    s.part("laser", -3.32, "飞秒脉冲光源")
    s.part("cell", (0, 0, AXIS - 0.28), ("均匀介质", "色散材料", "吸收材料")[int(v["medium"])],
           length=5.28, width=0.42, height=0.32)
    # Show a fixed vertical scale at every time so attenuation is visible.
    signal = field if v["view"] == 2 else intensity
    _profile(s, x, 0.62 * signal)
    _probes(s, [(_rail(v[k], 0, 100), name) for k, name in
                (("probe_a", "探针 A"), ("probe_b", "探针 B"))])
    for key, y in (("probe_a", -0.63), ("probe_b", 0.63)):
        _handle(s, key, (_rail(v[key], 0, 100), y, AXIS), 5.3 / 100)
    return "白线：" + ("瞬时电场" if v["view"] == 2 else "脉冲强度") + "　·　探针位置以样品全长为基准"


def fdtd(s, v, r):
    pos = lambda z: _rail(z, 0, 12)
    s.part("source", pos(v["source_x"]), "激励源", radius=0.16)
    edge = v["layer_x"]
    for i in range(int(v["layers"])):
        d = v[f"d{i + 1}"]
        name = ("共振层" if v["material"] else "介质层 1") if i == 0 else "介质层 2"
        s.part("cell", (pos(edge + d / 2), 0, AXIS - 0.23), name,
               length=float(pos(d) - pos(0)), height=0.34, width=0.68)
        edge += d
    _probes(s, [(pos(v[k]), name) for k, name in (("probe_a", "探针 A"), ("probe_b", "探针 B"))])
    _handle(s, "source_x", (pos(v["source_x"]), 0, AXIS), 5.3 / 12)
    if v["layers"]:
        _handle(s, "layer_x", (pos(v["layer_x"] + v["d1"] / 2), 0, AXIS - 0.23), 5.3 / 12)
    for key, y in (("probe_a", -0.63), ("probe_b", 0.63)):
        _handle(s, key, (pos(v[key]), y, AXIS), 5.3 / 12)
    z, e, _ = r.panels[0].paths[0]
    _profile(s, pos(z), 0.47 * np.asarray(e))
    return "白线：当前时刻的电场解"


def standing(s, v, r):
    s.part("laser", -3.3, "向右行波")
    s.part("laser", 3.32, "向左行波", yaw=180)
    x = _rail(r.trace.x, -1.5, 1.5)
    _profile(s, x, 0.28 * r.trace.curves[0][1])
    _probes(s, [(_rail(v["probe"], -1.5, 1.5), "电场探针")])
    _handle(s, "probe", (_rail(v["probe"], -1.5, 1.5), -0.63, AXIS), 5.3 / 3)
    return "白线：两列反向行波的合成电场"


def sphere(s, v, r):
    centre = np.array([0, 0, 1.49])
    s.part("source", centre, "各向同性点源", radius=0.12)
    angle = np.linspace(0, 2 * np.pi, 70)
    for key, shade, sign in (("r1", "#ffffff", -1), ("r2", "#929292", 1)):
        radius = 0.45 * v[key]
        for axes in ((0, 1), (0, 2), (1, 2)):
            coords = np.tile(centre, (len(angle), 1))
            coords[:, axes[0]] += radius * np.cos(angle)
            coords[:, axes[1]] += radius * np.sin(angle)
            s.path(coords, shade, width=1.25)
        label = ("球 A" if key == "r1" else "球 B") + f" · {v[key]:g} μm"
        s.detector((sign * radius, 0, centre[2]), min(1, v["power"] * (0.5 / v[key]) ** 2),
                   label, width=0.29, height=0.29, yaw=180 if sign < 0 else 0)
        _handle(s, key, (sign * radius, 0, centre[2]), sign * 0.45)
    # An outward radial cut carries the same 1/r field as the Cartesian slice.
    z = np.linspace(0.5, 3.2, 220)
    field = np.sqrt(v["power"]) * np.cos(2 * np.pi * z / (v["w"] / 1000) - np.deg2rad(v["time"])) / z
    s.path(np.column_stack((0.45 * z, 0.17 * field, np.full_like(z, centre[2]))), width=1.6)
    return "球面：取样半径　·　径向曲线：瞬时电场"


def oscillator(s, v, r):
    chi = lorentz_susceptibility(v["freq"], v["damping"], v["strength"])
    phase = np.exp(-1j * np.deg2rad(v["time"]))
    # Scale the excursion to fit the atomic inset; the plot retains absolute amplitude.
    electron = -(chi * phase).real / abs(chi)
    s.part("laser", -2.95, "驱动光源")
    s.part("cell", (0, 0, AXIS - 0.26), "介质样品", width=0.98, length=1.46, height=0.72)
    transmission = np.exp(-np.pi * v["freq"] * np.sqrt(1 + chi).imag)
    s.detector(2.88, transmission, "透射探头")
    s.beam(-2.95, -0.75)
    s.beam(0.75, 2.88, transmission)
    height = AXIS + 0.63
    s.path([(-0.8, 0, height), (0.8, 0, height)], "#777777", width=1)
    s.part("marker", (0, 0, height), "平衡位置", radius=0.065, tone="#a2a2a2")
    s.part("marker", (0.78 * electron, -0.05, height), "电子", radius=0.085, tone="#ffffff")
    return "电子位移按当前频率下的振幅缩放"


def dipole(s, v, r):
    s.part("laser", -3.0, "散射光源")
    if not v["mode"]:
        s.part("polarizer", -1.52, "起偏器", angle=v["axis"], radius=0.43)
    centre = np.array([0, 0, AXIS])
    s.part("source", centre, "瑞利粒子", radius=0.10)
    s.beam(-3.0, 0)
    # The tabletop x axis is the experiment's incident z direction.
    theta, phi = np.deg2rad([v["theta"], v["phi"]])
    direction = np.array([np.cos(theta), np.sin(theta) * np.cos(phi), np.sin(theta) * np.sin(phi)])
    end = centre + 1.05 * direction
    value = scattering_patterns(v["theta"], v["phi"], v["axis"])[int(v["mode"])]
    s.beam(centre, end, value, radius=0.033, spread=0.07)
    s.part("marker", end, "角度探头", radius=0.12, tone="#eeeeee" if value > 0.01 else "#696969")
    angles = np.linspace(0, 360, 145)
    theta = np.deg2rad(angles)
    rho = scattering_patterns(angles, v["phi"], v["axis"])[int(v["mode"])]
    s.path(centre + np.column_stack((np.cos(theta), np.sin(theta) * np.cos(phi),
                                     np.sin(theta) * np.sin(phi))) * rho[:, None], "#cccccc", width=1.5)
    return "白色轮廓：探头所在平面内的散射强度"


SCENES = {fn.__name__: fn for fn in (beats, pulse, fdtd, standing, sphere, oscillator, dipole)}
