"""Physical polarimeter with a removable mirror, and a magnified TN cell."""
import numpy as np

from ..experiments.active_polar import (
    DIAL_OFFSET, FARADAY, FACES, LAYERS, PITCH, SAMPLES, director, lcd_layers,
    polarimeter_power, rotations,
)


HEIGHT = 1.25
METAL = "#cdcfd2"
FIELD = "#f3e4bc"


def _axis(s, x, angle, radius, y=0., yaw=0, colour=FIELD):
    """Draw an unoriented linear polarization axis in the transverse plane."""
    a, b = np.deg2rad([angle, yaw])
    tangent = np.array([-np.sin(b), np.cos(b), 0]) * np.cos(a) + [0., 0., np.sin(a)]
    centre = np.array([x, y, HEIGHT])
    s.path((centre - radius*tangent, centre + radius*tangent), colour, width=2)
    return centre, tangent


def _analyzer(s, centre, v, yaw=0):
    x, y, _ = centre
    physical = v["analyzer"] - DIAL_OFFSET
    s.part("polarizer", centre, "检偏器", angle=physical, radius=.36, yaw=yaw)
    origin, tangent = _axis(s, x, physical, .35, y, yaw, METAL)
    knob = origin + .44*tangent
    a, b = np.deg2rad([physical, yaw])
    derivative = .44*np.pi/180 * np.array([np.sin(b)*np.sin(a), -np.cos(b)*np.sin(a), np.cos(a)])
    s.part("marker", knob, "", radius=.047, tone=METAL)
    s.scene.setdefault("handles", []).append(("analyzer", tuple(knob), tuple(derivative)))


def _magnet(s, centre, length, field):
    phase = np.linspace(0, 2*np.pi*10, 241)
    s.path(np.column_stack((np.linspace(centre-length/2, centre+length/2, phase.size),
                            .41*np.cos(phase), HEIGHT+.41*np.sin(phase))),
           "#b28d67", width=2.2)
    if abs(field) > 1e-8:
        delta = np.sign(field)*.48*(abs(field)/.65)
        z = HEIGHT+.60
        tail, tip = (centre-delta, 0., z), (centre+delta, 0., z)
        s.path((tail, tip), METAL, width=2)
        for side in (-1, 1):
            s.path((tip, (tip[0]-.11*np.sign(field), .07*side, z)), METAL, width=1.5)


def rotation(s, v, r):
    # This source is locked to the sodium D line for the sugar calibration.
    from .bench_scenes import wavelength_colour
    s.colour = wavelength_colour(589)
    s.scene.update(wavelength=589, beam_color=s.colour)
    sample = int(v["sample"])
    mirror = bool(v["mirror"])
    source, pol, splitter, cell = -3.14, -2.34, -1.30, .27
    length = .70 + .33*v["length"]
    s.part("laser", source, "589 nm 单色光源")
    s.part("polarizer", pol, "起偏器", radius=.31, angle=0)
    _axis(s, pol-.08, 0., .28, colour=METAL)
    s.part("cell", cell, SAMPLES[sample], length=length, width=.62, height=.61)
    if sample == FARADAY:
        _magnet(s, cell, length, v["field"])
    forward, output = rotations(v)
    _axis(s, cell + length/2 + .24, forward, .41)
    power = float(polarimeter_power(v, v["analyzer"]))
    s.beam(source, pol, radius=.043)
    if not mirror:
        analyzer = (1.92, 0., HEIGHT)
        detector = (3.20, 0., HEIGHT)
        s.beam(pol, analyzer, radius=.045)
        _analyzer(s, analyzer, v)
        s.beam(analyzer, detector, power, radius=.045)
        s.screen(detector, r.panels[0], "消光相机", width=1.00, height=1.)
    else:
        end = (2.48, 0., HEIGHT)
        analyzer = (splitter, 1.00, HEIGHT)
        detector = (splitter, 2.13, HEIGHT)
        s.part("splitter", splitter, "返回取样片", yaw=45, width=.71, height=.65)
        s.part("mirror", end, "法向回程镜", radius=.46)
        s.beam(pol, splitter, radius=.044)
        s.beam(splitter, end, .5, radius=.042)
        s.beam(end, splitter, .5, radius=.042)
        _axis(s, (splitter + cell-length/2)/2, output, .39, colour="#b9d6e2")
        s.beam(splitter, analyzer, .25, radius=.044)
        _analyzer(s, analyzer, v, yaw=90)
        s.beam(analyzer, detector, .25*power, radius=.044)
        s.screen(detector, r.panels[0], "返回光相机", width=.92, height=.92, yaw=90)
    return "样品后淡金线为首程偏振。回程时，样品前蓝线为返回偏振。拖动检偏器边缘可寻找消光位置。"


def lcdpixel(s, v, r):
    # Bench is rebuilt from the current result: a programmed electrode can
    # have a different drive from the voltage waiting at the write control.
    voltage = r.trace.marker
    source, pol, cell, analyzer, screen = -3.06, -2.14, -.24, 1.51, 3.06
    length = 1.3 + .12 * (v["thickness"]-3)
    begin = cell-length/2
    s.part("source", source, "单色背光", radius=.26)
    s.part("polarizer", pol, "起偏器", angle=0, radius=.34)
    _axis(s, pol-.08, 0., .3, colour=METAL)
    s.part("cell", cell, "扭曲液晶盒", length=length, width=.71, height=.72)
    # The entrance and exit faces stand for the glass plates and ITO electrodes.
    for end in (begin, begin+length):
        s.part("marker", (end, -.40, HEIGHT-.30), "", radius=.057, tone="#a7a6a1")
        s.path([(end, -.40, HEIGHT-.30), (end, -.61, HEIGHT-.38), (end, -.61, .42)],
               "#a89d86", width=1.8)
    select = round(v["depth"] * LAYERS / 100)
    indices = set(range(0, LAYERS+1, 8)) | {select}
    for i in sorted(indices):
        phi, tilt = director(FACES[i], voltage)
        axis = np.array([np.sin(tilt), np.cos(tilt)*np.cos(phi), np.cos(tilt)*np.sin(phi)])
        centre = np.array([begin+length*FACES[i], 0., HEIGHT+.04])
        size = .27 if i == select else .20
        s.path((centre-size*axis, centre+size*axis), "#fbefc6" if i == select else METAL,
               width=3.1 if i == select else 1.65)
    marker = (begin+length*FACES[select], -.42, HEIGHT+.40)
    s.part("marker", marker, "显微取样层", radius=.048, tone="#e8dbad")
    s.scene.setdefault("handles", []).append(("depth", marker, (length/100, 0., 0.)))
    # The exit field is shown in its own transverse plane immediately before analysis.
    field = lcd_layers(voltage, v["w"], v["thickness"])[-1]
    ey, ez = np.real(field[:, None] * np.exp(-1j*np.linspace(0, 2*np.pi, 89)))
    s.path(np.column_stack((np.full(ey.size, 1.0), .34*ey, HEIGHT+.34*ez)), FIELD, width=1.8)
    angle = 0 if v["analyzer"] else 90
    s.part("polarizer", analyzer, "检偏器", angle=angle, radius=.35)
    _axis(s, analyzer-.08, angle, .31, colour=METAL)
    s.screen(screen, r.panels[0], "像素相机", width=1.28, height=1.28)
    s.beam(source, pol, radius=.048)
    s.beam(pol, analyzer, radius=.042)
    # Beam is the mean brightness over active pixel apertures. The texture
    # independently retains every pixel, including the opaque electrode edges.
    power = np.mean(r.panels[0].data[PITCH//2::PITCH, PITCH//2::PITCH])
    s.beam(analyzer, screen, power, radius=.052, spread=.12)
    return "液晶盒按厚度放大，细杆为分子指向。拖动取样层可重建层内偏振，金色轨迹为盒外出射电场。"


SCENES = {"rotation": rotation, "lcdpixel": lcdpixel}
