"""Recording and reading a thin, linear, off-axis transmission hologram."""

from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from ..model import Experiment, Knob, Result, Trace, choice, panel
from .propagation_studio import angular_spectrum


N = 256
PITCH = 2.e-6
X = (np.arange(N) - N//2) * PITCH * 1e3  # mm; row zero is the bottom.
F = np.fft.fftshift(np.fft.fftfreq(N, PITCH * 1e3))  # cycles/mm
FX, FY = np.meshgrid(F, F)
XX, YY = np.meshgrid(X, X)
OBJECT_BAND = 29.0   # coherent entrance pupil cutoff, cycles/mm
DEPTHS = (2., 9.)   # object-to-CCD distances in mm
SAMPLES = ("双层字母 F / L", "透明光程台阶")


def wave(field, wavelength_nm, distance_mm, pad=1):
    return angular_spectrum(field, PITCH, wavelength_nm*1e-9, distance_mm*1e-3,
                            pad_factor=pad)


def spectrum(field):
    return np.fft.fftshift(np.fft.fft2(field))


def inverse(spec):
    return np.fft.ifft2(np.fft.ifftshift(spec))


def frequency(angle_deg, w):
    return np.sin(np.deg2rad(angle_deg))/(w*1e-6)


def plane(carrier):
    return np.exp(-2j*np.pi*carrier*XX)


def letter_fields():
    # Independent, coherent thin emitting/scattering patterns in two planes.
    left = (((abs(XX+.137)<.011) & (abs(YY)<.082)) |
            ((abs(XX+.096)<.051) & (abs(YY-.072)<.010)) |
            ((abs(XX+.103)<.044) & (abs(YY-.003)<.010)))
    right = (((abs(XX-.065)<.011) & (abs(YY)<.082)) |
             ((abs(XX-.105)<.051) & (abs(YY+.072)<.010)))
    return left.astype(float), right.astype(float)


@lru_cache(maxsize=12)
def object_at_camera(sample, w, opd):
    pupil = np.hypot(FX, FY) <= OBJECT_BAND
    def filtered(field):
        return inverse(spectrum(field) * pupil)
    if sample == 0:
        return .78*sum(wave(filtered(obj), w, z) for obj, z in zip(letter_fields(), DEPTHS))
    step = np.exp(2j*np.pi*(opd/w)*(XX >= 0))
    return .68*wave(filtered(step), w, DEPTHS[0])


@lru_cache(maxsize=12)
def illumination(sample, w, opd, angle, shutter):
    obj = object_at_camera(sample, w, opd) if shutter != 2 else 0.
    ref = .85*plane(frequency(angle, w)) if shutter != 1 else 0.
    return np.abs(obj + ref)**2 / 3.6


def live(v):
    return illumination(int(v["sample"]), v["w"], v["opd"], v["angle"], int(v["shutter"]))


@dataclass(eq=False, frozen=True)
class Exposure:
    # Reconstruction has access to a single real-valued sensor frame and calibration only.
    counts: np.ndarray
    wavelength: float
    angle: float
    shutter: int
    sample: int
    clipped: float


def record(v, sensor):
    pixels = np.array(sensor, dtype=float, copy=True)
    pixels.setflags(write=False)
    return Exposure(pixels, v["w"], v["angle"], int(v["shutter"]), int(v["sample"]),
                    float(np.mean(pixels >= 1.)*100))


@lru_cache(maxsize=4)
def recorded_spectrum(shot):
    return spectrum(shot.counts)


@lru_cache(maxsize=6)
def isolate(shot, center, radius):
    fft = recorded_spectrum(shot)
    selected = inverse(fft*(np.hypot(FX-center, FY) <= radius))
    ref_f = frequency(shot.angle, shot.wavelength)
    band = min((-1, 0, 1), key=lambda order: abs(center - order*ref_f))
    # Use the calibrated reference wave to undo its tilt, not the object phase.
    return selected * plane(band*ref_f), band


@lru_cache(maxsize=6)
def reconstruct(shot, center, radius, depth):
    field, which = isolate(shot, center, radius)
    return wave(field, shot.wavelength, -depth), which


def probe(field, x):
    ix = int(np.argmin(abs(X-x)))
    return np.mean(field[N//2-2:N//2+3, max(0,ix-2):ix+3])


def screen(data, name):
    return panel(data, name, X, X, "mm", "mm")


def cut(data, name, unit="相对强度"):
    return Trace(X, [(name, data[N//2])], name+" · 中心截线", "横向位置 / mm", unit)


def solve(v):
    stage = int(v["stage"])
    shot = v.get("_shot")
    slot = ("A", "B")[int(v["slot"])]
    if stage and shot is None:
        image = np.zeros((N, N))
        name = f"底片 {slot} 尚无记录"
        return Result([screen(image, name)], cut(image, name), [("所选底片 "+slot, "待曝光")],
                      "切到“记录面 · 实时”曝光这张底片，或选择一张已曝光的底片。")
    if stage == 0:
        image = live(v)
        name = "实时记录面"
        fp = screen(image, name)
        ref_f = frequency(v["angle"], v["w"])
        period = f"{1000/ref_f:.1f} μm" if ref_f and v["shutter"] == 0 else "—"
        return Result([fp], cut(image, name), [("参考载波周期", period),
                      ("所选底片 "+slot, "已曝光" if shot else "待曝光")],
                      "设置物光与参考光，在右侧记录一帧，再读取该底片。")
    ref_f = frequency(shot.angle, shot.wavelength)
    if stage == 2:
        # Linear thin transparency illuminated by the original reference alone.
        trans = shot.counts * plane(ref_f)
        field = wave(trans, shot.wavelength, -v["focus"], pad=3)
        power = np.abs(field)**2
        fp = screen(power, "参考光照明底片 · 再现屏")
        return Result([fp], cut(power, "屏上光强"), [("读取底片", slot),
                      ("距底片的传播坐标", f"{-v['focus']:+.2f} mm"),
                      ("记录参考光角", f"{shot.angle:.2f}°")],
                      "正向传播观察实像；负向数值回传观察虚像。屏内保留零级、物像与共轭像的叠加。")
    field, order = reconstruct(shot, v["bandx"], v["radius"], v["focus"])
    power = abs(field)**2
    magnitude = np.abs(recorded_spectrum(shot))
    spec = np.log1p(magnitude)/max(np.log1p(magnitude.max()), 1e-12)
    fourier = panel(spec, "记录频谱 · 点击选侧带", F, F, "mm⁻¹", "mm⁻¹")
    fourier.pick_x = "bandx"
    phi = np.linspace(0,2*np.pi,129)
    fourier.paths = [(v["bandx"]+v["radius"]*np.cos(phi), v["radius"]*np.sin(phi), "section")]
    phase = np.angle(field)
    signal = v["display"] == 0
    fp = screen(power/max(float(power.max()), 1e-15) if signal else phase/np.pi,
                "重建强度 · 峰值归一" if signal else "重建相位 · −π 至 +π")
    if not signal:
        fp.palette = "signed"
    active = ("a", "b")[int(v["active"])]
    fp.pick_x = active
    for key, style in (("a", "marker"), ("b", "section")):
        fp.paths.append(([v[key], v[key]], [X[0], X[-1]], style))
    tr = cut(fp.data if signal else phase, "重建强度" if signal else "包裹相位", "相对强度" if signal else "rad")
    tr.pick_x, tr.marker = active, v[active]
    tr.marks = [("A", v["a"]), ("B", v["b"])]
    quality = {1:"物像侧带", -1:"共轭侧带", 0:"零级"}[order]
    if shot.shutter != 0:
        quality = "未记录干涉项"
    elif ref_f < 3*OBJECT_BAND or abs(v["bandx"]-order*ref_f) + v["radius"] > ref_f-2*OBJECT_BAND:
        quality = "零级与侧带可混叠" if order else "零级"
    a, b = probe(field, v["a"]), probe(field, v["b"])
    valid = order and shot.shutter == 0 and abs(a*b) > max(power.max()*1e-4, 1e-18)
    valid = valid and quality != "零级与侧带可混叠" and abs(v["bandx"]-order*ref_f) < v["radius"]
    delta = np.angle(b*a.conjugate())*shot.wavelength/(2*np.pi)
    read = [("底片 "+slot+" · 所选频带", quality),
            ("回传深度", f"{v['focus']:+.2f} mm"),
            ("B−A 等效光程差", f"{delta:+.1f} nm" if valid else "无有效相位"),
            ("记录时饱和像素", f"{shot.clipped:.2f}%")]
    # Keep the actual recorded intensity in the camera. In analysis, show the two readout planes.
    return Result([screen(shot.counts, f"底片 {slot} · 原始记录"), fourier, fp], tr, read,
                  "在频谱中点选侧带，调回传深度。在重建图中移动 A、B，测量主值区间内的光程差。")


EXPERIMENTS = (Experiment("hologram", "离轴全息记录与再现", "教材 §7.6，印刷页 301–302",
                 "用倾斜的参考光记录复光场，再从一张强度底片重聚焦或恢复相位。",
                 "同一张底片能否让两个深度的字母分别合焦？", "I = |O + R|²",
                 "单色相干标量模型。两层字母为独立弱散射面，台阶为单次透射相位。底片对强度作线性记录。",
                 (choice("sample","物体",SAMPLES),
                  choice("stage","观察方式",("记录面 · 实时", "数字重建 · 选侧带", "光学再现 · 参考光读出")),
                  choice("slot","底片",("A", "B")),
                  Knob("focus","回传深度","mm",-12,12,.1,2),
                  choice("shutter","记录时照明",("物光与参考光","仅物光","仅参考光")),
                  Knob("angle","参考光倾角","°",0,2.8,.01,2.75),
                  Knob("w","激光波长","nm",500,650,1,532),
                  Knob("bandx","频窗中心","mm⁻¹",-120,120,.5,90),
                  Knob("radius","频窗半径","mm⁻¹",6,38,.5,28),
                  choice("display","数字重建图",("强度","相位")),
                  Knob("opd","台阶光程差","nm",-190,190,1,120),
                  choice("active","图中取点",("游标 A","游标 B"),1),
                  Knob("a","游标 A","mm",-.23,.23,.002,-.12),
                  Knob("b","游标 B","mm",-.23,.23,.002,.12)), solve),)
PRESETS = {"hologram": (("记录双层字母", {}),
                        ("透明台阶 · 测光程差", {"sample":1, "display":1}),
                        ("无参考光对照 · 底片 B", {"shutter":1, "slot":1}),
                        ("同轴记录 · 观察频谱重叠", {"angle":0, "bandx":0, "slot":1}))}
SCAN_KEYS = {"hologram": lambda v: "angle" if not v["stage"] else "focus"}
ENABLED = {"hologram": lambda v: {
    **{k:v["stage"]==0 for k in ("sample","angle","shutter","w")},
    "opd":v["stage"]==0 and v["sample"]==1, "focus":v["stage"]!=0,
    **{k:v["stage"]==1 for k in ("bandx","radius","display","active","a","b")}}}
