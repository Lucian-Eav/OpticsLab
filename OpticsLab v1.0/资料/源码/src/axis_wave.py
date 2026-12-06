"""Coherent paraxial wave propagation on the desktop's coaxial optical bench.

Distances are in millimetres. We sample pixel centres on a fixed, padded square
and return irradiance on its central 6 mm detector. Row index increases with
physical y. Irradiance is relative to the incident on-axis intensity at the
Gaussian waist. Uniform Jones elements commute with scalar free propagation.
"""

from dataclasses import dataclass
from functools import lru_cache
from math import ceil

import numpy as np
from scipy import fft


_BOX_MM = 9.0
_DETECTOR_MM = 6.0
_GRID_SIZES = (480, 576, 720, 864, 1152)
_JONES = {"polarizer", "waveplate"}


@dataclass(frozen=True)
class WaveResult:
    intensity: np.ndarray | None
    extent_mm: float
    transmission: float
    message: str
    camera_id: str | None


def _number(element, key, *, positive=False):
    value = float(element.params[key])
    if not np.isfinite(value) or (positive and value <= 0):
        raise ValueError(key)
    return value


def _pitch_target(path, wavelength, waist):
    """Resolve mask features and the greatest spatial frequency of each lens."""
    pitch = min(_BOX_MM / _GRID_SIZES[0], waist / 8)
    for plate in path:
        kind = plate.kind
        if kind == "lens":
            diameter = _number(plate, "diameter_mm", positive=True)
            focal = abs(_number(plate, "f_mm"))
            if not focal:
                raise ValueError("f_mm")
            # Two samples across the diffraction-limited focal spot FWHM.
            pitch = min(pitch, diameter / 8, .50 * wavelength * focal / diameter)
        elif kind == "aperture":
            pitch = min(pitch, _number(plate, "diameter_mm", positive=True) / 8)
        elif kind in ("slit", "double_slit"):
            pitch = min(pitch, _number(plate, "width_mm", positive=True) / 5)
            if kind == "double_slit":
                _number(plate, "spacing_mm", positive=True)
        elif kind == "grating":
            pitch = min(pitch, _number(plate, "period_mm", positive=True) / 8)
        elif kind == "object" and int(plate.params["pattern"]) != 3:
            feature_count = (32, 40, 8)[int(plate.params["pattern"])]
            pitch = min(pitch, _number(plate, "size_mm", positive=True) / feature_count)
    return pitch


@lru_cache(maxsize=5)
def _grid(n):
    pitch = _BOX_MM / n
    coord = (np.arange(n) - (n - 1) / 2) * pitch
    r2 = coord[:, None]**2 + coord**2
    # Absorb power traversing the boundary before it can enter at the opposite
    # edge during subsequent propagation. This taper lies outside the sensor.
    taper = np.cos(.5 * np.pi * np.clip((abs(coord) - 3.6) / .9, 0, 1))**2
    return coord, r2, taper.astype(np.float32)


@lru_cache(maxsize=80)
def _fresnel_kernel(n, wavelength, distance):
    frequency = fft.fftfreq(n, _BOX_MM / n)
    phase = -np.pi * wavelength * distance * frequency**2
    kernel = np.exp(1j * phase)
    # The phase slope of H must remain below pi per frequency sample.
    # Beyond that range a transverse component wraps in the periodic FFT box.
    kernel[abs(wavelength * distance * frequency) >= _BOX_MM / 2] = 0
    return kernel.astype(np.complex64)


def _propagate(field, wavelength, distance):
    if distance == 0:
        return field
    kernel = _fresnel_kernel(field.shape[0], wavelength, distance)
    spectrum = fft.fft2(field, overwrite_x=True)
    spectrum *= kernel
    spectrum *= kernel[:, None]
    return fft.ifft2(spectrum, overwrite_x=True)


def _interval(x, low, high, pitch):
    """Open fraction of a pixel spanning a one-dimensional hard edge."""
    return np.clip((np.minimum(x + pitch / 2, high) -
                    np.maximum(x - pitch / 2, low)) / pitch, 0, 1)


def _object_mask(coord, r2, size, pattern, pitch):
    if pattern == 2:
        return r2 <= (size / 2)**2
    x = coord / size
    step = pitch / size
    if pattern == 0:
        stem = _interval(x, -.34, -.19, step)
        height = _interval(x, -.5, .5, step)
        upper = _interval(x, .35, .5, step)
        middle = _interval(x, -.02, .13, step)
        return (height[:, None] * stem + upper[:, None] * _interval(x, -.19, .34, step)
                + middle[:, None] * _interval(x, -.19, .17, step))
    if pattern == 1:
        bars = sum(_interval(x, c - .05, c + .05, step)
                   for c in (-.4, -.2, 0., .2, .4))
        return _interval(x, -.5, .5, step)[:, None] * bars
    raise ValueError("pattern")


def _apply_spatial(field, plate, coord, r2, pitch, wavelength, notes):
    kind = plate.kind
    if kind in ("aperture", "lens"):
        radius = _number(plate, "diameter_mm", positive=True) / 2
        if kind == "lens":
            focal = _number(plate, "f_mm")
            # Filter the unrepresentable part of the pupil explicitly. A
            # quadratic phase beyond Nyquist otherwise gives spurious foci.
            max_radius = wavelength * abs(focal) / (2 * pitch)
            if max_radius < radius:
                radius = max_radius
                notes.add(f"透镜边缘相位超出采样范围，有效口径限制为 {2*radius:.2f} mm。")
            phase = np.exp((-1j * np.pi / (wavelength * focal)) * coord**2).astype(np.complex64)
            field *= phase
            field *= phase[:, None]
        field *= r2 <= radius**2
    elif kind == "object":
        pattern = int(plate.params["pattern"])
        if pattern != 3:
            field *= _object_mask(coord, r2, _number(plate, "size_mm", positive=True),
                                  pattern, pitch)
    elif kind in ("slit", "double_slit"):
        halfwidth = _number(plate, "width_mm", positive=True) / 2
        if kind == "slit":
            mask = _interval(coord, -halfwidth, halfwidth, pitch)
        else:
            halfgap = _number(plate, "spacing_mm", positive=True) / 2
            if halfgap <= halfwidth:
                mask = _interval(coord, -halfgap - halfwidth, halfgap + halfwidth, pitch)
            else:
                right = _interval(coord, halfgap - halfwidth, halfgap + halfwidth, pitch)
                mask = right + right[::-1]
        field *= mask
    elif kind == "grating":
        period = _number(plate, "period_mm", positive=True)
        # Integral of an infinite, 50% duty cycle binary amplitude grating.
        def integral(x):
            turns, phase = np.divmod(x + period / 4, period)
            return turns * (period / 2) + np.minimum(phase, period / 2)
        field *= (integral(coord + pitch / 2) - integral(coord - pitch / 2)) / pitch
    else:
        raise ValueError(f"未知元件 {kind}")


def _jones(vector, plate):
    angle = np.deg2rad(_number(plate, "angle_deg"))
    axis = np.array([np.cos(angle), np.sin(angle)])
    parallel = np.dot(axis, vector) * axis
    if plate.kind == "polarizer":
        return parallel
    delay = np.deg2rad(_number(plate, "retardance_deg"))
    return parallel + np.exp(1j * delay) * (vector - parallel)


def _detect(source, path, detector):
    wavelength = _number(source, "wavelength_nm", positive=True) * 1e-6
    waist = _number(source, "waist_mm", positive=True)
    angle = np.deg2rad(_number(source, "polarization_deg"))
    pitch_needed = _pitch_target(path, wavelength, waist)
    requested_n = ceil(_BOX_MM / pitch_needed)
    n = next((value for value in _GRID_SIZES if value >= requested_n), _GRID_SIZES[-1])
    pitch = _BOX_MM / n
    coord, r2, taper = _grid(n)
    gaussian = np.exp(-r2 / waist**2)
    launched = np.sum(gaussian**2)
    field = gaussian.astype(np.complex64)
    vector = np.array([np.cos(angle), np.sin(angle)], dtype=np.complex128)
    notes = set()
    if requested_n > n:
        notes.add("元件细节接近采样极限，细纹及衍射效率为近似值。")
    if np.exp(-2 * (3.6 / waist)**2) > .01:
        notes.add("光束延伸至计算窗口边缘，功率以窗口内入射光为基准。")

    last_z = source.z_mm
    for plate in path:
        if plate.kind in _JONES:
            vector = _jones(vector, plate)
            continue
        if plate.kind == "object" and int(plate.params["pattern"]) == 3:
            continue
        if plate.z_mm != last_z:
            field = _propagate(field, wavelength, plate.z_mm - last_z)
            field *= taper
            field *= taper[:, None]
        _apply_spatial(field, plate, coord, r2, pitch, wavelength, notes)
        last_z = plate.z_mm
    field = _propagate(field, wavelength, detector.z_mm - last_z)
    # N is a multiple of six; the same physical aperture is returned for
    # every sampling pitch. Integrate before any visual autoscaling.
    border = n // 6
    roi = field[border:-border, border:-border]
    polarized_power = np.vdot(vector, vector).real
    if polarized_power < (32 * np.finfo(float).eps)**2:
        polarized_power = 0.0
    intensity = abs(roi)**2 * np.float32(polarized_power)
    transmission = min(1., float(intensity.sum(dtype=np.float64) / launched))
    return WaveResult(intensity, _DETECTOR_MM, transmission, " ".join(sorted(notes)), detector.id)


def solve_wave(bench, camera_id=None):
    """Trace from the source to one camera. By default use the last camera.

    Cameras are nonintercepting observation planes. At coincident planes the
    source comes first, then masks in insertion order, then the camera.
    """
    elements = sorted(bench.elements, key=lambda e: (
        e.z_mm, 0 if e.kind == "source" else 2 if e.kind == "camera" else 1))
    cameras = [e for e in elements if e.kind == "camera"]

    def empty(message, ident=camera_id):
        return WaveResult(None, _DETECTOR_MM, 0., message, ident)

    if not elements:
        return empty("请先添加光源和相机。")
    if not cameras:
        return empty("请添加相机以观察光场。")
    detector = cameras[-1] if camera_id is None else next((e for e in cameras
                                                          if e.id == camera_id), None)
    if detector is None:
        return empty("所选相机不存在，请重新选择相机。")
    sources = [e for e in elements if e.kind == "source"]
    if not sources:
        return empty("请在相机上游添加光源。", detector.id)
    upstream_sources = [e for e in sources if e.z_mm <= detector.z_mm]
    if not upstream_sources:
        return empty("相机位于光源上游，请将相机移至光源右侧。", detector.id)
    if len(upstream_sources) > 1:
        return empty("该相机上游有多个光源，请保留一个入射光源。", detector.id)
    source = upstream_sources[0]
    path = [e for e in elements if source.z_mm <= e.z_mm <= detector.z_mm
            and e.kind not in ("camera", "source")]
    try:
        return _detect(source, path, detector)
    except (KeyError, TypeError, ValueError, IndexError, OverflowError) as exc:
        return empty(f"元件参数无效，请检查 {exc}。", detector.id)
