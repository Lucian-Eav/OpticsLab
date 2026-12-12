"""One-dimensional wave packets. Lengths are µm and times are fs."""

from functools import lru_cache

import numpy as np

from ..model import Experiment, Knob, Result, Trace, choice, panel


C = 0.299792458
F0 = 0.400  # cycles/fs = 400 THz
W0 = 2 * np.pi * F0
SOURCE = "教材第 1–2 章 · 波包与色散拓展"
BEAT_Z = np.linspace(0, 12, 541)
BEAT_T = np.linspace(-50, 150, 801)
RESPONSE = Knob("response", "探测响应半高宽", "fs", 0, 20, 1, 0)


def beat_fields(v, z, t):
    """Return instantaneous E, signed amplitude and optical-cycle-averaged I."""
    z, t = np.asarray(z), np.asarray(t)
    retarded = t - v["n_group"] * z / C
    bandwidth = v["delta"] * 1e-3  # THz → cycles/fs
    if v["mode"] == 0:
        amplitude = np.cos(np.pi * bandwidth * retarded)
    else:
        fwhm = 2 * np.log(2) / (np.pi * bandwidth)
        amplitude = np.exp(-2 * np.log(2) * (retarded / fwhm) ** 2)
    carrier = np.cos(W0 * (t - v["n_phase"] * z / C))
    return amplitude * carrier, amplitude, amplitude**2


def _beat_intensity(v, z, t, response):
    """Exact convolution of the ideal intensity with a unit-area Gaussian."""
    retarded = np.asarray(t) - v["n_group"] * np.asarray(z) / C
    bandwidth = v["delta"] * 1e-3
    if v["mode"] == 0:
        contrast = np.exp(-(np.pi * bandwidth * response) ** 2 / (4 * np.log(2)))
        return (1 + contrast * np.cos(2 * np.pi * bandwidth * retarded)) / 2
    width = 2 * np.log(2) / (np.pi * bandwidth)
    observed = np.hypot(width, response)
    return (width / observed) * np.exp(-4 * np.log(2) * (retarded / observed) ** 2)


@lru_cache(maxsize=3)
def _beat_map(mode, delta, n_phase, n_group, detector, response):
    v = dict(mode=mode, delta=delta, n_phase=n_phase, n_group=n_group)
    z, t = BEAT_Z[None, :], BEAT_T[:, None]
    signal = _beat_intensity(v, z, t, response) if detector else beat_fields(v, z, t)[0]
    return signal.astype(np.float32)


def _guides(image, za, zb, time):
    image.paths = [
        ([za, za], image.ylim, "section"),
        ([zb, zb], image.ylim, "section"),
        (image.xlim, [time, time], "line"),
    ]


def beats(v):
    za, zb = v["probe_a"], v["probe_b"]
    view = v["view"]
    detector = view == 2
    response = v.get("response", 0)
    image = panel(
        _beat_map(v["mode"], v["delta"], v["n_phase"], v["n_group"], detector, response if detector else 0),
        "慢探测强度 I(z,t)" if detector else "瞬时电场 E(z,t)",
        BEAT_Z, BEAT_T, "z / μm", "t / fs", "intensity" if detector else "signed",
    )
    _guides(image, za, zb, v["time"])
    if view == 0:
        field, env, _ = beat_fields(v, BEAT_Z, v["time"])
        trace = Trace(
            BEAT_Z, [("瞬时电场", field), ("包络上界", abs(env)), ("包络下界", -abs(env))],
            f"空间快照  t = {v['time']:.0f} fs", "位置 z / μm", "E / E₀",
        )
    else:
        t = np.linspace(-60, 160, 1761)
        curves = [(f"{name} · {z:g} μm", _beat_intensity(v, z, t, response)
                   if detector else beat_fields(v, z, t)[0])
                  for name, z in (("A", za), ("B", zb))]
        trace = Trace(
            t, curves, "双探针的周期平均强度" if detector else "双探针的瞬时电场",
            "时间 t / fs", "I / I₀" if detector else "E / E₀", v["time"],
        )
    delay = (zb - za) * v["n_group"] / C
    period = (f"强度拍周期 {1000 / v['delta']:.1f} fs。"
              if v["mode"] == 0
              else f"光学强度半高全宽 {2000 * np.log(2) / (np.pi * v['delta']):.1f} fs。")
    return Result(
        [image], trace,
        [("相速度 vφ", f"{C / v['n_phase']:.3f} μm/fs"),
         ("群速度 vg", f"{C / v['n_group']:.3f} μm/fs"),
         ("同一包络峰 B−A", f"{delay:.1f} fs")],
        period + "竖线为 A、B 探针，横线为当前时刻。"
        + ("灰度显示周期平均强度。" if detector else "瞬时电场黑为负、灰为零、白为正。")
        + (f"强度探测采用 {response:g} fs 高斯响应。" if response else ""),
    )


# Frequencies follow E ∝ exp[i k(ω)z − iωt]. NumPy's forward FFT thus
# synthesizes the time envelope from the spectrum. The padded time window
# contains both probes and the broadened pulse throughout the knob ranges.
DT = 0.25
NFFT = 4096
TIME = (np.arange(NFFT) - NFFT // 2) * DT
OMEGA = 2 * np.pi * np.fft.fftfreq(NFFT, DT)


def _config(v):
    return (v["medium"], v["duration"], v["chirp"], v["gvd"] if v["medium"] == 1 else 0)


@lru_cache(maxsize=4)
def _medium_spectrum(config):
    medium, width, chirp, beta2 = config
    transform_limited = np.exp(-2 * np.log(2) * (TIME / width) ** 2)
    source = np.fft.ifft(np.fft.ifftshift(transform_limited)) * np.exp(0.5j * chirp * OMEGA**2)
    omega = W0 + OMEGA
    if medium == 2:
        # Retarded, passive oscillator. The square root has Re(n)>0 and,
        # for positive frequencies, Im(n)>=0 (no gain).
        u = omega / (2 * np.pi * 0.435)
        n = np.sqrt(1.45**2 + 0.020 / (1 - u**2 - 0.080j * u))
        k = n * omega / C
    else:
        k = 1.50 * omega / C + 0.5 * beta2 * OMEGA**2
    return source, k


def _synthesize(config, z):
    source, k = _medium_spectrum(config)
    spectrum = source * np.exp(1j * np.asarray(z)[..., None] * k)
    envelope = np.fft.fftshift(np.fft.fft(spectrum, axis=-1), axes=-1)
    return envelope, spectrum


@lru_cache(maxsize=16)
def _probe(config, z):
    envelope, spectrum = _synthesize(config, z)
    intensity = np.abs(envelope) ** 2
    return intensity, (envelope * np.exp(-1j * W0 * TIME)).real, np.abs(spectrum) ** 2


@lru_cache(maxsize=24)
def _response_kernel(response):
    sigma = response / (2 * np.sqrt(2 * np.log(2))) / DT
    radius = int(np.ceil(6 * sigma))
    kernel = np.exp(-0.5 * (np.arange(-radius, radius + 1) / sigma) ** 2)
    return kernel / kernel.sum()


@lru_cache(maxsize=24)
def _detected_probe(config, z, response):
    raw = _probe(config, z)[0]
    if not response:
        return raw
    return np.convolve(raw, _response_kernel(response), mode="same")


def _peak_and_width(intensity):
    """Parabolic peak and linearly interpolated FWHM of its connected lobe."""
    peak = int(np.argmax(intensity))
    left, mid, right = intensity[peak - 1:peak + 2]
    delta = (right - left) / (2 * (2 * mid - left - right))
    t_peak = TIME[peak] + DT * delta
    half = (mid + 0.25 * (right - left) * delta) / 2
    i = np.flatnonzero(intensity[:peak] < half)[-1]
    j = peak + np.flatnonzero(intensity[peak:] < half)[0]
    t_left = TIME[i] + DT * (half - intensity[i]) / (intensity[i + 1] - intensity[i])
    t_right = TIME[j - 1] + DT * (half - intensity[j - 1]) / (intensity[j] - intensity[j - 1])
    return t_peak, t_right - t_left


@lru_cache(maxsize=2)
def _pulse_maps(config, length):
    # Compute once per source/slab; moving the clock or probes reuses the FFTs.
    z = np.linspace(0, length, max(121, int(np.ceil(20 * length)) + 1))
    ia = _probe(config, 0)[0]
    ib = _probe(config, length)[0]
    visible = (ia > ia.max() * 1e-8) | (ib > ib.max() * 1e-8) | ((TIME >= -40) & (TIME <= 200))
    lo, hi = np.flatnonzero(visible)[[0, -1]]
    margin = len(_response_kernel(RESPONSE.high)) // 2
    region = slice(max(0, lo - margin), min(NFFT, hi + 1 + margin))
    time = TIME[region]
    # The plots and the tabletop use the same time and distance samples.
    intensity = np.empty((NFFT, len(z)), dtype=np.float32)
    field = np.empty((len(time), len(z)), dtype=np.float32)
    carrier = np.exp(-1j * W0 * time)
    for start in range(0, len(z), 16):
        cols = slice(start, start + 16)
        envelope = _synthesize(config, z[cols])[0]
        intensity[:, cols] = (np.abs(envelope) ** 2).T
        field[:, cols] = (envelope[:, region] * carrier).real.T
    return z, time, field, intensity, region


@lru_cache(maxsize=2)
def _detected_map(config, length, response):
    _, _, _, intensity, region = _pulse_maps(config, length)
    if not response:
        return intensity[region]
    kernel = _response_kernel(response).astype(np.float32)
    radius = len(kernel) // 2
    # Include measured data outside the display rectangle. Beyond the padded
    # FFT time window the isolated pulse is zero, never continued periodically.
    start, stop = region.start - radius, region.stop + radius
    signal = intensity[max(0, start):min(NFFT, stop)]
    signal = np.pad(signal, ((max(-start, 0), max(stop - NFFT, 0)), (0, 0)))
    return np.column_stack([np.convolve(column, kernel, mode="valid") for column in signal.T])


def pulse_snapshot(v):
    """Tabletop snapshot (z in µm, instantaneous E, detector intensity)."""
    z, time, field, intensity, region = _pulse_maps(_config(v), v["length"])
    pos = np.clip((v["time"] - time[0]) / DT, 0, len(time) - 1)
    low = int(pos)
    high = min(low + 1, len(time) - 1)
    frac = pos - low
    current_field = field[low] * (1 - frac) + field[high] * frac
    current_intensity = intensity[region.start + low] * (1 - frac) + intensity[region.start + high] * frac
    return z, current_field, current_intensity


def pulse(v):
    config, length, view = _config(v), v["length"], v["view"]
    response = v.get("response", 0)
    z, t, field, _, region = _pulse_maps(config, length)
    za, zb = (length * v[key] / 100 for key in ("probe_a", "probe_b"))
    measured = [_detected_probe(config, position, response) for position in (za, zb)]
    peaks, widths = zip(*(_peak_and_width(signal) for signal in measured))
    energy_in = _detected_probe(config, 0, response).sum()
    energy_out = _detected_probe(config, length, response).sum()
    image = panel(
        field if view == 2 else _detected_map(config, length, response),
        "瞬时电场 E(z,t)" if view == 2 else "探测强度 I(z,t)",
        z, t, "z / μm", "t / fs", "signed" if view == 2 else "intensity",
    )
    _guides(image, za, zb, v["time"])
    if view == 1:
        source, exit = _probe(config, 0), _probe(config, length)
        frequency = np.fft.fftshift(F0 + OMEGA / (2 * np.pi)) * 1000
        spectrum0 = np.fft.fftshift(source[2]) / source[2].max()
        spectrum1 = np.fft.fftshift(exit[2]) / source[2].max()
        visible = spectrum0 > 1e-8
        trace = Trace(
            frequency[visible], [("入射", spectrum0[visible]), ("出射", spectrum1[visible])],
            "入射与出射的能量谱", "光频率 f / THz", "S / S入,max", F0 * 1000,
        )
    else:
        signals = [_probe(config, p)[1] for p in (za, zb)] if view == 2 else measured
        curves = [(f"{name} · {position:g} μm", signal[region])
                  for name, position, signal in zip(("A", "B"), (za, zb), signals)]
        trace = Trace(
            t, curves, "双探针瞬时电场" if view == 2 else "双探针强度与到达时刻",
            "时间 t / fs", "E / E₀" if view == 2 else "I / I₀", v["time"],
        )
    return Result(
        [image], trace,
        [("峰值延迟 B−A", f"{peaks[1] - peaks[0]:.1f} fs"),
         ("强度半高宽 A / B", f"{widths[0]:.1f} / {widths[1]:.1f} fs"),
         ("末端能量透过率", f"{100 * energy_out / energy_in:.1f}%")],
        "竖线为 A、B 探针，横线为当前时刻。"
        + ("黑灰白显示有符号电场。" if view == 2 else "强度以变换极限脉冲的峰值为 1。")
        + (f"强度读数采用 {response:g} fs 高斯响应。" if response else ""),
    )


EXPERIMENTS = (
    Experiment(
        "beats", "拍频、波包与群速度", SOURCE,
        "追踪载波波峰和包络峰，用两个探针对照瞬时电场与探测强度。",
        "保持相折射率不变，增大群折射率，哪种峰会更晚到达探针 B？",
        "E = A(t − z/vg) cos[ωc(t − z/vφ)]，I/I₀ = |A|²",
        "一维窄带波包，载频 400 THz，k(ω) 在带宽内线性。双频的强度拍周期为 1/Δf，"
        "高斯模式的 Δf 为强度谱半高全宽，Δt·Δf = 0.441。慢探测器对光载波取平均，仍分辨包络。",
        (choice("mode", "波源", ("双频拍波", "高斯波包")),
         choice("view", "观测量", ("空间电场与包络", "双探针瞬时电场", "双探针探测强度")),
         Knob("delta", "频差 / 高斯谱宽", "THz", 10, 60, 1, 25),
         Knob("n_phase", "相折射率 nφ", "", 1, 2.2, 0.01, 1.5),
         Knob("n_group", "群折射率 ng", "", 1, 2.2, 0.01, 1.65),
         Knob("time", "演化时间", "fs", 0, 100, 1, 30),
         Knob("probe_a", "探针 A 位置", "μm", 0, 12, 0.1, 0),
         Knob("probe_b", "探针 B 位置", "μm", 0, 12, 0.1, 10), RESPONSE),
        beats,
    ),
    Experiment(
        "pulse", "脉冲展宽与色散补偿", SOURCE,
        "比较高斯脉冲穿过三种介质后的到达时刻、半高全宽、频谱和能量。",
        "把介质总色散 β₂L 调到与入射啁啾大小相等、符号相反，出射脉宽会变成多少？",
        "Ẽ(z,ω) = Ẽ(0,ω) exp[ik(ω)z]，Φ₂(z) = Φ₂(0) + β₂z",
        "一维标量频域传播，载频 400 THz，忽略端面反射。透明介质 n 或中心群折射率取 1.50。"
        "洛伦兹模型用 n² = 1.45² + 0.020/(1−u²−0.080iu)，u=f/(435 THz)。"
        "脉宽均指主峰的强度半高全宽。探测能量按 ∫|A|²dt 定义。强吸收时峰位会受整形影响。",
        (choice("medium", "介质", ("透明无色散", "透明二阶色散", "洛伦兹吸收介质")),
         choice("view", "观测量", ("双探针时域强度", "入射与出射频谱", "双探针瞬时电场")),
         Knob("time", "演化时间", "fs", -40, 200, 1, 25),
         Knob("duration", "变换极限脉宽", "fs", 8, 40, 1, 16),
         Knob("length", "介质长度 L", "μm", 2, 24, 0.5, 10),
         Knob("chirp", "入射啁啾 Φ₂", "fs²", -120, 120, 2, 0),
         Knob("gvd", "二阶介质 β₂", "fs²/μm", -12, 12, 0.5, 8),
         Knob("probe_a", "探针 A · 距入口", "% L", 0, 100, 1, 0),
         Knob("probe_b", "探针 B · 距入口", "% L", 0, 100, 1, 100), RESPONSE),
        pulse,
    ),
)
