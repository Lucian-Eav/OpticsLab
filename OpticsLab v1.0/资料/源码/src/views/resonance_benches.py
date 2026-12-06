"""Instrument layouts for the microring, single-cavity lifetime and coupled cavities."""
import numpy as np

from ..experiments.resonance_lab import (
    TURN_ON_PS, decay_energy, decay_parameters, dual_state, energy_spectrum, ring_response,
)


AXIS = 1.25
CHIP_Z = AXIS + .045
TRACK = "#767b7e"


def _guided(s, points, power, flow=True):
    s.path(points, TRACK, width=4.3)
    if power > 1.e-8:
        s.path(points, power=power, width=2.5, flow=flow)


def _arc(center_x, center_y, radius, start, end):
    angle = np.linspace(start, end, 65)
    return np.column_stack((center_x + radius * np.cos(angle),
                            center_y + radius * np.sin(angle), np.full_like(angle, CHIP_Z)))


def ring(s, v, result):
    selected = ring_response(v, v["f"])
    peak = ring_response(v, 0.)["buildup"]
    dual = bool(v["bus"])
    radius = .34 + .44 * (v["r"] - 15.) / 65.
    bus = -radius - .06
    guide_end = 1.9
    s.part("chip", 0, "微环芯片", length=2 * guide_end, width=2.18, height=.20)
    s.part("laser", (-3.25, bus, CHIP_Z), "可调谐激光器")
    s.detector((3.04, bus, CHIP_Z), selected["through"], "直通端", width=.65, height=.65)
    s.beam((-3.12, bus, CHIP_Z), (-guide_end, bus, CHIP_Z))
    _guided(s, [(-guide_end, bus, CHIP_Z), (0, bus, CHIP_Z)], 1.)
    _guided(s, [(0, bus, CHIP_Z), (guide_end, bus, CHIP_Z)], selected["through"])
    s.beam((guide_end, bus, CHIP_Z), (3.04, bus, CHIP_Z), selected["through"])

    # Near the input bus light travels to +x; at the opposite coupler it travels to −x.
    internal = selected["buildup"] / peak
    outgoing = _arc(0, 0, radius, -np.pi / 2, np.pi / 2)
    returning = _arc(0, 0, radius, np.pi / 2, 1.5 * np.pi)
    _guided(s, outgoing, internal)
    _guided(s, returning, internal * v["loss"] * (1. - (v["K2"] if dual else 0.)))
    if dual:
        drop_bus = -bus
        s.detector((-3., drop_bus, CHIP_Z), selected["drop"], "下载端", yaw=180, width=.60, height=.60)
        _guided(s, [(guide_end, drop_bus, CHIP_Z), (0, drop_bus, CHIP_Z)], 0.)
        _guided(s, [(0, drop_bus, CHIP_Z), (-guide_end, drop_bus, CHIP_Z)], selected["drop"])
        s.beam((-guide_end, drop_bus, CHIP_Z), (-3., drop_bus, CHIP_Z), selected["drop"])
    return "箭头沿环行波方向，直通向右，下载向左。" if dual else "单总线行波环，右侧探测器读取直通功率。"


def cavity_decay(s, v, result):
    _, _, linewidth, lifetime = decay_parameters(v)
    if v["mode"]:
        energy = float(decay_energy(v["time"], lifetime))
        incident = float(TURN_ON_PS <= v["time"] < 0.)
        source_label = "连续光开启" if incident else "光源已关断"
        caption = f"关断时刻为 0 ps，当前 U/U(0) = {energy:.4f}。"
    else:
        selected = v[("fA", "fB")[int(v["cursor"])]]
        energy = float(energy_spectrum(selected, linewidth))
        incident = 1.
        source_label = "连续调谐激光器"
        caption = f"当前频率游标处的稳态储能 U/U峰 = {energy:.4f}。"
    entrance, end = -.74, 1.49
    s.part("laser", -3.12, source_label)
    s.part("filter", entrance, "输入耦合镜", radius=.53)
    s.part("mirror", end, "端镜", radius=.53)
    s.beam(-3.12, entrance, incident)
    # Use a fixed standing-wave envelope and a distinct, weak diagnostic pickup.
    # Both are relative U, using the same reference as the active numerical trace.
    x = np.linspace(entrance + .06, end - .06, 131)
    nodes = np.pi * np.linspace(0, 6, len(x))
    amplitude = .32 * np.sqrt(energy) * np.sin(nodes)
    for sign in (-1., 1.):
        s.path(np.column_stack((x, np.zeros_like(x), AXIS + sign * amplitude)),
               width=2., power=energy)
    monitor_y = -.95
    monitor_x = (entrance + end) / 2
    s.path([(monitor_x, -.18, AXIS), (monitor_x, monitor_y + .23, AXIS)], "#969696", width=.9)
    s.detector((monitor_x, monitor_y, AXIS), energy, "储能取样", yaw=90, width=.52, height=.52)
    return caption + " 腔内示意驻波的包络高度随储能的平方根变化。"


def dual_cavity(s, v, result):
    delta, g = v["delta"], v["g"]
    temporal = bool(v["mode"])
    if temporal:
        a1, a2 = dual_state(v, v["time"])
        first, second = abs(a1)**2, abs(a2)**2
        caption = f"脉冲已撤去，腔 1 与腔 2 的储能分别为 {first:.3f}、{second:.3f}。"
    else:
        angle = .5 * np.arctan2(g, delta / 2)
        first, second = np.cos(angle)**2, np.sin(angle)**2
        caption = f"显示上支超模，腔 1 与腔 2 的储能权重分别为 {first:.3f}、{second:.3f}。"
    # Keep ring sizes comparable and change the gap with g; geometry is a schematic.
    radius = .71
    gap = .075 + .25 * (1 - g / 10.)
    center = radius + gap / 2
    s.part("chip", 0, "双腔耦合芯片", length=3.78, width=2.04, height=.20)
    for x, power, sign, label in ((-center, first, 1, "腔 1"), (center, second, -1, "腔 2")):
        arc = _arc(x, 0., radius, 0., sign * 2 * np.pi)
        # These circles show the mode's energy, not the direction of exchange.
        _guided(s, arc, power, flow=False)
        s.part("marker", (x, -.12, CHIP_Z + .10), f"{label} · {power:.2f}", radius=.08, tone="#a6a8a8")
    excitation_y = -radius - .07
    s.part("laser", (-3.05, excitation_y, CHIP_Z),
           "短脉冲源 · 已关断" if temporal else "调谐输入")
    input_end = (-1.88, excitation_y, CHIP_Z)
    s.beam((-3.05, excitation_y, CHIP_Z), input_end, 0. if temporal else 1.)
    _guided(s, [input_end, (-center, excitation_y, CHIP_Z)], 0. if temporal else 1.)
    return caption


SCENES = {fn.__name__: fn for fn in (ring, cavity_decay, dual_cavity)}
