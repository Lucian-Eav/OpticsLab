"""Sample diffracting routes in moving transverse frames along the 3-D trace."""
from dataclasses import replace
from functools import lru_cache

import numpy as np
from scipy import fft
from scipy.ndimage import map_coordinates

from .space_model import frame
from .space_trace import trace as geometric_trace
from .space_optics import field_transmission, grating_mask, other_mask
from .space_films import stack_transmission
from .space_polar import camera_jones, uses_polarization


_MASKS = {"aperture", "object", "slit", "double_slit", "grating", "disk_stop", "zone_plate", "air_gap"}


def _direction(segment):
    delta = np.subtract(segment.end, segment.start)
    return delta / np.linalg.norm(delta)


@lru_cache(maxsize=40)
def _kernel(n, span, wavelength, distance):
    frequencies = fft.fftfreq(n, d=span/n)
    phase = np.exp(-1j * np.pi * wavelength * distance * frequencies**2)
    phase[abs(wavelength * distance * frequencies) >= span/2] = 0
    return phase.astype(np.complex64)


def _propagate(field, span, wave, distance):
    kernel = _kernel(len(field), span, wave, distance)
    spectrum = fft.fft2(field, overwrite_x=True)
    spectrum *= kernel
    spectrum *= kernel[:, None]
    return fft.ifft2(spectrum, overwrite_x=True)


def _mask(field, e, x, y, wave, pitch, notes, projected_x):
    p = e.params
    radius = p["diameter_mm"] / 2
    if e.kind == "lens":
        f = p["f_mm"]
        if radius > wave*abs(f)/(2*pitch):
            radius = wave*abs(f)/(2*pitch)
            notes.add(f"透镜受采样限制，有效口径 {2*radius:.2f} mm。")
        field *= np.exp(-1j*np.pi*(x*x + y*y)/(wave*f)).astype(np.complex64)
    field *= x*x + y*y <= radius**2
    if e.kind == "grating":
        period, duty = p["period_mm"], p["duty"]
        if period < 2 * max(projected_x):
            raise _SamplingLimit("当前采样无法分辨光栅周期。请缩小相机视场或增大栅距。")
        if period * min(duty, 1-duty) < 2 * max(projected_x):
            notes.add("光栅细纹接近采样间隔，高级衍射效率为近似。")
        field *= grating_mask(x, period, duty, projected_x)
    elif e.kind == "air_gap":
        from .space_optics import gap_reflection
        gradient = abs(p["wedge_mrad"])*1e-3 + (radius/p["radius_mm"] if p["radius_mm"] else 0)
        if gradient*pitch > wave/4:
            raise _SamplingLimit("气膜等厚纹超过采样范围，请减小楔角、减小口径或增大曲率半径。")
        field *= gap_reflection(e, x, y, wave*1e6)
    elif e.kind in ("zone_plate", "disk_stop"):
        if e.kind == "zone_plate":
            outer_zone = p["design_wavelength_nm"] * 1e-6 * p["design_f_mm"] / (2*radius)
            if outer_zone < pitch:
                raise _SamplingLimit("最外侧波带小于采样间隔。请减小波带片直径或延长设计焦距。")
            if outer_zone < 2*pitch:
                notes.add("最外侧波带接近采样间隔，聚焦效率为近似。")
        field *= other_mask(e, x, y, pitch)
    elif e.kind in ("bandpass", "nd_filter"):
        field *= field_transmission(e, wave*1e6)
    elif e.kind == "film_stack":
        field *= stack_transmission(e, wave*1e6)
    elif e.kind in ("slit", "double_slit"):
        half = p["width_mm"]/2
        distance = abs(x) if e.kind == "slit" else abs(abs(x)-p["spacing_mm"]/2)
        field *= np.clip((half - distance)/pitch + .5, 0, 1)
    elif e.kind == "object":
        size = p["size_mm"]
        x, y = x/size, y/size
        if p["pattern"] == 0:
            mask = ((x >= -.34) & (x <= -.19) & (abs(y) <= .5)
                    | (x >= -.34) & (x <= .34) & (y >= .35) & (y <= .5)
                    | (x >= -.34) & (x <= .17) & (y >= -.02) & (y <= .13))
        elif p["pattern"] == 1:
            mask = (abs(y) <= .5) & (abs(x) <= .45) & (abs((x+.1) % .2 - .1) <= .05)
        else:
            mask = x*x + y*y <= .25
        field *= mask


class _SamplingLimit(ValueError):
    pass


def _route_field(route, parts, wavelength, span, n, sensor_xy, ref_length, notes):
    source = parts[route[0].start_id]
    u, v, _ = frame(source)
    waist = source.params["waist_mm"]
    pitch = span/n
    coord = (np.arange(n) - (n-1)/2)*pitch
    x, y = coord[None, :], coord[:, None]
    field = (np.sqrt(2/np.pi)/waist*np.exp(-(x*x + y*y)/waist**2)).astype(np.complex64)
    taper = np.cos(.5*np.pi*np.clip((abs(coord)/span - .40)/.10, 0, 1))**2
    length = 0.
    for i, seg in enumerate(route):
        d = _direction(seg)
        distance = float(np.linalg.norm(np.subtract(seg.end, seg.start)))
        length += distance
        field = _propagate(field, span, wavelength, distance)
        optic = parts[seg.hit_id]
        a, b, normal = frame(optic)
        cosine = float(d @ normal)
        offset = np.subtract(seg.end, optic.position)
        if optic.kind in ("camera","probe"):
            xx, yy = sensor_xy
            delta = -offset
            def project(vector):
                return (delta @ vector) + (a @ vector)*xx + (b @ vector)*yy
            iu, iv = project(u)/pitch + (n-1)/2, project(v)/pitch + (n-1)/2
            sample = map_coordinates(field, [iv, iu], order=1, mode="constant")
            slope = project(d)
            # The area Jacobian converts transverse irradiance into sensor irradiance.
            return (sample * np.sqrt(abs(cosine)) *
                    np.exp(2j*np.pi*(np.remainder(length-ref_length, wavelength)+slope)/wavelength))
        field *= taper[:, None]
        field *= taper
        # Intersect parallel rays from the transverse sampling plane with the optic.
        tangent_u = u - d * (normal @ u)/cosine
        tangent_v = v - d * (normal @ v)/cosine
        mx = (offset @ a) + (tangent_u @ a)*x + (tangent_v @ a)*y
        my = (offset @ b) + (tangent_u @ b)*x + (tangent_v @ b)*y
        if optic.kind == "lens":
            if abs(cosine) < .995 or np.linalg.norm(offset) > .02:
                raise _SamplingLimit("衍射光路中的薄透镜需近轴对中；请调整透镜位置与朝向。")
        if optic.kind == "film_stack" and abs(cosine) < .995:
            raise _SamplingLimit("薄膜叠层仅支持近法向入射，请将叠层法线与入射光束对齐。")
        if optic.kind == "air_gap" and abs(cosine) < .995:
            raise _SamplingLimit("反射气膜使用正入射、展开反射端口，请对准入射光束。")
        projected = (pitch*abs(tangent_u @ a), pitch*abs(tangent_v @ a))
        _mask(field, optic, mx, my, wavelength, pitch, notes, projected)
        if optic.kind == "phase_plate":
            field *= np.exp(1j*np.deg2rad(optic.params["phase_deg"]))
        if optic.kind in ("mirror", "splitter"):
            reflected = optic.kind == "mirror" or np.dot(_direction(route[i+1]), normal)*cosine < 0
            if optic.kind == "splitter":
                r = optic.params["reflectance"]
                field *= 1j*np.sqrt(r) if reflected else np.sqrt(1-r)
            else:
                field *= -1
            if reflected:
                # Reflect both transverse axes. This preserves the parity of an image.
                u = u - 2*np.dot(u, normal)*normal
                v = v - 2*np.dot(v, normal)*normal
    raise _SamplingLimit("此光路没有终止于所选相机。")


def _monochromatic(scene, camera_id=None):
    # The chief ray locates the finite holder, not the transmitted power. Apply
    # the displaced circular opening to the incident field in _route_field.
    has_mask = any(e.kind in _MASKS for e in scene.elements)
    result = geometric_trace(scene, camera_id, sample_pupil=has_mask)
    if not result.arrivals or not has_mask:
        return result
    parts = {e.id: e for e in scene.elements}
    if not any(parts[seg.hit_id].kind in _MASKS for route in result.routes for seg in route):
        return result
    if any(parts[seg.hit_id].kind == "interface" for route in result.routes for seg in route):
        return replace(result, intensity=None, power=0.,
                       message="含介质折射支路的衍射场暂不支持。单独观察界面的反射、折射或在空气中观察孔径衍射。")
    if any(parts[seg.hit_id].kind in ("directional_coupler", "ring_chip")
           for route in result.routes for seg in route):
        return replace(result, intensity=None, power=0.,
                       message="芯片端口采用匹配单模输入，尚不能将自由空间衍射图样耦合到芯片模式。")
    if len(result.routes) > 8 or sum(map(len, result.routes)) > 80:
        return replace(result, intensity=None, power=0., message="衍射计算超出当前支路预算，请减少重复往返或移走部分分束镜。")
    source = parts[result.routes[0][0].start_id]
    if abs(source.params.get("medium_n", 1.)-1.) > 1e-8:
        return replace(result, intensity=None, power=0., message="衍射场传播使用空气环境，请将发射侧折射率设为 1。")
    wave = source.params["wavelength_nm"] * 1e-6
    width = result.width_mm
    span = max(4.5, width*1.5, 6.*source.params["waist_mm"])
    n = 768
    sensor_n = 320
    coords = (np.arange(sensor_n)-(sensor_n-1)/2) * (width/sensor_n)
    xy = np.meshgrid(coords, coords)
    notes = {note for note in result.diagnostics if '相机' in note}
    if span/n > .014:
        notes.add(f"采样间隔 {1000*span/n:.0f} µm，细纹读数为近似。")
    directions = [_direction(route[-1]) for route in result.routes]
    camera = parts[result.routes[0][-1].hit_id]
    cu, cv, cn = frame(camera)
    if any(abs(d @ cn)<.94 for d in directions):
        notes.add("斜探测面采用薄束投影近似。")
    for i, d in enumerate(directions):
        for d2 in directions[i+1:]:
            if max(abs((d-d2) @ cu), abs((d-d2) @ cv))*width/sensor_n > wave/2:
                return replace(result, intensity=None, power=0., message="合束夹角过大，条纹小于像素采样间隔；请缩小探测宽度或减小光束夹角。")
    vector = uses_polarization(scene.elements)
    try:
        field = 0.
        for route in result.routes:
            branch = _route_field(route, parts, wave, span, n, xy, result.paths_mm[0], notes)
            field = field + (camera_jones(route, parts)[:, None, None] * branch if vector else branch)
    except _SamplingLimit as exc:
        return replace(result, intensity=None, power=0., message=str(exc))
    if "近法向" in result.message:
        notes.add("近法向薄膜模型已排除部分斜入射光路。")
    msg = "菲涅耳衍射 · 空气中近轴传播。" + " ".join(sorted(notes))
    squared = abs(field)**2
    irradiance = (squared.sum(axis=0) if vector else squared).astype(np.float32)
    detected_power = float(irradiance.sum(dtype=np.float64) * (width/sensor_n)**2)
    return replace(result, intensity=irradiance, power=detected_power, message=msg)


def trace(scene, camera_id=None):
    """Different spectral lines deposit independent powers on the same sensor."""
    source = next((e for e in scene.elements if e.kind == "source"), None)
    if source is None or source.params.get("spectrum_mode", 0) == 0:
        return _monochromatic(scene, camera_id)
    share = source.params["second_fraction"]
    lines = ((source.params["wavelength_nm"], 1-share), (source.params["second_nm"], share))
    outputs = []
    for wavelength, weight in lines:
        if weight <= 0:
            continue
        emitter = replace(source, params={**source.params, "spectrum_mode": 0, "wavelength_nm": wavelength})
        monochromatic = replace(scene, elements=tuple(emitter if e.id == source.id else e for e in scene.elements))
        outputs.append((_monochromatic(monochromatic, camera_id), weight))
    first = outputs[0][0]
    messages = " ".join(dict.fromkeys(item.message for item, _ in outputs))
    if any(item.intensity is None for item, _ in outputs):
        return replace(first, intensity=None, power=0., message=messages)
    # If one line drops below the tracing threshold it has an empty (257²)
    # image. Its zero power contributes on any sensor grid.
    live = [(item, weight) for item, weight in outputs if item.power > 0]
    if live:
        reference = live[0][0]
        if any(item.intensity.shape != reference.intensity.shape for item, _ in live):
            return replace(first, intensity=None, power=0., message="双线光路在相机的采样网格不一致。")
        image = sum(item.intensity*weight for item, weight in live)
    else:
        image = first.intensity*0
    geometry = max((item for item, _ in outputs), key=lambda item: item.arrivals)
    return replace(geometry, intensity=image, power=sum(item.power*weight for item, weight in outputs),
                   message="双谱线按功率叠加。 " + messages)
