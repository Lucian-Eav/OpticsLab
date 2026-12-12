"""Geometry and optical readouts for the native three-dimensional bench.

World dimensions describe a tabletop layout. Numerical detector textures come
from the experiment solution; micrometre displacements and apertures are enlarged
to keep them visible. Image row zero is the top of a receiver.
"""

from functools import lru_cache

import numpy as np

from ..experiments.interfaces import coefficients
from .wave_benches import SCENES as WAVE_SCENES
from .measure_benches import SCENES as MEASURE_SCENES
from .nearfield_benches import SCENES as NEARFIELD_SCENES
from .film_benches import SCENES as FILM_SCENES
from .coherence_benches import SCENES as COHERENCE_SCENES
from .surface_benches import SCENES as SURFACE_SCENES
from .spectral_benches import SCENES as SPECTRAL_SCENES
from .heterodyne_bench import SCENES as HETERODYNE_SCENES
from .aperture_benches import SCENES as APERTURE_SCENES
from .propagation_benches import SCENES as PROPAGATION_SCENES
from .imaging_benches import SCENES as IMAGING_SCENES
from .holography_bench import SCENES as HOLOGRAPHY_SCENES
from .vector_light_view import SCENES as VECTOR_SCENES
from .crystal_workbenches import SCENES as CRYSTAL_SCENES
from .polar_measure_benches import SCENES as POLARMETER_SCENES
from .active_polar_benches import SCENES as ACTIVE_POLAR_SCENES
from ..polar_catalog import FIXED_NM
from .guide_benches import SCENES as GUIDE_SCENES
from .geometric_benches import SCENES as GEOMETRIC_SCENES
from .gaussian_laser_benches import SCENES as GAUSSIAN_LASER_SCENES
from .resonance_benches import SCENES as RESONANCE_SCENES
from .light_matter_pack2_benches import SCENES as LIGHT_MATTER_PACK2_SCENES
from .dispersion_pack2_benches import SCENES as DISPERSION_PACK2_SCENES
from .fourier_polar_pack3_benches import SCENES as FOURIER_POLAR_PACK3_SCENES
from .instruments_pack3_benches import SCENES as INSTRUMENTS_PACK3_SCENES


AXIS = 1.25
ANNOTATION = "#dedede"
FALSE_COLOUR = "#f3f3f3"


def wavelength_colour(wavelength):
    """Approximate display hue for a visible monochromatic source."""
    if wavelength is None or not 380 <= wavelength <= 740:
        return FALSE_COLOUR
    anchors = (380, 415, 440, 465, 490, 510, 532, 555, 580, 600, 625, 655, 700, 740)
    colours = np.array(
        (
            (120, 28, 220),
            (112, 47, 255),
            (71, 73, 255),
            (53, 113, 255),
            (25, 226, 245),
            (30, 250, 143),
            (94, 255, 52),
            (181, 255, 30),
            (255, 226, 27),
            (255, 146, 31),
            (255, 66, 43),
            (255, 34, 49),
            (236, 22, 44),
            (178, 16, 39),
        )
    )
    rgb = [round(np.interp(wavelength, anchors, c)) for c in colours.T]
    return "#{:02x}{:02x}{:02x}".format(*rgb)


def _xyz(pos):
    if isinstance(pos, (int, float, np.number)):
        return (float(pos), 0.0, AXIS)
    return tuple(map(float, pos))


def _texture(intensity, colour):
    # Relative irradiance in linear units, with a display transfer and an
    # ambient black level supplied by the material of the receiver.
    floor = 12
    peak = np.array([int(colour[i : i + 2], 16) for i in (1, 3, 5)])
    linear = np.clip(intensity, 0, 1)
    display = np.where(
        linear <= 0.0031308, 12.92 * linear, 1.055 * linear ** (1 / 2.4) - 0.055
    )
    return np.ascontiguousarray(
        np.rint(floor + display[..., None] * (peak - floor)).astype("uint8")
    )


@lru_cache(maxsize=1)
def _spot():
    y, x = np.ogrid[-1:1:97j, -1:1:145j]
    return np.exp(-((x / 0.17) ** 2 + (y / 0.25) ** 2) * 2)


def _detector_texture(panel, colour, width, height):
    """Map physical coordinates to the receiver with square scene pixels."""
    source = panel.data
    colour_image = panel.palette == "rgb"
    pixel_w = 399
    pixel_h = max(60, round(pixel_w * height / width))
    sx = panel.xlim[1] - panel.xlim[0]
    sy = panel.ylim[1] - panel.ylim[0]
    # Use the full detector width, and preserve circles rather than stretching
    # the sampled region to fit the height of the instrument.
    dx = np.linspace(0, source.shape[1] - 1, pixel_w)
    dy = (
        0.5
        * (source.shape[0] - 1)
        * (1 + np.linspace(1, -1, pixel_h) * sx / sy * height / width)
    )
    y0 = np.clip(dy, 0, source.shape[0] - 1)
    xa = dx.astype(int)
    xb = np.minimum(xa + 1, source.shape[1] - 1)
    ya = y0.astype(int)
    yb = np.minimum(ya + 1, source.shape[0] - 1)
    fx, fy = dx - xa, (y0 - ya)[:, None]
    if colour_image:
        fx = fx[:, None]
        fy = fy[..., None]
    low = source[ya[:, None], xa] * (1 - fx) + source[ya[:, None], xb] * fx
    high = source[yb[:, None], xa] * (1 - fx) + source[yb[:, None], xb] * fx
    values = low * (1 - fy) + high * fy
    values[(dy < 0) | (dy > source.shape[0] - 1)] = 0
    if colour_image:
        from .sampling import srgb_bytes
        return srgb_bytes(values)
    return _texture(values, colour)


class _Layout:
    def __init__(self, wavelength):
        self.colour = wavelength_colour(wavelength)
        self.parts = []
        self.beams = []
        self.paths = []
        self.scene = dict(
            parts=self.parts,
            beams=self.beams,
            paths=self.paths,
            wavelength=(
                wavelength
                if wavelength is not None and 380 <= wavelength <= 740
                else None
            ),
            beam_color=self.colour,
        )

    def part(self, kind, pos, label="", **shape):
        self.parts.append(dict(kind=kind, pos=_xyz(pos), label=label, **shape))

    def beam(self, start, end, power=1, **shape):
        power = float(np.clip(power, 0, 1))
        if power > 1e-10 and np.linalg.norm(np.subtract(_xyz(start), _xyz(end))) > 1e-8:
            self.beams.append(dict(a=_xyz(start), b=_xyz(end), power=power, **shape))

    def path(self, points, colour=None, power=1, **style):
        self.paths.append(
            dict(
                points=np.asarray(points, dtype=float),
                color=colour or self.colour,
                power=float(np.clip(power, 0, 1)),
                **style
            )
        )

    def detector(self, pos, power, label="探测器", **shape):
        self.part(
            "detector",
            pos,
            label,
            texture=_texture(_spot() * power, self.colour),
            **shape
        )

    def screen(self, pos, panel, label="观察屏", width=2.75, height=1.52, **shape):
        self.part(
            "screen",
            pos,
            label,
            width=width,
            height=height,
            texture=_detector_texture(panel, self.colour, width, height),
            **shape
        )


def _double(s, v, r):
    split = -0.47
    receiver = 2.25 + 1.20 * (v["z"] - 0.6) / 1.8
    spacing = 0.19 + 0.72 * (v["d"] - 0.12) / 0.48
    width = spacing * v["a"] / v["d"]
    s.part("laser", -2.9, "激光器")
    s.part(
        "slit",
        split,
        "双缝片",
        count=2,
        gap=spacing,
        opening=width,
        width=1.42,
        height=1.25,
    )
    s.screen(receiver, r.panels[0], "接收屏", width=2.92, height=1.45)
    s.beam(-2.9, split, radius=0.035, spread=0.29)
    for sign, power in ((-1, 1), (1, v["ratio"])):
        s.beam(
            (split + 0.02, sign * spacing / 2, AXIS),
            (receiver - 0.02, 0, AXIS),
            power,
            radius=0.032,
            spread=0.58,
        )
    return "屏面：远场光强　·　缝宽与缝距已放大"


def _michelson(s, v, r):
    splitter = (0, 0, AXIS)
    mirror = (2.10 + 0.25 * v["move"], 0, AXIS)
    fixed = (0, -1.66, AXIS)
    screen = (0, 1.82, AXIS)
    s.part("laser", -3.00, "激光器")
    s.part("splitter", splitter, "分束镜", yaw=45)
    s.part("mirror", mirror, "移动镜", yaw=v["tilt"] * 0.001 * 180 / np.pi)
    s.part("mirror", fixed, "参考镜", yaw=90)
    s.screen(screen, r.panels[0], "观察屏", width=2.06, height=1.28, yaw=90)
    s.beam(-3, splitter)
    # Recombined output exits the fourth port; duplicate forward and return
    # paths permit the renderer to animate the round trip.
    for end in (mirror, fixed):
        s.beam(splitter, end, 0.5)
        s.beam(end, splitter, 0.5)
    s.beam(splitter, screen, 0.5, radius=0.035, spread=0.29)
    return "镜架位移已放大　·　条纹按往返光程差计算"


def _newton(s, v, r):
    splitter = (-0.18, 0, AXIS)
    lens = (2.15, 0, AXIS)
    screen = (-0.18, 1.80, AXIS)
    s.part("laser", -3.10, "照明")
    s.part("splitter", splitter, "分束镜", yaw=45)
    s.part("lens", lens, "平凸透镜", width=1.50, height=1.50)
    glass = 2.30 + 0.10 * v["gap"]
    s.part("sample", glass, "玻璃平板", width=1.35, height=1.25)
    s.screen(screen, r.panels[0], "反射像", width=2.35, height=1.48, yaw=90)
    s.beam(-3.1, splitter)
    s.beam(splitter, lens, 0.5, radius=0.10, spread=0.35)
    s.beam(lens, glass, 0.42, radius=0.30, spread=0.30)
    s.beam(lens, splitter, 0.25)
    s.beam(splitter, screen, 0.20, radius=0.05, spread=0.30)
    return "屏面：反射光强　·　空气隙厚度已放大"


def _fp(s, v, r):
    s.part("laser", -3.05, "扩展照明")
    s.part(
        "etalon",
        -0.85,
        "平行反射镜",
        separation=0.15 + v["gap"] * 0.75,
        width=1.48,
        height=1.34,
    )
    s.part("lens", 1.05, "会聚透镜", width=1.45, height=1.45)
    s.screen(3.12, r.panels[0], "焦平面", width=2.44, height=1.58)
    s.beam(-3.05, -0.85, radius=0.04, spread=0.36)
    s.beam(-0.85, 1.05, radius=0.33, spread=0.40)
    s.beam(1.05, 3.12, radius=0.35, spread=0.46)
    return "屏面：各倾角透射光在焦平面上的强度"


def _fresnel(s, v, r):
    pos = 1.4 + 1.92 * np.log(v["z"] / 15) / np.log(120)
    s.part("laser", -3.0, "单色光源")
    s.part(
        "slit",
        -0.96,
        "单缝",
        count=1,
        opening=0.06 + 0.38 * v["a"] / 0.8,
        width=1.55,
        height=1.38,
    )
    s.screen(pos, r.panels[0], "移动屏")
    s.beam(-3, -0.96, radius=0.045, spread=0.27)
    s.beam(-0.96, pos, radius=0.035, spread=0.55)
    return "屏面按当前峰值归一化　·　传播距离已压缩"


def _grating(s, v, r):
    count = int(v["count"])
    period = min(0.17, 1.08 / max(1, count)) * (0.65 + 0.35 * v["d"] / 35)
    s.part("laser", -3.15, "单色光源")
    s.part(
        "grating",
        -1.02,
        "透射光栅",
        count=count,
        gap=period,
        opening=period * v["a"] / v["d"],
    )
    s.part("lens", 1.17, "傅里叶透镜")
    s.screen(3.23, r.panels[0], "焦平面", width=2.64, height=1.35)
    s.beam(-3.15, -1.02, radius=0.055, spread=0.25)
    lam = v["w"] * 0.001
    for m in (-1, 0, 1):
        if count == 1 and m != 0:
            continue
        dy = m * (2.19 * np.tan(np.arcsin(lam / v["d"]))) * 4
        envelope = np.sinc(m * v["a"] / v["d"]) ** 2
        s.beam(-1.02, (1.17, dy, AXIS), envelope, radius=0.065)
        s.beam((1.17, dy, AXIS), (3.23, dy * 1.55, AXIS), envelope, radius=0.075)
    return "光迹：零级" if count == 1 else "光迹：零级与 ±1 级　·　角度间隔已放大"


def _airy(s, v, r):
    half = 0.48 * v["s"] / 6
    for i in (-1, 1):
        pos = (-2.73, i * half, AXIS)
        s.part("source", pos, "双点光源" if i == 1 else "", radius=0.13)
        s.beam(pos, -0.17, 0.5, radius=0.025, spread=0.13 + v["na"] * 0.50)
        s.beam(
            -0.17, (3, -i * half, AXIS), 0.5, radius=0.14 + v["na"] * 0.50, spread=0.06
        )
    s.part(
        "lens",
        -0.17,
        "成像物镜",
        width=0.76 + 1.45 * v["na"],
        height=0.76 + 1.45 * v["na"],
    )
    s.screen(3, r.panels[0], "像面")
    return "屏面：两个非相干点源的像面光强"


def _abbe(s, v, r):
    obj, l1, freq, l2, img = -2.29, -0.98, 0.33, 1.64, 2.95
    s.part("laser", -3.24, "照明")
    s.part(
        "grating",
        obj,
        "网格物体",
        count=int(v["cycles"]),
        gap=0.85 / v["cycles"],
        opening=0.42 / v["cycles"],
        texture=_texture(r.panels[0].data[::-1], s.colour),
    )
    s.part("lens", l1, "透镜 L₁")
    s.part(
        "filter",
        freq,
        "频谱光阑",
        texture=_texture(r.panels[1].data[::-1], s.colour),
        width=0.90,
        height=0.90,
        angle=90 if v["mask"] == 2 else 0,
    )
    s.part("lens", l2, "透镜 L₂")
    s.screen(img, r.panels[2], "重建像", width=1.58, height=1.58)
    # Recover the common intensity scale from the absolute centre line supplied
    # by the solver instead of implementing a second copy of the Fourier masks.
    norm_image = r.panels[2].data
    centre_peak = norm_image[0].max()
    peak = r.trace.curves[0][1].max() / centre_peak if centre_peak > 1e-12 else 0
    transmission = np.mean(norm_image) * peak / np.mean(r.panels[0].data)
    for a, b, p, start, end in (
        (-3.24, obj, 1, 0.03, 0.28),
        (obj, l1, 1, 0.17, 0.36),
        (l1, freq, 1, 0.36, 0.09),
        (freq, l2, transmission, 0.09, 0.36),
        (l2, img, transmission, 0.36, 0.22),
    ):
        s.beam(a, b, p, radius=start, spread=end)
    return "中间面：空间频谱　·　像面：重建像的归一化强度"


def _wave(s, v, r):
    # Use the phase advance read by the current solver to anchor a slow sequence
    # of constant-phase surfaces. Scale λ equally along each spatial direction.
    phase = v["phase"] / 360
    lam = v["w"] / 1000
    if v["shape"] == 1:
        source = np.array([-2.32, 0, AXIS])
        s.part("source", source, "点光源")
        for i in range(1, 7):
            radius = (i + phase) * lam * 1.22
            # Sections of spherical wavefronts limited to the forward cone.
            u = np.linspace(-0.58, 0.58, 39)
            s.path(
                np.c_[
                    source[0] + radius * np.cos(u),
                    radius * np.sin(u),
                    np.full_like(u, AXIS),
                ],
                width=1.6,
            )
            s.path(
                np.c_[
                    source[0] + radius * np.cos(0.45 * u),
                    np.zeros_like(u),
                    AXIS + radius * np.sin(0.45 * u),
                ],
                width=1.2,
            )
        s.beam(source, (2.45, 0, AXIS), 0.42, spread=0.7)
    else:
        direction = np.array(
            [np.cos(np.deg2rad(v["angle"])), np.sin(np.deg2rad(v["angle"])), 0]
        )
        across = np.array([-direction[1], direction[0], 0])
        midpoint = np.array([-0.15, 0, AXIS])
        length = min(5.5, 2.70 / max(0.01, abs(direction[1])))
        start = midpoint - 0.5 * length * direction
        end = midpoint + 0.5 * length * direction
        s.part("laser", start, "准直光源", yaw=v["angle"])
        s.beam(start, end, 0.5, radius=0.15, spread=0.22)
        u = np.linspace(0, 2 * np.pi, 53)
        for i in range(15):
            dist = (i + phase + 0.4) * lam
            if dist > length:
                break
            c = start + dist * direction
            pts = (
                c[None, :]
                + 0.46 * np.cos(u[:, None]) * across
                + np.c_[np.zeros_like(u), np.zeros_like(u), 0.46 * np.sin(u)]
            )
            s.path(pts, width=1.4)
    return "轮廓线：等相位面　·　波长与时间已放大"


def _material(s, v, r):
    # At a given depth, the squared oscillation envelope is the relative
    # intensity, independent of the phase of that particular time sample.
    attenuation = np.max(abs(r.panels[0].data[:, -1])) ** 2
    s.part("laser", -2.98, "可调频光源")
    s.part("cell", -0.30, "吸收介质", width=1.20, height=1.30, length=1.48)
    s.detector(2.92, attenuation, "透射探头")
    s.beam(-2.98, -1.04, radius=0.05)
    for i, decay in enumerate(np.geomspace(1, max(attenuation, 1e-24), 11)[:-1]):
        s.beam(-1.04 + i * 0.148, -1.04 + (i + 1) * 0.148, decay, radius=0.053)
    s.beam(0.44, 2.92, attenuation, radius=0.052)
    return "样品厚度 3λ₀　·　频率以共振频率为单位　·　光色为示意"


def _scattering(s, v, r):
    s.part("laser", -2.95, "非偏振照明")
    s.part("cell", 0, "小球样品", width=0.82, height=1.07)
    s.beam(-2.95, 0)
    power = np.interp(v["w"], r.trace.x, r.trace.curves[0][1])
    reference_max = (16 / 12) ** 6 * (532 / 420) ** 4
    # Use a common instrument gain so radius and wavelength changes remain visible.
    for angle, length in (
        (0, 2.7),
        (45, 2.0),
        (90, 1.65),
        (135, 2.0),
        (-45, 2.1),
        (-90, 1.65),
        (-135, 1.95),
    ):
        rad = np.deg2rad(angle)
        end = (length * np.cos(rad), length * np.sin(rad), AXIS)
        fraction = power / reference_max * (1 + np.cos(rad) ** 2) / 2
        s.beam(0, end, fraction, radius=0.035, spread=0.07)
        if angle == 90:
            s.detector(end, fraction, "侧向散射", yaw=angle)
    return "光迹：散射取样方向　·　散射亮度采用固定增益"


def _interface(s, v, r):
    theta = np.deg2rad(v["angle"])
    yaw = v["angle"]
    # Rotate the interface, keeping input fixed and avoiding an off-table source.
    normal = np.array([np.cos(theta), np.sin(theta)])
    tangent = np.array([np.sin(theta), -np.cos(theta)])
    rcoef, _, ct = coefficients(theta, v["n1"], v["n2"], v["pol"])
    reflect = float(np.abs(rcoef) ** 2)

    def edge(vector):
        width = 2.9 if vector[0] > 0 else 2.4
        length = min(
            width / max(abs(vector[0]), 1e-12), 1.7 / max(abs(vector[1]), 1e-12)
        )
        return (*list(length * vector), AXIS)

    s.part("laser", -3.02, "激光器")
    s.part("sample", 0, "介质界面", yaw=yaw, width=1.44, height=1.40)
    s.beam(-3.02, 0)
    bounce = np.array([1.0, 0.0]) - 2 * np.cos(theta) * normal
    dest = edge(bounce)
    s.beam(0, dest, reflect, radius=0.055)
    if ct.imag == 0:
        outgoing = ct.real * normal + (v["n1"] / v["n2"]) * np.sin(theta) * tangent
        dest = edge(outgoing)
        s.beam(0, dest, 1 - reflect, radius=0.065)
        s.detector(
            dest,
            1 - reflect,
            "透射探头",
            yaw=float(np.rad2deg(np.arctan2(*outgoing[::-1]))),
        )
    return "光迹：入射、反射与折射　·　倏逝场见定量分析"


def _film(s, v, r):
    reflect = np.interp(v["w"], r.trace.x, r.trace.curves[0][1])
    splitter = (-0.84, 0, AXIS)
    probe = (-0.84, -1.65, AXIS)
    sample = (1.10, 0, AXIS)
    s.part("laser", -3.05, "光源")
    s.part("splitter", splitter, "取样分束镜", yaw=-45)
    s.part("sample", sample, "镀膜玻璃", width=1.35, height=1.30)
    s.detector(probe, reflect, "反射探头", yaw=-90)
    s.detector(3.25, 1 - reflect, "透射探头")
    s.beam(-3.05, splitter)
    s.beam(splitter, sample, 0.5)
    s.beam(sample, splitter, reflect * 0.5)
    s.beam(splitter, probe, reflect * 0.25)
    s.beam(sample, 3.25, (1 - reflect) * 0.5)
    return "正入射　·　反射与透射探头亮度均以入射功率为基准"


def _waveplate(s, v, r):
    trans = np.interp(v["analyzer"], r.trace.x, r.trace.curves[0][1])
    s.part("laser", -3.06, "线偏振光")
    s.part("waveplate", -1.30, "波片", angle=v["axis"], width=1.36, height=1.36)
    s.part("polarizer", 1.50, "检偏器", angle=v["analyzer"], width=1.36, height=1.36)
    s.detector(3.16, trans, "功率探头")
    s.beam(-3.06, -1.30)
    s.beam(-1.30, 1.50)
    s.beam(1.50, 3.16, trans)
    # Drawing the actual Jones-vector trajectory in transverse coordinates.
    ey, ez, _ = r.panels[0].paths[0]
    ey_tip, ez_tip, _ = r.panels[0].paths[1]
    for x in (-0.36, 0.55):
        s.path(
            np.c_[
                np.full_like(ey, x), 0.45 * np.asarray(ey), AXIS + 0.45 * np.asarray(ez)
            ],
            width=1.65,
        )
        s.path(
            np.c_[[x, x], 0.45 * np.array(ey_tip), AXIS + 0.45 * np.array(ez_tip)],
            ANNOTATION,
            width=2.2,
        )
    return "椭圆与箭线：横向电场　·　探头：检偏后的相对功率"


def _crystal(s, v, r):
    # At normal incidence k stays fixed; the energy direction of the
    # extraordinary ray walks off INSIDE the crystal and emerges parallel.
    theta = np.deg2rad(v["theta"])
    polar = np.arctan2(v["no"] ** 2 * np.sin(theta), v["ne"] ** 2 * np.cos(theta))
    shift = 1.46 * np.tan(polar - theta)
    s.part("laser", -2.98, "准直光源")
    s.part(
        "crystal", 0, "单轴晶体", angle=v["theta"], width=1.40, height=1.30, length=1.46
    )
    s.beam(-2.98, -0.73)
    s.beam(-0.73, 0.73, 0.5)
    s.beam(-0.73, (0.73, shift, AXIS), 0.5)
    s.beam(0.73, 2.98, 0.5)
    s.beam((0.73, shift, AXIS), (2.98, shift, AXIS), 0.5)
    coord = np.linspace(-0.84, 0.84, 181)
    X, Y = np.meshgrid(coord, coord)
    spots = 0.5 * np.exp(-((X / 0.08) ** 2 + (Y / 0.08) ** 2)) + 0.5 * np.exp(
        -(((X - shift) / 0.08) ** 2 + (Y / 0.08) ** 2)
    )
    s.part(
        "screen",
        2.98,
        "出射光斑",
        width=1.68,
        height=1.68,
        texture=_texture(spots[::-1], s.colour),
    )
    return "o 光与 e 光等强　·　光斑宽度与位移为示意"


def _slab(s, v, r):
    field = r.trace.curves[0][1]
    intensity = field**2
    supported = np.max(intensity) > 0
    s.part("laser", -3.08, "模式激励")
    s.part(
        "chip", -0.03, "平板波导", length=3.48, width=1.42, height=0.16 + 0.11 * v["d"]
    )
    texture = np.broadcast_to(intensity[:, None], (len(field), 151))[::-1]
    s.part(
        "screen",
        3.08,
        "出射端模式像",
        width=1.44,
        height=1.57,
        texture=_texture(texture, s.colour),
    )
    s.beam(-3.08, -1.77)
    if supported:
        s.beam(1.71, 3.08, 0.75, radius=0.10, spread=0.23)
        s.path([(-1.77, 0, AXIS + 0.06), (1.71, 0, AXIS + 0.06)], flow=True, width=2)
    return "出射端：模场强度 |E|²　·　白色表示红外光"


def _coupler(s, v, r):
    z = r.trace.x
    z_end = z[-1]
    s.part("laser", -3.07, "端面耦入")
    s.part("chip", 0, "定向耦合芯片", length=3.85, width=1.45, height=0.20)
    centre_z = AXIS + 0.07
    s.beam(-3.07, (-1.90, 0.19, centre_z), radius=0.055)
    for index, (label, profile) in enumerate(r.trace.curves):
        sign = 1 if index == 0 else -1
        dy = sign * 0.19
        s.path([(-1.9, dy, centre_z), (1.9, dy, centre_z)], "#686868", width=3)
        for left, right in zip(
            np.linspace(0, z_end, 22)[:-1], np.linspace(0, z_end, 22)[1:]
        ):
            power = np.interp((left + right) / 2, z, profile)
            if power > 0.015:
                s.path(
                    [
                        (-1.9 + 3.8 * left / z_end, dy, centre_z + 0.012),
                        (-1.9 + 3.8 * right / z_end, dy, centre_z + 0.012),
                    ],
                    width=2.4,
                    power=power,
                )
        end = (3, sign * 0.88, AXIS)
        s.beam((1.90, dy, centre_z), end, profile[-1], radius=0.042)
        s.detector(end, profile[-1], "端口 " + str(index + 1), width=0.71, height=0.67)
    return "波导亮度：沿程功率　·　横向间距已放大"


def _ring(s, v, r):
    bus = -0.49
    radius = 0.30 + 0.48 * (v["r"] - 15) / 65
    track_z = AXIS + 0.075
    through = float(np.interp(v["f"], r.trace.x, r.trace.curves[0][1]))
    internal = float(np.interp(v["f"], r.trace.x, r.trace.curves[1][1]))
    s.part("laser", (-3.04, bus, track_z), "可调谐光源")
    s.part("chip", 0, "微环芯片", length=3.72, width=2.25, height=0.24)
    s.detector((3.05, bus, AXIS), through, "直通端")
    angle = np.linspace(0, 2 * np.pi, 101)
    ring = np.c_[
        radius * np.cos(angle),
        bus + 0.07 + radius + radius * np.sin(angle),
        np.full_like(angle, track_z),
    ]
    s.path(ring, "#686868", width=4)
    if internal > 0.001:
        s.path(ring, width=2.6, power=internal, flow=True)
    s.path([(-1.86, bus, track_z), (1.86, bus, track_z)], "#686868", width=4)
    s.path([(-1.86, bus, track_z), (0, bus, track_z)], width=2.5, flow=True)
    if through > 0.001:
        s.path(
            [(0, bus, track_z), (1.86, bus, track_z)],
            width=2.5,
            power=through,
            flow=True,
        )
    s.beam((-3.04, bus, track_z), (-1.86, bus, track_z))
    s.beam((1.86, bus, track_z), (3.05, bus, AXIS), through)
    return "直通端：透过率　·　环内亮度以共振峰值为基准"


_SCENES = {
    **GEOMETRIC_SCENES, **GAUSSIAN_LASER_SCENES,
    **VECTOR_SCENES, **CRYSTAL_SCENES, **POLARMETER_SCENES, **ACTIVE_POLAR_SCENES,
    **APERTURE_SCENES, **PROPAGATION_SCENES, **IMAGING_SCENES, **HOLOGRAPHY_SCENES,
    **COHERENCE_SCENES, **SURFACE_SCENES, **SPECTRAL_SCENES, **HETERODYNE_SCENES,
    **WAVE_SCENES,
    **MEASURE_SCENES,
    **NEARFIELD_SCENES,
    **FILM_SCENES,
    "double": _double,
    "michelson": _michelson,
    "newton": _newton,
    "fp": _fp,
    "fresnel": _fresnel,
    "grating": _grating,
    "airy": _airy,
    "abbe": _abbe,
    "wave": _wave,
    "material": _material,
    "rayleigh": _scattering,
    "interface": _interface,
    "film": _film,
    "waveplate": _waveplate,
    "crystal": _crystal,
    **GUIDE_SCENES, **RESONANCE_SCENES,
    **LIGHT_MATTER_PACK2_SCENES, **DISPERSION_PACK2_SCENES,
    **INSTRUMENTS_PACK3_SCENES, **FOURIER_POLAR_PACK3_SCENES,
}


def scene_for(key, params, result):
    """Describe one optical arrangement for the renderer without importing Qt."""
    scene = _Layout(params.get("w", FIXED_NM.get(key)))
    scene.scene["caption"] = _SCENES[key](scene, params, result)
    return scene.scene
