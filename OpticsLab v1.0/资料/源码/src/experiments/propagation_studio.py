"""Scalar coherent propagation. Public angular_spectrum takes SI lengths."""
from functools import lru_cache

import numpy as np
from scipy import fft

from ..model import Experiment, Knob, Result, Trace, choice, panel, wave_knob


@lru_cache(maxsize=8)
def _transfer(shape, dy, dx, wavelength, distance, bandlimit):
    fy = fft.fftfreq(shape[0], dy)[:, None]
    fx = fft.fftfreq(shape[1], dx)[None, :]
    fz2 = wavelength**-2 - fx**2 - fy**2
    fz = np.sqrt(np.maximum(fz2, 0))
    transfer = np.exp(2j * np.pi * distance * fz)
    if distance > 0:
        decay = fz2 < 0
        transfer[decay] = np.exp(-2 * np.pi * distance * np.sqrt(-fz2[decay]))
    else:
        transfer[fz2 < 0] = 0  # Stable backwards propagation of propagating orders.
    if bandlimit:
        # Local phase change of H must be less than π per frequency sample on
        # both axes. This also suppresses orders that wrap around the FFT box.
        transfer[(abs(distance * fx) > shape[1] * dx * fz / 2) |
                 (abs(distance * fy) > shape[0] * dy * fz / 2)] = 0
    return transfer


def _padding(shape, factor):
    borders = []
    for length in shape:
        extra = (factor - 1) * length
        before = (factor * length) // 2 - length // 2
        borders.append((before, extra - before))
    return tuple(borders)


def angular_spectrum(field, pitch_m, wavelength_m, z_m, *, pad_factor=1, bandlimit=False):
    """Propagate a 2D complex field, retaining the physical exp(+ikz) carrier.

    pitch_m is a scalar or (dy, dx). The output has the same coordinates and
    shape as the input. FFT boundaries are periodic; pad_factor>1 embeds an
    isolated aperture in zeros. At z<0 evanescent components are discarded.
    """
    field = np.asarray(field)
    dy, dx = (float(pitch_m),) * 2 if np.ndim(pitch_m) == 0 else map(float, pitch_m)
    if field.ndim != 2 or min(field.shape) < 1 or min(dy, dx, wavelength_m) <= 0:
        raise ValueError("A nonempty 2D field and positive sampling pitches and wavelength are required.")
    if pad_factor < 1 or int(pad_factor) != pad_factor:
        raise ValueError("pad_factor must be a positive integer.")
    if z_m == 0:
        return field.astype(np.complex128, copy=True)
    borders = _padding(field.shape, int(pad_factor))
    wave = np.pad(field, borders) if pad_factor > 1 else field
    transfer = _transfer(wave.shape, dy, dx, wavelength_m, z_m, bool(bandlimit))
    out = fft.ifft2(fft.fft2(wave) * transfer)
    if pad_factor == 1:
        return out
    return out[tuple(slice(before, before + n) for (before, _), n in zip(borders, field.shape))].copy()


def talbot_distance(period_um, wavelength_nm):
    """Full paraxial self-image distance, returned in millimetres."""
    return 2 * period_um**2 / wavelength_nm


@lru_cache(maxsize=24)
def _grating(duty):
    # Fejér-smoothed binary amplitude grating. Six retained harmonics give
    # finite edge resolution without Gibbs overshoot or negative transmission.
    n = 96
    orders = fft.fftfreq(n) * n
    coeff = duty * np.sinc(orders * duty) * np.maximum(0., 1 - abs(orders) / 7)
    return orders, coeff


def _talbot_intensity(duty, reduced_distance):
    orders, coeff = _grating(duty)
    phases = np.exp(-2j * np.pi * np.asarray(reduced_distance)[..., None] * orders**2)
    single = abs(fft.ifft(coeff * phases, axis=-1) * len(coeff))**2
    return np.concatenate([single] * 4, axis=-1)


def talbot_slice(period_um, wavelength_nm, duty, z_mm):
    x = (np.arange(384) - 192) * (period_um / 96)
    return x, _talbot_intensity(duty, z_mm / talbot_distance(period_um, wavelength_nm))


@lru_cache(maxsize=4)
def _carpet(duty, spans):
    axis = np.linspace(0, spans, int(480 * spans) + 1)
    return axis, _talbot_intensity(duty, axis).T.astype(np.float32)


def talbot(v):
    d, w, duty = v["d"], v["w"], v["duty"] / 100
    z, a = v["z"], v["a"]
    distance = talbot_distance(d, w)
    x, sample = talbot_slice(d, w, duty, z)
    ref = _talbot_intensity(duty, 0)
    displaced = np.roll(ref, 48)
    camera_y = np.linspace(-d, d, 65)
    image = panel(np.broadcast_to(sample, (len(camera_y), len(x))),
                  "接收屏强度", x, camera_y, "μm", "μm")
    spans = max(1.25, np.ceil(2 * max(z, a) / distance) / 2)
    zaxis, carpet = _carpet(duty, spans)
    space = panel(carpet, "沿程强度与两把游标", zaxis * distance, x, "z / mm", "x / μm")
    active = "a" if v["cursor"] else "z"
    space.pick_x = active
    space.paths = [([a, a], x[[0, -1]], "line"), ([z, z], x[[0, -1]], "section")]
    trace = Trace(x, [("屏上截线", sample), ("光栅原位", ref), ("错开 d/2", displaced)],
                  "当前屏面与光栅的对齐程度", "横向位置 x / μm", "I / I入")
    correlations = [np.corrcoef(sample, baseline)[0, 1] for baseline in (ref, displaced)]
    return Result([image, space], trace,
                  [("游标 B − A", f"{z - a:.3f} mm"), ("完整自像距离", f"{distance:.3f} mm"),
                   ("相关系数 原位 / 错位", f"{correlations[0]:.3f} / {correlations[1]:.3f}")],
                  "光栅沿纵向延伸。地毯图横轴为屏距，实线为 A，点划线 B 对应左图实际接收屏。")


SHAPES = ("矩孔", "圆孔", "双缝", "自由绘制", "环孔", "双圆孔")
PITCH = 2e-6
N = 256


def default_paint_mask(n=96):
    """Editable bitmap in image orientation (row zero is the top)."""
    u = (np.arange(n) + .5) / n - .5
    return (((abs(u[:, None]) < .10) & (abs(u) < .38)) |
            ((abs(u[:, None]) < .38) & (abs(u) < .10))).astype(np.uint8)


def _opened(shape, x, y, width, height, gap, bitmap):
    if shape == 0:
        return (abs(x) < width / 2) & (abs(y) < height / 2)
    if shape == 1:
        return x**2 + y**2 < (width / 2)**2
    if shape == 2:
        return (abs(abs(x) - gap / 2) < width / 2) & (abs(y) < height / 2)
    if shape == 3:
        # Pixel cells have constant transmittance. Outside the painted canvas
        # the physical plate stays opaque; translations never wrap around.
        rows, cols = bitmap.shape
        col = np.floor((x / width + .5) * cols).astype(np.intp)
        row = np.floor((.5 - y / height) * rows).astype(np.intp)
        inside = (col >= 0) & (col < cols) & (row >= 0) & (row < rows)
        return inside & bitmap[row.clip(0, rows - 1), col.clip(0, cols - 1)]
    if shape == 4:
        r2 = x**2 + y**2
        return (r2 < (width / 2)**2) & (r2 > (width / 4)**2)
    return (abs(x) - gap / 2)**2 + y**2 < (width / 2)**2


def aperture_mask(v, axis_um):
    """Area-sampled real amplitude on the square physical plate, row zero at −y."""
    shape = SHAPES.index(v["shape"]) if isinstance(v["shape"], str) else int(v["shape"])
    width, height, gap = v["width"], v["height"], v["gap"]
    theta = np.deg2rad(v["rotate"])
    c, s = np.cos(theta), np.sin(theta)
    axis = np.asarray(axis_um)
    pitch = axis[1] - axis[0]
    x = axis[None, :] - v["tx"]
    y = axis[:, None] - v["ty"]
    u0, t0 = c*x + s*y, -s*x + c*y
    bitmap = None
    subdivisions = 4
    if shape == 3:
        bitmap = np.asarray(v["_mask"] if "_mask" in v else default_paint_mask(), dtype=bool)
        if bitmap.ndim != 2 or min(bitmap.shape) < 1:
            raise ValueError("Painted aperture must be a nonempty 2D array.")
        pixel_ratio = pitch * max(bitmap.shape[0]/height, bitmap.shape[1]/width)
        subdivisions = int(np.clip(2 * np.ceil(pixel_ratio / 2), 4, 12))
    offsets = ((np.arange(subdivisions) + .5) / subdivisions - .5) * pitch
    out = np.zeros((len(axis), len(axis)))
    for ox in offsets:
        for oy in offsets:
            out += _opened(shape, u0 + c*ox + s*oy, t0 - s*ox + c*oy,
                           width, height, gap, bitmap)
    return out / subdivisions**2


@lru_cache(maxsize=5)
def _sampled_plate(shape, width, height, gap, rotate, tx, ty, bitmap_shape, pixels):
    v = dict(shape=shape, width=width, height=height, gap=gap, rotate=rotate, tx=tx, ty=ty)
    if bitmap_shape:
        v["_mask"] = np.frombuffer(pixels, dtype=np.bool_).reshape(bitmap_shape)
    axis_um = (np.arange(N) - N//2) * (PITCH * 1e6)
    return aperture_mask(v, axis_um)


def fresnel_screen(field, pitch_m, wavelength_m, z_m):
    """Scaled Fresnel and Fraunhofer fields in the same physical screen plane.

    Both complex amplitudes are referred to exp(ikz + ik(x²+y²)/2z).
    Coordinates are metres; intensities are relative to unit incident irradiance.
    Twofold zero padding samples the central N pixels of the diffraction field.
    """
    field = np.asarray(field)
    if field.ndim != 2 or field.shape[0] != field.shape[1] or z_m <= 0:
        raise ValueError("A square field and a positive screen distance are required.")
    n = field.shape[0]
    scale = wavelength_m * z_m
    x = (np.arange(n) - n//2) * pitch_m
    chirp = np.exp(1j * np.pi * (x[:, None]**2 + x[None, :]**2) / scale)
    borders = _padding(field.shape, 2)
    start = n - n//2
    cut = slice(start, start + n)

    def integral(amplitude):
        padded = np.pad(amplitude, borders)
        spectrum = fft.fftshift(fft.fft2(fft.ifftshift(padded)))[cut, cut]
        return spectrum * (pitch_m**2 / (1j * scale))

    coords = (np.arange(n) - n//2) * scale / (2 * n * pitch_m)
    return coords, integral(field * chirp), integral(field)


def aperturefield(v):
    shape = SHAPES.index(v["shape"]) if isinstance(v["shape"], str) else int(v["shape"])
    bitmap = None
    if shape == 3:
        bitmap = np.asarray(v["_mask"] if "_mask" in v else default_paint_mask(), dtype=np.bool_)
    mask = _sampled_plate(shape, *(v[k] for k in ("width", "height", "gap", "rotate", "tx", "ty")),
                          bitmap.shape if bitmap is not None else (), bitmap.tobytes() if bitmap is not None else b"")
    lam, z = v["w"] * 1e-9, v["z"] * .001
    entrance = (np.arange(N) - N//2) * PITCH
    comparison = bool(v["limit"])
    # This is where the scaled Fresnel grid equals the near-field pixel pitch.
    # Beyond this distance even a point on the edge of the input plane meets
    # the Nyquist condition for the input quadratic phase.
    transition = 2 * N * PITCH**2 / lam
    if z < transition:
        field = angular_spectrum(mask, PITCH, lam, z, pad_factor=2, bandlimit=True)
        # The transfer spectrum is referenced to the physical carrier. The
        # measured relative phase is referred to an on-axis plane wave here.
        field *= np.exp(-2j * np.pi * z / lam)
        coords = entrance
        approx = None
        reference = "平面参考波"
        solver = "带限角谱"
    else:
        coords, exact, approx = fresnel_screen(mask, PITCH, lam, z)
        field = exact
        # Keep the actual calibrated central region. The geometrical extent
        # plus several diffraction widths remains in view throughout a scan.
        width = min(v["width"], v["height"]) if shape in (0, 2, 3) else v["width"]
        half = min(N//2, max(32, int(np.ceil((N*PITCH/2 + 3.5*lam*z/(width*1e-6)) / (coords[1]-coords[0])))))
        region = slice(N//2 - half, N//2 + half)
        field = field[region, region]
        approx = approx[region, region]
        coords = coords[region]
        reference = "同轴球面参考波"
        solver = "缩放菲涅耳积分"
    intensity = abs(field)**2
    x = coords * 1e3
    pixel = (coords[1] - coords[0])
    p0 = panel(intensity, "接收屏强度", x, x)
    p1 = panel(mask, "孔径振幅透射率", entrance*1e6, entrance*1e6, "μm", "μm")
    phase_field, phase_x = field, x
    if comparison:
        if approx is None:
            far_axis, _, phase_field = fresnel_screen(mask, PITCH, lam, z)
            phase_x = far_axis * 1e3
        else:
            phase_field = approx
        reference = "同轴球面参考波"
    phase_weight = abs(phase_field)**2
    phase = np.where(phase_weight > phase_weight.max()*1e-6, np.angle(phase_field)/np.pi, 0)
    phase_title = "远场近似相位 / π" if comparison else "屏上相对相位 / π"
    p2 = panel(phase, phase_title, phase_x, phase_x, palette="signed")
    for p in (p0, p1, p2):
        p.equal = True
    row = len(x)//2
    p0.paths = [(x[[0, -1]], [0, 0], "line")]
    curves = [("屏上强度截线", intensity[row])]
    if approx is not None:
        curves.append(("夫琅禾费近似", abs(approx[row])**2))
    trace = Trace(x, curves, "穿过光轴的水平截线", "屏坐标 x / mm", "I / I入")
    filled = np.nonzero(mask > 0)
    if len(filled[0]):
        # Radius about the centroid characterises the illuminated object's own
        # Fresnel number. A clipped plate is measured after clipping.
        weight = mask.sum()
        cx = np.dot(entrance, mask.sum(axis=0)) / weight
        cy = np.dot(entrance, mask.sum(axis=1)) / weight
        radius2 = np.max((entrance[filled[1]] - cx)**2 + (entrance[filled[0]] - cy)**2)
    else:
        radius2 = 0.
    power = (mask**2).sum() * PITCH**2
    collected = intensity.sum() * pixel**2 / power if power else 0.
    border = any(np.any(edge) for edge in (mask[0], mask[-1], mask[:, 0], mask[:, -1]))
    note = "孔径触及底板边缘，板外部分遮光。" if border else ""
    readings = [("菲涅耳数 R²/(λz)", f"{radius2 / (lam*z):.3f}"),
                ("屏采样间距", f"{pixel*1e6:.2f} μm"),
                ("屏内采集 / 透过功率", f"{100*collected:.1f} %")]
    if comparison:
        # The first derivative of the Fourier phase at f=0 measures the
        # transmitted-amplitude centroid, even for an asymmetric drawing.
        slope = -2*np.pi / (lam*z) * 1e-3
        gradients = f"{slope*cx:.2f} / {slope*cy:.2f} rad/mm" if len(filled[0]) else "无透光区"
        readings.append(("远场轴心相位斜率 x / y", gradients))
    return Result([p0, p1, p2], trace, readings,
                  f"{solver}，相位相对{reference}，灰色为 0，黑/白为 −π/+π。强度低于峰值百万分之一处不显示相位。{note}")


WAVELENGTH = Knob("w", "波长 λ", "nm", 420, 680, 1, 500)
EXPERIMENTS = (
    Experiment("talbot", "泰伯自成像", "教材 §7.4.2 · 光栅的菲涅耳衍射",
               "在光栅后移动接收屏，比对原位与半周期错位的条纹，用两个轴向游标测量完整自像距离。",
               "周期从 20 μm 改成 40 μm，横向条纹和轴向复现距离各扩大了几倍？",
               "zᵀ = 2d²/λ，Uₘ(z) = Uₘ(0) exp(−iπλzm²/d²)",
               "单色平面波照亮一维无限周期振幅栅。傍轴菲涅耳传播保留 ±6 级并平滑栅线边缘，接收屏取中央四个周期。",
               (WAVELENGTH, Knob("d", "光栅周期 d", "μm", 16, 48, .5, 20),
                Knob("duty", "光栅名义开口比", "%", 20, 80, 1, 45),
                Knob("z", "接收屏 / 游标 B", "mm", 0, 12, .005, .8),
                Knob("a", "参考游标 A", "mm", 0, 12, .005, 0),
                choice("cursor", "点击地毯图放置", ("接收屏 B", "参考游标 A"))), talbot),
    Experiment("aperturefield", "二维孔径与角谱传播", "教材 §6.3.3、§7.3–7.4 · 角谱与平面衍射",
               "用矩孔、环孔或亲手画的透光图形照射接收屏，测量移动和旋转孔径产生的强度及相位变化。",
               "平移孔径后，近屏影像怎样移动？在夫琅禾费近似下，平移量又如何体现在远场相位上？",
               "U(z) = ℱ⁻¹{ℱ[U₀] exp(i k_z z)}，I = |U|²",
               "空气中单色标量平面波，薄振幅孔径。近屏采用零填充带限角谱，较远处采用采样间距随距离改变的傍轴菲涅耳积分。",
               (wave_knob(), choice("shape", "透光孔径", SHAPES),
                Knob("width", "孔宽 / 外径", "μm", 32, 220, 2, 112),
                Knob("height", "孔高 / 画板高度", "μm", 32, 220, 2, 160),
                Knob("gap", "双孔中心距", "μm", 48, 240, 2, 128),
                Knob("rotate", "孔径逆时针旋转", "°", -180, 180, 1, 0),
                Knob("tx", "孔径平移 x", "μm", -240, 240, 2, 0),
                Knob("ty", "孔径平移 y", "μm", -240, 240, 2, 0),
                Knob("z", "接收屏距离 z", "mm", .1, 240, .1, 2),
                choice("limit", "相位分析", ("实际屏距", "夫琅禾费近似"))), aperturefield),
)

PRESETS = {
    "talbot": (("半距 · 错半个周期", {"z": .8}),
               ("整距 · 原位自像", {"z": 1.6}), ("周期加倍 · 整距", {"d": 40, "z": 6.4}),
               ("四分之一距离", {"z": .4})),
    "aperturefield": (("矩孔近屏", {}), ("双缝远屏", {"shape": 2, "width": 40, "z": 100}),
                      ("环孔传播", {"shape": 4, "width": 160, "z": 18}),
                      ("自绘孔径", {"shape": 3, "width": 192, "height": 192}),
                      ("平移与远场相位", {"limit": 1, "tx": 32, "z": 80})),
}
SCAN_KEYS = {"talbot": "z", "aperturefield": "z"}
ENABLED = {"aperturefield": lambda v: {"height": int(v["shape"]) in (0, 2, 3),
                                      "gap": int(v["shape"]) in (2, 5)}}
