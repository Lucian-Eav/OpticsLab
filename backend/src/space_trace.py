"""Gaussian beams on freely positioned three-dimensional optical paths.

Coordinates and geometric path lengths are in mm. Each source launches one unit
of power. Camera pixels sample irradiance in power/mm² with increasing local v
along the rows. Equal-wavelength sources share a phase reference. Camera planes
record only through their front active area; an opaque housing stops the beam.
Probes sample the field in transit from either side. Diffraction
from masks is handled in space_solver.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, replace
from math import atan2, cos, pi, radians, sin, sqrt

import numpy as np
from scipy.special import chndtr

from .space_films import stack_transmission
from .space_interface import BeamMatrix, refract_beam, scatter
from .space_model import frame
from .space_instrument import CAMERA_DEPTH, CAMERA_RIM, SQUARE_PLATES, holder_radius
from .space_optics import field_transmission
from .space_polar import source_jones, transport, uses_polarization


_PIXELS = 257
_MAX_HITS = 48
_MAX_SEGMENTS = 640
_MAX_ARRIVALS = 64
_MIN_POWER = 1e-9
_FREE_TAIL_MM = 120.
_MASKS = {"slit", "double_slit", "object", "grating", "disk_stop", "zone_plate"}
_DETECTORS = {"camera", "probe"}


@dataclass(frozen=True)
class Segment:
    start: tuple[float, float, float]
    end: tuple[float, float, float]
    power: float
    start_id: str
    hit_id: str | None
    medium_index: float = 1.


@dataclass(frozen=True)
class TraceResult:
    segments: tuple[Segment, ...]
    intensity: np.ndarray | None
    width_mm: float
    arrivals: int
    message: str
    paths_mm: tuple[float, ...]
    power: float
    camera_id: str | None
    routes: tuple[tuple[Segment, ...], ...]
    optical_paths_mm: tuple[float, ...] = ()
    diagnostics: tuple[str, ...] = ()


@dataclass(frozen=True)
class _Ray:
    point: np.ndarray
    direction: np.ndarray
    wave: float  # vacuum wavelength in mm
    q: complex
    amplitude: complex  # carries Gouy, optic and scattering phases, but not kL
    length: float
    last_id: str
    route: tuple[Segment, ...]
    jones: np.ndarray | None
    transmission: complex = 1.  # complex field transmission of filters and coatings
    medium: float = 1.
    optical_length: float = 0.
    beam: BeamMatrix | None = None
    branch_bound: float = 1.  # polarization-independent upper bound for pruning

    @property
    def power(self):
        polar_power = 1. if self.jones is None else np.vdot(self.jones, self.jones).real
        return float(abs(self.amplitude*self.transmission)**2 * polar_power)


@dataclass(frozen=True)
class _Surface:
    element: object
    center: np.ndarray
    u: np.ndarray
    v: np.ndarray
    n: np.ndarray
    radius: float
    outer_radius: float

    @classmethod
    def from_element(cls, element):
        u, v, n = frame(element)
        key = "width_mm" if element.kind in _DETECTORS else "diameter_mm"
        radius = max(0., element.params.get(key, 12.)) / 2
        outer = holder_radius(element, radius)
        return cls(element, np.array(element.position, dtype=float), u, v, n, radius, outer)


def _intercept(ray, surf):
    cosine = float(ray.direction @ surf.n)
    if surf.element.id == ray.last_id:
        return np.inf
    if surf.element.kind == 'camera':
        # Oriented box with the entrance plane at local z=0, back at +depth.
        # This also stops grazing rays that never intersect the sensor plane.
        r = surf.radius + CAMERA_RIM
        delta = ray.point - surf.center
        enter, leave = -np.inf, np.inf
        for axis, lo, hi in ((surf.u, -r, r), (surf.v, -r, r), (surf.n, 0., CAMERA_DEPTH)):
            p, v = delta @ axis, ray.direction @ axis
            if abs(v) < 1e-10:
                if not lo-1e-9 <= p <= hi+1e-9:
                    return np.inf
                continue
            t1, t2 = (lo-p)/v, (hi-p)/v
            enter, leave = max(enter, min(t1,t2)), min(leave, max(t1,t2))
        if leave < max(1e-8, enter)-1e-9:
            return np.inf
        return enter if enter > 1e-8 else leave if leave > 1e-8 else np.inf
    if abs(cosine) < 1e-10:
        return np.inf
    distance = float((surf.center - ray.point) @ surf.n) / cosine
    if distance <= 1e-8:
        return np.inf
    offset = ray.point + distance * ray.direction - surf.center
    if surf.element.kind in _DETECTORS:
        inside = max(abs(offset @ surf.u), abs(offset @ surf.v)) <= surf.radius
    elif surf.element.kind in SQUARE_PLATES:
        inside = max(abs(offset @ surf.u), abs(offset @ surf.v)) <= surf.outer_radius
    else:
        inside = offset @ offset <= surf.outer_radius**2
    return distance if inside else np.inf


def _nearest(ray, surfaces):
    nearest, distance = None, np.inf
    for surf in surfaces:
        candidate = _intercept(ray, surf)
        if candidate < distance:
            nearest, distance = surf, candidate
    return nearest, distance


def _propagate(ray, distance, seg, endpoint):
    q = ray.q + distance
    # With exp(+ikz) the axial phase decreases by the increase in Gouy angle.
    gouy = atan2(q.imag, q.real) - atan2(ray.q.imag, ray.q.real)
    beam = ray.beam
    if beam is not None:
        beam, gouy = beam.advance(distance)
    return replace(ray, point=endpoint, q=q, beam=beam,
                   optical_length=ray.optical_length + ray.medium*distance,
                   amplitude=ray.amplitude*complex(cos(gouy), sin(gouy)),
                   length=ray.length+distance, last_id=seg.hit_id, route=ray.route+(seg,))


def _radius(q, wavelength):
    return np.abs(q) * np.sqrt(wavelength / (pi * q.imag))


def _pupil_power(ray, surface):
    offset = ray.point - surface.center
    if offset @ offset > surface.radius**2:
        return 0.  # the chief ray hits the opaque part of the aperture holder
    # Project the circular pupil onto the transverse beam plane, approximating
    # the projected ellipse by a circle of equal area. Integrate the Gaussian
    # over that disk using the squared distance's noncentral χ² distribution.
    cosine = abs(ray.direction @ surface.n)
    local_wave = ray.wave/ray.medium
    if ray.beam is not None:
        radii = ray.beam.radii(local_wave)
        if surface.radius - np.linalg.norm(offset) > 5*max(radii)/cosine:
            return 1.
        # Integrate in polar coordinates of the standardized transverse Gaussian.
        # Its image in the inclined pupil is a displaced ellipse.
        metric = -np.linalg.inv(ray.beam.q).imag
        covariance = local_wave*np.linalg.inv(metric)/(4*pi)
        axes = ray.beam.axes
        footprints = axes - np.outer(ray.direction, surface.n @ axes)/(surface.n @ ray.direction)
        angles = 2*pi*np.arange(256)/256
        spokes = footprints @ np.linalg.cholesky(covariance) @ np.array([np.cos(angles), np.sin(angles)])
        a, b = np.sum(spokes**2, axis=0), offset @ spokes
        c = offset @ offset - surface.radius**2
        radius = (-b + np.sqrt(np.maximum(b*b-a*c, 0.)))/a
        return float(np.mean(-np.expm1(-.5*radius**2)))
    projected_radius = surface.radius * sqrt(cosine)
    perpendicular = offset - ray.direction * (offset @ ray.direction)
    displacement = np.linalg.norm(perpendicular)
    waist = _radius(ray.q, local_wave)
    if projected_radius - displacement > 5 * waist:
        return 1.
    if displacement < 1e-10:
        return float(-np.expm1(-2 * (projected_radius/waist)**2))
    fraction = chndtr((2*projected_radius/waist)**2, 2., (2*displacement/waist)**2)
    return float(np.clip(fraction, 0., 1.))


def _outgoing(ray, surf, notes, sample_pupil=False):
    elem = surf.element
    if elem.kind in _MASKS or (sample_pupil and elem.kind == 'aperture'):
        yield ray
        return
    throughput = _pupil_power(ray, surf)
    if throughput < .995:
        notes.add("口径截光按高斯功率估算。")
    if throughput <= 0.:
        return
    ray = replace(ray, amplitude=ray.amplitude*sqrt(throughput))
    cosine = float(ray.direction @ surf.n)
    if elem.kind == "interface":
        n1, branches = scatter(elem, ray.direction)
        if not np.isclose(n1, ray.medium, rtol=1e-8, atol=1e-10):
            notes.add(f"界面入射侧折射率 {n1:g} 与光路介质 {ray.medium:g} 不一致，此支路已停止。")
            return
        n2 = elem.params["n_back"] if cosine > 0 else elem.params["n_front"]
        if n1 > n2:
            critical_angle = np.arcsin(n2/n1)
            shortest_rayleigh = (np.linalg.eigvalsh(ray.beam.q.imag).min()
                                 if ray.beam is not None else ray.q.imag)
            divergence = sqrt(ray.wave/(pi*n1*shortest_rayleigh))
            if abs(np.arccos(abs(np.clip(cosine, -1., 1.))) - critical_angle) < 3*divergence:
                notes.add("临界角附近按中心光线计算菲涅耳系数，束内角谱展宽未计入。")
        for branch in branches:
            if branch.reflected:
                beam = ray.beam.reflect(surf.n) if ray.beam is not None else None
            else:
                beam = refract_beam(ray.beam, ray.q, branch, n1)
            upper_gain = max(abs(branch.s_gain), abs(branch.p_gain))**2
            yield replace(ray, direction=branch.direction, medium=branch.medium, beam=beam,
                          jones=branch.field(ray.jones), branch_bound=ray.branch_bound*upper_gain)
    elif elem.kind in ("mirror", "splitter"):
        reflected = ray.direction - 2*cosine*surf.n
        beam = ray.beam.reflect(surf.n) if ray.beam is not None else None
        if elem.kind == "mirror":
            yield replace(ray, direction=reflected, beam=beam, amplitude=-ray.amplitude)
        else:
            r = float(np.clip(elem.params.get("reflectance", .5), 0., 1.))
            if r < 1.:
                yield replace(ray, amplitude=ray.amplitude*sqrt(1-r))
            if r > 0.:
                yield replace(ray, direction=reflected, beam=beam, amplitude=1j*ray.amplitude*sqrt(r))
    elif elem.kind == "lens":
        f = float(elem.params.get("f_mm", 100.))
        if abs(f) < 1e-9:
            notes.add("焦距为零的透镜阻断该光路。")
            return
        n = surf.n if cosine > 0 else -surf.n
        offset = ray.point - surf.center
        slopes = ray.direction / abs(cosine) - n - offset/f
        d = n + slopes
        if abs(cosine) < .94 or np.linalg.norm(slopes) > .36:
            notes.add("斜入射透镜采用近轴近似。")
        # Keep the centre phase of the decentered thin lens as well as its tilt.
        opd = -(offset @ offset) / (2*f)
        phase = 2*pi*((opd*ray.medium/ray.wave) % 1.)
        outgoing = d/np.linalg.norm(d)
        beam = ray.beam.lens(ray.direction, outgoing, f) if ray.beam is not None else None
        yield replace(ray, direction=outgoing, beam=beam, q=ray.q/(1-ray.q/f),
                      amplitude=ray.amplitude*complex(cos(phase), sin(phase)))
    elif elem.kind == "phase_plate":
        phase = radians(elem.params.get("phase_deg", 0.))
        yield replace(ray, amplitude=ray.amplitude*complex(cos(phase), sin(phase)))
    elif elem.kind in ("directional_coupler", "ring_chip"):
        if cosine < cos(radians(1.)):
            notes.add("芯片输入须沿正向端口轴线入射，夹角须在 1° 以内，此支路已停止。")
            return
        from .space_chips import chip_ports
        for output_point, coefficient in chip_ports(elem, ray.wave*1e6, ray.direction, ray.point):
            yield replace(ray, point=np.asarray(output_point),
                          transmission=ray.transmission*coefficient,
                          branch_bound=ray.branch_bound*abs(coefficient)**2)
    elif elem.kind in ("bandpass", "nd_filter"):
        yield replace(ray, transmission=ray.transmission * field_transmission(elem, ray.wave*1e6))
    elif elem.kind == "film_stack":
        if abs(cosine) < .995:
            notes.add("薄膜堆栈仅支持近法向入射，此光路已停止。")
            return
        yield replace(ray, transmission=ray.transmission * stack_transmission(elem, ray.wave*1e6))
    else:
        yield ray


def _detector_field(ray, camera, coordinate, pitch, reference, notes):
    """Gaussian field on an oblique detector plane in its local pixel basis."""
    hit = ray.point - camera.center
    x = coordinate[None, :] - (hit @ camera.u)
    y = coordinate[:, None] - (hit @ camera.v)
    du, dv = ray.direction @ camera.u, ray.direction @ camera.v
    along = x*du + y*dv
    local_wave = ray.wave/ray.medium
    longitudinal = (ray.optical_length - reference + ray.medium*along) / ray.wave
    cosine = abs(ray.direction @ camera.n)
    carrier = (round(float(du/local_wave), 9), round(float(dv/local_wave), 9))
    if ray.beam is not None:
        field = _matrix_field(ray, camera, x, y, along, longitudinal, local_wave, pitch, notes)
        return field, carrier
    transverse2 = np.maximum(x*x + y*y - along*along, 0.)
    q = ray.q + along
    w = _radius(q, local_wave)
    if _radius(ray.q, local_wave) < 2*pitch:
        # Preserve integrated power and show unresolved spots as pixel-sized.
        w = np.maximum(w, 2*pitch)
        notes.add("焦斑小于两个像素，显示为像素尺度光斑。")
    curvature = transverse2 * np.real(1/q) / (2*local_wave)
    phase = 2*pi*np.remainder(longitudinal + curvature, 1.) + np.angle(q) - np.angle(ray.q)
    field = (ray.amplitude*ray.transmission * sqrt(2*cosine/pi) / w
             * np.exp(-transverse2/w**2 + 1j*phase))
    return field, carrier


def _matrix_field(ray, camera, x, y, along, longitudinal, wavelength, pitch, notes):
    """Evaluate the astigmatic Gaussian on the physical plane of the camera."""
    axes, q = ray.beam.axes, ray.beam.q
    u, v = camera.u @ axes, camera.v @ axes
    a, b = u[0]*x + v[0]*y, u[1]*x + v[1]*y
    determinant = (q[0, 0] + along)*(q[1, 1] + along) - q[0, 1]**2
    k11 = (q[1, 1] + along)/determinant
    k22 = (q[0, 0] + along)/determinant
    k12 = -q[0, 1]/determinant
    curvature = (k11.real*a*a + 2*k12.real*a*b + k22.real*b*b)/(2*wavelength)
    eigenvalues = np.linalg.eigvals(q)
    gouy = sum(.5*(np.angle(e + along) - np.angle(e)) for e in eigenvalues)
    phase = 2*pi*np.remainder(longitudinal + curvature, 1.) + gouy
    aa, ab, bb = -pi/wavelength*k11.imag, -pi/wavelength*k12.imag, -pi/wavelength*k22.imag
    if min(ray.beam.radii(wavelength)) < 2*pitch:
        # Clip the two principal inverse-square spot radii independently.
        matrices = np.stack((aa, ab, ab, bb), axis=-1).reshape((*along.shape, 2, 2))
        weights, directions = np.linalg.eigh(matrices)
        matrices = (directions*np.minimum(weights, 1/(2*pitch)**2)[..., None, :]
                    ) @ directions.swapaxes(-1, -2)
        aa, ab, bb = matrices[..., 0, 0], matrices[..., 0, 1], matrices[..., 1, 1]
        notes.add("焦斑小于两个像素，显示为像素尺度光斑。")
    cosine = abs(ray.direction @ camera.n)
    normalization = sqrt(2*cosine/pi)*np.maximum(aa*bb-ab*ab, 0.)**.25
    return (ray.amplitude * ray.transmission * normalization
            * np.exp(-(aa*a*a + 2*ab*a*b + bb*b*b) + 1j*phase))


def _image(arrivals, camera, notes):
    width = camera.radius*2
    pitch = width / _PIXELS
    coordinate = (np.arange(_PIXELS) + .5 - _PIXELS/2) * pitch
    image = np.zeros((_PIXELS, _PIXELS))
    # Keep distinct wavelengths incoherent. Collinear beams can share a single
    # array. Noncollinear pairs include the camera pixel's rectangular response.
    wavelengths = {}
    for ray in arrivals:
        reference, fields = wavelengths.setdefault(ray.wave, (ray.optical_length, {}))
        field, carrier = _detector_field(ray, camera, coordinate, pitch, reference, notes)
        field = field[None, :, :] if ray.jones is None else ray.jones[:, None, None] * field
        if carrier in fields:
            fields[carrier] += field
        else:
            fields[carrier] = field
    for _, fields in wavelengths.values():
        previous = []
        for carrier, field in fields.items():
            image += np.sum(abs(field)**2, axis=0)
            for other_carrier, other in previous:
                cycles = (np.asarray(carrier)-other_carrier) * pitch
                if np.max(abs(cycles)) > .5:
                    notes.add("干涉条纹超过相机采样频率，像素平均后可能出现混叠。")
                response = np.prod(np.sinc(cycles))
                image += 2*response*np.sum(np.real(field*other.conjugate()), axis=0)
            previous.append((carrier, field))
    np.maximum(image, 0., out=image)
    return image, float(np.sum(image)*pitch**2)


def trace(scene, camera_id=None, *, sample_pupil=False):
    """Trace all physical paths and evaluate the selected camera or transparent probe."""
    sources = [e for e in scene.elements if e.kind == "source"]
    surfaces = [_Surface.from_element(e) for e in scene.elements if e.kind != "source"]
    camera = next((s for s in surfaces if s.element.kind in _DETECTORS
                   and camera_id in (None, s.element.id)), None)
    # A probe reads the incoming beam even when it shares an optical surface.
    # It is never inserted as a propagation step or opaque pupil in other routes.
    probe = camera if camera is not None and camera.element.kind == "probe" else None
    surfaces = [s for s in surfaces if s.element.kind != "probe"]
    polarized = uses_polarization(scene.elements)
    has_interface = any(s.element.kind == "interface" for s in surfaces)
    queue = deque()
    for source in sources:
        wavelength = float(source.params.get("wavelength_nm", 532.))*1e-6
        waist = float(source.params.get("waist_mm", .6))
        medium = float(source.params.get("medium_n", 1.))
        if wavelength > 0 and waist > 0 and medium > 0:
            q = 1j*pi*waist**2 * medium / wavelength
            u, v, direction = frame(source)
            beam = BeamMatrix(np.column_stack((u, v)), q*np.eye(2)) if has_interface else None
            queue.append(_Ray(np.array(source.position, dtype=float), direction,
                              wavelength, q, 1.+0j, 0., source.id, (),
                              source_jones(source) if polarized else None, medium=medium, beam=beam))
    segments, arrivals, notes = [], [], set()
    bounded = False
    while queue and len(segments) < _MAX_SEGMENTS:
        ray = queue.popleft()
        if len(ray.route) >= _MAX_HITS:
            bounded = True
            continue
        surface, distance = _nearest(ray, surfaces)
        tail = _FREE_TAIL_MM
        if probe is not None:
            tap_distance = _intercept(ray, probe)
            if np.isfinite(tap_distance) and tap_distance <= distance + 1e-8:
                tap_point = ray.point + tap_distance*ray.direction
                tap_seg = Segment(tuple(ray.point), tuple(tap_point), ray.power,
                                  ray.last_id, probe.element.id, ray.medium)
                if len(arrivals) < _MAX_ARRIVALS:
                    arrivals.append(_propagate(ray, tap_distance, tap_seg, tap_point))
                else:
                    bounded = True
                tail = tap_distance + _FREE_TAIL_MM
        endpoint = ray.point + (distance if surface else tail) * ray.direction
        seg = Segment(tuple(ray.point), tuple(endpoint), ray.power, ray.last_id,
                      surface.element.id if surface else None, ray.medium)
        segments.append(seg)
        if surface is None:
            continue
        hit = _propagate(ray, distance, seg, endpoint)
        if surface.element.kind == "camera":
            offset = endpoint - surface.center
            front = ray.direction @ surface.n > 1e-10 and abs(offset @ surface.n) < 1e-7
            if not front:
                notes.add('光束被相机背面或侧壁挡住。')
            elif max(abs(offset @ surface.u), abs(offset @ surface.v)) > surface.radius:
                notes.add('主光线落在相机边框；只对感光区内的光场积分。')
            # In the pure Gaussian model a beam many radii outside the active
            # chip cannot make a resolvable arrival. Diffraction can spread into
            # that same region; then the sampled wave field decides instead.
            miss = max(abs(offset @ surface.u), abs(offset @ surface.v)) - surface.radius
            footprint = _radius(hit.q, hit.wave/hit.medium) / max(abs(ray.direction @ surface.n), 1e-10)
            if surface is camera and front and (sample_pupil or hit.beam is not None or miss < 5*footprint):
                if len(arrivals) < _MAX_ARRIVALS:
                    arrivals.append(hit)
                else:
                    bounded = True
            continue
        for outgoing in _outgoing(hit, surface, notes, sample_pupil):
            # Keep the geometry of paths extinguished by a filter or analyzer.
            branch_power = abs(outgoing.amplitude)**2 * outgoing.branch_bound
            if branch_power >= _MIN_POWER:
                if polarized and surface.element.kind != "interface":
                    state = transport(hit.jones, surface.element, hit.direction, outgoing.direction)
                    outgoing = replace(outgoing, jones=state)
                queue.append(outgoing)
            elif branch_power > 0:
                bounded = True
    if bounded or queue:
        notes.add("循环、过多分支或微弱光束已截断。")
    intensity, power = None, 0.
    if not sources:
        description = "请添加光源。"
    elif camera is None:
        description = "请选择或添加相机。"
    elif not arrivals:
        description = "所选相机或观察面没有有效入射光路。"
    else:
        description = f"{len(arrivals)} 条光路到达相机。"
    if camera is not None:
        intensity, power = _image(arrivals, camera, notes)
    return TraceResult(tuple(segments), intensity, camera.radius*2 if camera else 0.,
                       len(arrivals), description+"".join(sorted(notes)),
                       tuple(r.length for r in arrivals), power,
                       camera.element.id if camera else None, tuple(r.route for r in arrivals),
                       tuple(r.optical_length for r in arrivals), tuple(sorted(notes)))
