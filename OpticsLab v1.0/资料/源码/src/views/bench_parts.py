"""Machined optical hardware for the native viewport. Coordinates are in bench units."""

from dataclasses import dataclass
from functools import lru_cache
import math

import numpy as np
from PyQt5.QtGui import QColor, QImage, QPainter, QPen
from PyQt5.QtCore import QRectF, Qt


@dataclass
class Surface:
    vertices: np.ndarray
    normal: np.ndarray
    rgb: tuple
    alpha: int
    gloss: float
    double: bool
    image: QImage | None
    reflective: bool


def rgb_image(rgb):
    a = np.ascontiguousarray(rgb, dtype=np.uint8)
    h, w = a.shape[:2]
    return QImage(a.data, w, h, a.strides[0], QImage.Format_RGB888).copy()


@lru_cache(maxsize=24)
def _circle(n):
    angle = np.linspace(0, 2 * np.pi, n, endpoint=False)
    return np.column_stack((np.cos(angle), np.sin(angle)))


@lru_cache(maxsize=128)
def _rgb(color):
    return QColor(color).getRgb()[:3]


class Mesh:
    def __init__(self, part):
        self.surfaces = []
        self.origin = np.asarray(part["pos"], float)
        angle = math.radians(part.get("yaw", 0))
        c, s = math.cos(angle), math.sin(angle)
        self.rotation = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])

    def faces(
        self,
        polygons,
        color,
        alpha=255,
        gloss=0.45,
        double=False,
        image=None,
        reflective=False,
    ):
        vertices = np.asarray(polygons, float) @ self.rotation.T + self.origin
        # Newell normals also work for rounded end caps, where three consecutive
        # vertices may lie on a straight section of the perimeter.
        normals = np.cross(
            vertices - vertices[:, :1], np.roll(vertices, -1, axis=1) - vertices[:, :1]
        ).sum(axis=1)
        lengths = np.linalg.norm(normals, axis=1)
        valid = lengths > 1e-9
        normals[valid] /= lengths[valid, None]
        rgb = _rgb(color)
        self.surfaces.extend(
            Surface(p, n, rgb, alpha, gloss, double, image, reflective)
            for p, n, keep in zip(vertices, normals, valid)
            if keep
        )

    def face(self, points, color, **surface):
        self.faces([points], color, **surface)

    def join(self, first, second, color, **surface):
        self.faces(
            np.stack(
                [
                    first,
                    np.roll(first, -1, axis=0),
                    np.roll(second, -1, axis=0),
                    second,
                ],
                axis=1,
            ),
            color,
            **surface
        )

    @staticmethod
    def ring(center, axis, cross_section, axial):
        # The axis and two radial coordinates form a right-handed local frame.
        plane = np.column_stack((np.full(len(cross_section), axial), cross_section))
        return plane[:, [(i - axis) % 3 for i in range(3)]] + center

    def turned(
        self, center, axis, profile, color, n=24, ends=True, flutes=False, **surface
    ):
        """Revolve an ordered list of (axial coordinate, radius) along X/Y/Z.

        Repeated axial coordinates form true annular shoulders. Reverse-radius
        sections describe glass curvatures, retaining lips and socket recesses.
        """
        circle = _circle(n)
        if flutes:
            circle = circle * np.where(np.arange(n)[:, None] % 2, 1.0, 0.915)
        rings = [self.ring(center, axis, circle * r, a) for a, r in profile]
        for a, b in zip(rings, rings[1:]):
            self.join(a, b, color, **surface)
        if ends:
            self.face(rings[0][::-1], color, **surface)
            self.face(rings[-1], color, **surface)

    def plate(
        self,
        center,
        axis,
        size,
        depth,
        radius,
        color,
        bevel=0.018,
        ends=True,
        **surface
    ):
        """Rounded rectangle with a machined bevel around both perimeter edges."""
        w, h = np.asarray(size) / 2
        r = min(radius, w * 0.85, h * 0.85)
        bevel = min(bevel, depth / 3, r / 2)
        arcs = np.array([(np.cos(t), np.sin(t)) for t in np.linspace(0, np.pi / 2, 4)])
        section = np.concatenate(
            [
                arcs @ np.linalg.matrix_power(np.array([[0.0, 1.0], [-1.0, 0.0]]), side)
                for side in range(4)
            ]
        )
        corners = np.repeat(
            [[w - r, h - r], [-w + r, h - r], [-w + r, -h + r], [w - r, -h + r]],
            4,
            axis=0,
        )
        rings = [
            self.ring(center, axis, corners + section * (r - inset), axial)
            for axial, inset in [
                (-depth / 2, bevel),
                (-depth / 2 + bevel, 0),
                (depth / 2 - bevel, 0),
                (depth / 2, bevel),
            ]
        ]
        for a, b in zip(rings, rings[1:]):
            self.join(a, b, color, **surface)
        if ends:
            self.face(rings[0][::-1], color, **surface)
            self.face(rings[-1], color, **surface)

    def face_image(self, x, w, h, image):
        self.face(
            [
                (x, w / 2, h / 2),
                (x, -w / 2, h / 2),
                (x, -w / 2, -h / 2),
                (x, w / 2, -h / 2),
            ],
            "#171717",
            double=True,
            image=image,
        )


GRAPHITE = "#47494b"
ANODISED = "#343638"
STEEL = "#a7aaab"
SILVER = "#c6c8c8"
BRASS = "#aca080"


def _screw(m, x, y, z, r=0.056):
    # A steel countersink and dark hex drive, seen from above.
    m.turned(
        (x, y, z),
        2,
        [(0, r), (0.012, r * 0.86), (0.012, r * 0.43)],
        STEEL,
        n=12,
        ends=False,
    )
    m.face(Mesh.ring((x, y, z), 2, _circle(6) * r * 0.55, 0.013), "#191a1a")


def _stand(m, bottom, socket, wide=False, x=0):
    w, d = (1.05, 0.71) if wide else (0.82, 0.67)
    m.plate((x, 0, bottom + 0.055), 2, (w, d), 0.10, 0.15, GRAPHITE)
    for dx in (-w * 0.34, w * 0.34):
        for dy in (-d * 0.28, d * 0.28):
            _screw(m, x + dx, dy, bottom + 0.106)
    top = max(bottom + 0.31, socket)
    collar = min(bottom + 0.45, top - 0.04)
    m.turned(
        (x, 0, 0),
        2,
        [
            (bottom + 0.10, 0.19),
            (bottom + 0.125, 0.205),
            (bottom + 0.155, 0.205),
            (bottom + 0.167, 0.164),
            (collar - 0.035, 0.164),
            (collar - 0.012, 0.176),
            (collar + 0.01, 0.165),
        ],
        GRAPHITE,
        n=22,
        gloss=0.8,
    )
    m.turned(
        (x, 0, 0),
        2,
        [(collar, 0.088), (top - 0.023, 0.088), (top, 0.079)],
        SILVER,
        n=28,
        gloss=1.0,
    )
    y, z = -0.18, collar - 0.083
    m.turned(
        (x, y, z),
        1,
        [
            (-0.113, 0.059),
            (-0.095, 0.069),
            (-0.035, 0.069),
            (-0.024, 0.041),
            (0.04, 0.041),
        ],
        STEEL,
        n=16,
        flutes=True,
        gloss=0.7,
    )


def _laser(m, bottom, hue):
    _stand(m, bottom, -0.287, wide=True, x=-0.61)
    m.plate((-0.62, 0, -0.294), 2, (0.87, 0.53), 0.095, 0.07, STEEL)
    # Two end caps and short, separated heat-sink extrusions, with the valleys
    # formed by their own faces so the fins also read correctly from the rear.
    m.plate((-0.63, 0, 0), 0, (0.58, 0.55), 0.87, 0.095, ANODISED)
    for x in np.linspace(-1.01, -0.39, 6):
        m.plate((x, 0, 0), 0, (0.69, 0.67), 0.064, 0.105, GRAPHITE, bevel=0.013)
    m.plate((-1.112, 0, 0), 0, (0.66, 0.64), 0.11, 0.10, "#535659")
    m.plate((-0.28, 0, 0), 0, (0.67, 0.65), 0.13, 0.10, "#56595b")
    m.turned(
        (0, 0, 0),
        0,
        [
            (-0.223, 0.25),
            (-0.181, 0.271),
            (-0.148, 0.271),
            (-0.142, 0.213),
            (-0.062, 0.213),
            (-0.046, 0.23),
            (-0.02, 0.23),
            (-0.009, 0.205),
            (-0.009, 0.13),
        ],
        BRASS,
        n=30,
        gloss=0.82,
    )
    m.turned(
        (0, 0, 0),
        0,
        [(-0.01, 0.136), (0.009, 0.133), (0.016, 0.086), (0.012, 0.069)],
        "#252626",
        n=26,
    )
    m.turned((0, 0, 0), 0, [(0.011, 0.069), (0.013, 0.063)], hue, n=20, gloss=0.1)


def _receiver(m, part, bottom):
    w, h = part.get("width", 2.1), part.get("height", 1.55)
    _stand(m, bottom, -h * 0.5 - 0.018, True)
    m.plate((0.046, 0, 0), 0, (w + 0.11, h + 0.11), 0.105, 0.065, GRAPHITE, ends=False)
    m.plate((0.097, 0, 0), 0, (w + 0.05, h + 0.05), 0.035, 0.048, "#595d5e")
    # The phosphor and its four rails share their edges; no solid hidden front
    # face intersects the detector image at oblique camera angles.
    x = -0.013
    texture = part.get("texture")
    if texture is not None:
        m.face_image(x, w, h, rgb_image(texture))
    else:
        m.face(
            [
                (x, w / 2, h / 2),
                (x, -w / 2, h / 2),
                (x, -w / 2, -h / 2),
                (x, w / 2, -h / 2),
            ],
            "#232424",
            double=True,
        )
    for y in (-1, 1):
        m.plate(
            (0.008, y * (w / 2 + 0.022), 0),
            0,
            (0.047, h + 0.035),
            0.048,
            0.02,
            "#858889",
            bevel=0.006,
        )
    for z in (-1, 1):
        m.plate(
            (0.008, 0, z * (h / 2 + 0.020)),
            0,
            (w + 0.055, 0.046),
            0.048,
            0.019,
            "#a0a2a1",
            bevel=0.006,
        )


def _detector(m, part, bottom):
    # Photo heads have a recessed active area and a rear coaxial connector.
    # Their footprint is smaller than a screen, especially at a reflected port.
    radius = 0.46 * min(part.get("width", 0.90), part.get("height", 0.90))
    _stand(m, bottom, -radius + 0.012)
    m.turned(
        (0, 0, 0),
        0,
        [
            (-0.085, radius * 0.70),
            (-0.108, radius * 0.77),
            (-0.108, radius * 0.94),
            (-0.080, radius),
            (0.22, radius),
            (0.25, radius * 0.95),
            (0.25, radius * 0.56),
        ],
        ANODISED,
        n=32,
        ends=False,
    )
    m.turned(
        (0, 0, 0), 0, [(0.248, radius * 0.95), (0.26, radius * 0.86)], GRAPHITE, n=32
    )
    side = radius * 1.10
    if part.get("texture") is not None:
        m.face_image(-0.082, side, side, rgb_image(part["texture"]))
    m.turned(
        (0, 0, 0),
        0,
        [(0.26, 0.083), (0.29, 0.095), (0.33, 0.095), (0.34, 0.065), (0.41, 0.065)],
        STEEL,
        n=20,
    )


def _aperture(m, part, bottom, hue):
    w, h = part.get("width", 1.27), part.get("height", 1.25)
    _stand(m, bottom, -h / 2 + 0.01)
    m.plate((0, 0, 0), 0, (w, h), 0.12, 0.095, GRAPHITE, ends=False)
    # A single material map for mask, counterbores and slit openings prevents
    # nearly coplanar surfaces covering a slit or a screw during an orbit.
    texture = part.get("texture")
    sw, sh = 360, max(160, round(360 * h / w))
    img = QImage(sw, sh, QImage.Format_RGB32)
    img.fill(QColor("#343638"))
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor("#828485"), 1))
    p.setBrush(QColor("#161718"))
    border = 0.105 * sw
    target = QRectF(border, border, sw - 2 * border, sh - 2 * border)
    p.drawRoundedRect(target, 9, 9)
    if texture is not None:
        p.drawImage(target.adjusted(3, 3, -3, -3), rgb_image(texture))
    else:
        n = max(1, min(26, int(part.get("count", 2))))
        gap = min(float(part.get("gap", 0.18)), w * 0.68 / max(1, n - 1))
        opening = min(
            max(0.009, float(part.get("opening", 0.025))), max(0.016, 0.65 * gap)
        )
        for j in range(n):
            cy = 0.5 + (j - (n - 1) / 2) * gap / w
            p.fillRect(
                QRectF(
                    (cy - opening / (2 * w)) * sw,
                    0.265 * sh,
                    max(1.2, sw * opening / w),
                    0.47 * sh,
                ),
                QColor(hue),
            )
    for u in (0.055, 0.945):
        for v in (0.055, 0.945):
            x, y = u * sw, v * sh
            p.setPen(QPen(QColor("#929595"), 1.3))
            p.setBrush(QColor("#525657"))
            p.drawEllipse(QRectF(x - 5, y - 5, 10, 10))
            p.setBrush(QColor("#131415"))
            p.setPen(Qt.NoPen)
            p.drawEllipse(QRectF(x - 2.3, y - 2.3, 4.6, 4.6))
    p.end()
    for side in (-1, 1):
        m.face_image(side * 0.061, w - 0.036, h - 0.036, img)
    m.turned(
        (0, -w / 2, -h * 0.31),
        1,
        [(-0.24, 0.072), (-0.22, 0.10), (-0.12, 0.10), (-0.105, 0.054), (0.025, 0.054)],
        STEEL,
        n=22,
        flutes=True,
    )


def _optical_block(m, part, bottom):
    kind = part["kind"]
    w, h = part.get("width", 1.0), part.get("height", 0.77)
    depth = part.get("length", part.get("depth", 0.10 if kind == "splitter" else 0.53))
    _stand(m, bottom, -h * 0.5 - 0.07, True)
    m.plate((0, 0, -h * 0.5 - 0.04), 2, (depth + 0.18, w + 0.19), 0.11, 0.08, GRAPHITE)
    for y in (-1, 1):
        m.plate(
            (0, y * (w * 0.5 + 0.026), -0.405 * h),
            2,
            (depth + 0.035, 0.083),
            0.19 * h,
            0.032,
            STEEL,
        )
    m.plate(
        (0, 0, 0), 0, (w, h), depth, 0.037, "#bfd5db", bevel=0.014, alpha=96, gloss=0.95
    )


def _film_stack(m, part, bottom):
    length, width, height = (part.get("length", 1.55), part.get("width", .85),
                             part.get("height", .82))
    layers = [(index, depth) for index, depth in part["layers"] if depth > 0]
    _stand(m, bottom, -height / 2 - .06, True)
    m.plate((0, 0, -height / 2 - .04), 2, (length + .16, width + .14),
            .09, .05, GRAPHITE)
    if not layers:
        return
    total = sum(depth for _, depth in layers)
    indices = [n for n, _ in layers]
    threshold = (min(indices) + max(indices)) / 2
    section = np.array([[-width, -height], [width, -height],
                        [width, height], [-width, height]]) / 2
    previous = m.ring((0, 0, 0), 0, section, -length / 2)
    m.face(previous[::-1], "#bfd6df", alpha=105, double=True)
    x = -length / 2
    for index, depth in layers:
        x += length * depth / total
        end = m.ring((0, 0, 0), 0, section, x)
        hue = "#c2dfe4" if index >= threshold else "#586472"
        m.join(previous, end, hue, alpha=177, gloss=.9, double=True)
        previous = end
    m.face(previous, "#c5dde1", alpha=110, double=True)


def _prism(m, part, bottom):
    length = part.get("length", 1.35)
    width = part.get("width", 1.35)
    h = part.get("height", .84)
    footprint = np.asarray(part.get("triangle", part.get("polygon", (
        (-length / 2, -width / 2), (length / 2, -width / 2), (-length / 2, width / 2)
    ))), float)
    # Mount the prism below its glass centroid so two facing wedges can sit side by side.
    cx, cy = footprint.mean(axis=0)
    _stand(m, bottom, -h / 2 - .06, x=cx)
    m.plate((cx, cy, -h / 2 - .04), 2,
            (max(.35, np.ptp(footprint[:, 0]) * .64), max(.32, np.ptp(footprint[:, 1]) * .62)),
            .085, .06, GRAPHITE)
    centre = np.array([cx, cy])
    rings = [np.column_stack([centre + (footprint - centre) * size, np.full(len(footprint), z)])
             for z, size in ((-h / 2, .975), (-h / 2 + .018, 1),
                             (h / 2 - .018, 1), (h / 2, .975))]
    glass = part.get("tone", "#bdd8de")
    for index, (a, b) in enumerate(zip(rings, rings[1:])):
        m.join(a, b, glass, alpha=65 if index == 1 else 150, gloss=1.0, double=True)
    m.face(rings[0][::-1], glass, alpha=52, double=True)
    m.face(rings[-1], glass, alpha=69, gloss=.9, double=True)


def _round_optic(m, part, bottom):
    kind = part["kind"]
    r = part.get(
        "radius", min(part.get("width", 1.35), part.get("height", 1.10)) * 0.46
    )
    _stand(m, bottom, -r - 0.017)
    separation = part.get("separation", 0.27)
    positions = (-separation / 2, separation / 2) if kind == "etalon" else (0,)
    if len(positions) == 2:
        m.plate((0, 0, -r - 0.01), 2, (separation + 0.17, 0.32), 0.075, 0.055, GRAPHITE)
    for x in positions:
        ctr = (x, 0, 0)
        m.turned(
            ctr,
            0,
            [
                (-0.055, r - 0.031),
                (-0.083, r - 0.012),
                (-0.083, r + 0.038),
                (-0.066, r + 0.066),
                (0.057, r + 0.066),
                (0.075, r + 0.046),
                (0.075, r - 0.007),
                (0.052, r - 0.031),
                (-0.055, r - 0.031),
            ],
            GRAPHITE,
            n=36,
            ends=False,
            gloss=0.82,
        )
        m.turned(
            ctr,
            0,
            [
                (-0.084, r - 0.013),
                (-0.088, r - 0.004),
                (-0.088, r + 0.011),
                (-0.083, r + 0.017),
            ],
            STEEL,
            n=36,
            ends=False,
            gloss=0.93,
        )
        lens_radius = r - 0.030
        if kind == "lens":
            sag = min(0.12, 0.18 * r)
            # The Newton-ring lens has its plane face on the illumination side.
            plano = part.get("label") == "平凸透镜"
            left = (
                [(-0.019, lens_radius)]
                if plano
                else [
                    (-0.018 - sag * (1 - u * u), lens_radius * u)
                    for u in (0.02, 0.36, 0.68, 1.0)
                ]
            )
            right = [
                (0.018 + sag * (1 - u * u), lens_radius * u)
                for u in (1.0, 0.68, 0.36, 0.02)
            ]
            m.turned(ctr, 0, left + right, "#bacfd3", n=32, alpha=83, gloss=1.28)
        else:
            glass = (
                "#b6c7cc"
                if kind == "mirror"
                else "#91a4a9" if kind in ("polarizer", "filter") else "#bfd2d6"
            )
            m.turned(
                ctr,
                0,
                [
                    (-0.044, lens_radius),
                    (-0.034, lens_radius + 0.008),
                    (0.035, lens_radius + 0.008),
                    (0.043, lens_radius),
                ],
                glass,
                n=32,
                alpha=255 if kind == "mirror" else 98,
                gloss=1.0,
                reflective=(kind == "mirror"),
            )
        if kind in ("waveplate", "polarizer", "filter"):
            angle = math.radians(part.get("angle", 0))
            for t in range(36):
                a = angle + t * math.pi / 18
                direction = np.array([math.cos(a), math.sin(a)])
                tangent = np.array([-direction[1], direction[0]])
                long = t % 9 == 0
                inner, out = r + (0.00 if long else 0.023), r + 0.050
                half = 0.012 if long else 0.004
                points = [
                    direction * rad + tangent * edge
                    for rad, edge in (
                        (inner, -half),
                        (out, -half),
                        (out, half),
                        (inner, half),
                    )
                ]
                m.face(
                    [(-0.086 + x, *p) for p in points],
                    "#ffffff" if long else "#aeb0b0",
                    double=True,
                )
    if part.get("texture") is not None:
        m.face_image(-0.09, 1.28 * r, 1.28 * r, rgb_image(part["texture"]))
    if kind == "mirror":
        # Rear kinematic adjustment drums for pitch and yaw.
        for y, z in ((-0.50, 0.55), (0.50, -0.55)):
            m.turned(
                (0.12, y * r, z * r),
                0,
                [
                    (-0.065, 0.044),
                    (0.074, 0.044),
                    (0.086, 0.083),
                    (0.163, 0.083),
                    (0.179, 0.07),
                ],
                STEEL,
                n=18,
                flutes=True,
            )


def part_surfaces(part, hue):
    m = Mesh(part)
    bottom = -m.origin[2]
    kind = part["kind"]
    if kind == "laser":
        _laser(m, bottom, hue)
    elif kind == "marker":
        r = part["radius"]
        theta = np.linspace(-np.pi / 2, np.pi / 2, 13)
        m.turned((0, 0, 0), 2, list(zip(r * np.sin(theta), r * np.cos(theta))),
                 part["tone"], n=24)
    elif kind == "screen":
        _receiver(m, part, bottom)
    elif kind == "detector":
        _detector(m, part, bottom)
    elif kind in ("slit", "grating"):
        _aperture(m, part, bottom, hue)
    elif kind in ("cell", "crystal", "sample", "splitter"):
        _optical_block(m, part, bottom)
    elif kind == "prism":
        _prism(m, part, bottom)
    elif kind == "filmstack":
        _film_stack(m, part, bottom)
    elif kind in ("chip", "ring"):
        length, w, h = (
            part.get("length", 3.0),
            part.get("width", 1.7),
            part.get("height", 0.2),
        )
        _stand(m, bottom, -h - 0.03, True)
        m.plate((0, 0, -0.5 * h - 0.034), 2, (length + 0.24, w + 0.23), h, 0.09, STEEL)
        m.plate((0, 0, -0.034), 2, (length, w), 0.062, 0.055, "#53585a", bevel=0.009)
    elif kind == "source":
        r = part.get("radius", 0.18)
        _stand(m, bottom, -r + 0.015)
        m.turned(
            (0, 0, 0),
            0,
            [
                (-0.22, 0.70 * r),
                (-0.18, r),
                (-0.045, r),
                (-0.04, 1.12 * r),
                (0.024, 1.12 * r),
                (0.032, 0.83 * r),
            ],
            STEEL,
            n=24,
            gloss=0.85,
        )
        m.turned((0, 0, 0), 0, [(0.03, 0.82 * r), (0.044, 0.77 * r)], hue, n=20)
    else:
        _round_optic(m, part, bottom)
    return m.surfaces
