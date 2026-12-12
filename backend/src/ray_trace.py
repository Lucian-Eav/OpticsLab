"""Geometrical rays in a Cartesian plane. Distances and focal lengths are in mm."""
from dataclasses import dataclass, field
from math import cos, radians, sin, sqrt

from .ray_model import GLASS_KINDS, SOURCE_KINDS


EPS = 1e-7
FAR = 12000
MAX_EVENTS = 40


def unit(angle):
    a = radians(angle)
    return complex(cos(a), sin(a))


def dot(a, b):
    return a.real * b.real + a.imag * b.imag


def cross(a, b):
    return a.real * b.imag - a.imag * b.real


def center(e):
    return complex(e.x, e.y)


def geometry(e):
    """Ordered vertices. Element angle specifies its normal or emission direction."""
    c, n = center(e), unit(e.angle)
    h = 1j * n * e.size / 2
    if e.kind == "slab":
        w = n * e.thickness / 2
        return (c - w - h, c + w - h, c + w + h, c - w + h)
    if e.kind == "prism":
        w = n * e.thickness / 3
        return (c - w - h, c + 2 * w, c - w + h)
    if e.kind in ("point", "ray"):
        return (c,)
    return (c - h, c + h)


def emissions(e):
    c, n = center(e), unit(e.angle)
    if e.kind == "ray":
        yield c, n
        return
    for k in range(e.count):
        fraction = 0 if e.count == 1 else k / (e.count - 1) - .5
        if e.kind == "point":
            if e.spread == 360 and e.count > 1:
                fraction = k / e.count  # a full circle must not duplicate its endpoints
            yield c, unit(e.angle + e.spread * fraction)
        elif e.kind == "beam":
            yield c + 1j * n * (fraction * e.size), n


def reflect(d, normal):
    return d - 2 * dot(d, normal) * normal


def refract(d, normal, n_in, n_out):
    """Return outgoing unit direction and whether total internal reflection occurred."""
    if dot(d, normal) > 0:
        normal = -normal
    cos_in = min(1., max(0., -dot(d, normal)))
    ratio = n_in / n_out
    sin2_out = ratio * ratio * (1 - cos_in * cos_in)
    if sin2_out > 1 + 1e-12:
        return reflect(d, normal), True
    out = ratio * d + (ratio * cos_in - sqrt(max(0., 1 - sin2_out))) * normal
    return out / abs(out), False


def lens_direction(e, p, d):
    n = unit(e.angle)
    tangent = 1j * n
    forward = dot(d, n)
    height = dot(p - center(e), tangent)
    slope = dot(d, tangent) / abs(forward) - height / e.focal
    result = (n if forward > 0 else -n) + slope * tangent
    return result / abs(result)


@dataclass(frozen=True)
class Edge:
    element: object
    start: complex
    vector: complex
    normal: complex

    def distance(self, p, d):
        denom = cross(d, self.vector)
        if abs(denom) < EPS:
            return None
        delta = self.start - p
        t = cross(delta, self.vector) / denom
        u = cross(delta, d) / denom
        return t if t > EPS and -1e-10 <= u <= 1 + 1e-10 else None


def medium_at(glass, point):
    # If solids overlap, the most recently placed material occupies their overlap.
    for e, vertices in reversed(glass):
        if all(cross(b - a, point - a) >= 0 for a, b in zip(vertices, vertices[1:] + vertices[:1])):
            return e.index
    return 1.


@dataclass(frozen=True)
class Segment:
    start: complex
    end: complex
    source: str
    event: str  # escape, lens, mirror, refraction, tir, screen or boundary
    target: str = ""


@dataclass
class Trace:
    segments: list = field(default_factory=list)
    extensions: list = field(default_factory=list)
    screen_hits: dict = field(default_factory=dict)
    emitted: int = 0
    truncated: int = 0
    tir: int = 0


def trace(scene):
    edges, glass = [], []
    result = Trace()
    for e in scene.elements:
        if e.kind in SOURCE_KINDS:
            continue
        vertices = geometry(e)
        if e.kind in GLASS_KINDS:
            glass.append((e, vertices))
            pairs = zip(vertices, vertices[1:] + vertices[:1])
        else:
            pairs = [(vertices[0], vertices[1])]
        for a, b in pairs:
            v = b - a
            edges.append(Edge(e, a, v, 1j * v / abs(v)))
        if e.kind == "screen":
            result.screen_hits[e.id] = []
    for source in scene.elements:
        if source.kind in SOURCE_KINDS:
            for p, d in emissions(source):
                result.emitted += 1
                _follow(source.id, p, d, edges, glass, result, scene.extensions)
    return result


def _follow(source, p, d, edges, glass, result, extensions):
    last_bend = None
    for _ in range(MAX_EVENTS):
        hit, nearest = None, float("inf")
        for edge in edges:
            t = edge.distance(p, d)
            if t is not None and t < nearest:
                hit, nearest = edge, t
        if hit is None:
            result.segments.append(Segment(p, p + d * FAR, source, "escape"))
            break
        q, e = p + d * nearest, hit.element
        event = e.kind
        if event == "screen":
            offset = dot(q - center(e), 1j * unit(e.angle))
            result.screen_hits[e.id].append(offset)
            result.segments.append(Segment(p, q, source, event, e.id))
            break
        if event == "mirror":
            new_d = reflect(d, hit.normal)
        elif event == "lens":
            new_d = lens_direction(e, q, d)
        else:
            # Sampling on both sides handles rays born inside glass and nested solids.
            n_in = medium_at(glass, q - 8 * EPS * d)
            n_out = medium_at(glass, q + 8 * EPS * d)
            if n_in == n_out:
                new_d, event = d, "boundary"
            else:
                new_d, tir = refract(d, hit.normal, n_in, n_out)
                event = "tir" if tir else "refraction"
                result.tir += int(tir)
        result.segments.append(Segment(p, q, source, event, e.id))
        if event != "boundary":
            last_bend = (q, new_d)
        p, d = q, new_d
    else:
        result.truncated += 1
    if extensions and last_bend is not None:
        q, direction = last_bend
        result.extensions.append((q, q - direction * FAR))
