"""Ideal two-frequency Michelson receiver with balanced quadrature detection."""

from functools import lru_cache

import numpy as np

from ..model import Experiment, Knob, Panel, Result, Trace, choice


def iq_receiver(phase):
    """Photodiode pairs on in-phase and 90-degree optical hybrid outputs."""
    outputs = [.5 + .43*np.cos(phase - offset) for offset in
               (0, np.pi, np.pi/2, 3*np.pi/2)]
    return (outputs[0]-outputs[1]) + 1j*(outputs[2]-outputs[3])


def demodulate(reference, measurement, wavelength):
    phase = np.unwrap(np.angle(measurement * reference.conj()))
    phase -= phase[0]
    return phase * (wavelength / (4*np.pi))


def vibration(t, measured):
    amplitude = np.ptp(measured) / 2
    if amplitude < 1e-7:
        return 0., None
    # Interpolate same-direction crossings of the measured midline.
    centered = measured - (measured.max() + measured.min())/2
    peaks = np.flatnonzero((centered[:-1] <= 0) & (centered[1:] > 0))
    if len(peaks) < 2:
        # A two-cycle record can have a crossing precisely at either endpoint.
        peaks = np.flatnonzero((centered[:-1] >= 0) & (centered[1:] < 0))
    if len(peaks) < 2:
        return amplitude, None
    crossings = t[peaks] - centered[peaks]*np.diff(t)[peaks]/np.diff(centered)[peaks]
    return amplitude, float(1/np.median(np.diff(crossings)))


@lru_cache(maxsize=4)
def acquire(motion, travel, frequency, wavelength, carrier):
    time = np.linspace(0, 1, 8001)
    position = travel * (np.sin(2*np.pi*frequency*time) if motion else time)
    base = 2*np.pi*carrier*time
    reference = iq_receiver(base)
    measurement = iq_receiver(base + .47 + 4*np.pi*position/wavelength)
    x = demodulate(reference, measurement, wavelength)
    return time, reference, measurement, x, vibration(time, x) if motion else None


def solve(v):
    time, ref, meas, x, oscillation = acquire(v["motion"], v["travel"], v["freq"], v["w"], v["carrier"])
    marker = float(v["time"])
    tick = round(marker*8)
    left = min(max(tick-40, 0), len(x)-81)
    sl = slice(left, left+81)
    local = time[sl]*1000
    scope = Panel(np.zeros((2, 2)), "双通道示波器 · 局部拍频", (local[0], local[-1]),
                  (-.05, 1.05), "时间 / ms", "相对信号", "vector", pick_x="time")
    # Separate the channels vertically, leaving the actual relative phase intact.
    scope.paths = [(local, .76+.23*ref[sl].real/.86, "trajectory"),
                   (local, .24+.23*meas[sl].real/.86, "vector"),
                   ([marker, marker], [-.04, 1.04], "section")]
    tr = Trace(time[::8]*1000, [("相位反演", x[::8])], "镜面相对起点的位移",
               "记录时间 / ms", "位移 / nm", marker, "time")
    velocity = np.gradient(x, time)[tick]
    shift = round(float(2*velocity/v['w']), 2) + 0.
    position = round(float(x[tick]), 1) + 0.
    readings = [("相对镜面位移", f"{position:+.1f} nm"),
                ("测量与参考拍频之差", f"{shift:+.2f} Hz")]
    if oscillation is not None:
        amp, rate = oscillation
        readings.extend([("测得振幅", f"{amp:.1f} nm"),
                         ("测得振动频率", f"{rate:.2f} Hz" if rate else "无可测周期")])
    else:
        readings.append(("全程平均速度", f"{(x[-1]-x[0])/1000:+.3f} μm/s"))
    return Result([scope], tr, readings, "上轨为参考，下轨为测量。点击位移曲线，查看该时刻前后的两路拍频。")


EXPERIMENTS = (
    Experiment("heterodyne", "激光外差位移与振动", "教材 §5.7 · 外差干涉测量",
               "对比参考拍频和测量拍频，通过相位连续变化测量运动方向、位移及振动。",
               "两次相同瞬时亮度能对应相反的镜面运动吗？",
               "Δφ = 4πΔx/λ，Δf = 2v/λ",
               "理想双程、正入射，折射率为 1，平衡正交探测。以低频等效拍频显示电子信号。",
               (choice("motion", "镜面运动", ("匀速平移", "正弦振动")),
                Knob("time", "记录时间", "ms", 0, 1000, .125, 500),
                Knob("travel", "带符号行程 / 振幅", "nm", -1200, 1200, 1, 633),
                Knob("freq", "振动频率", "Hz", 2, 8, .1, 4),
                Knob("w", "激光波长", "nm", 420, 680, 1, 633),
                Knob("carrier", "等效参考拍频", "Hz", 400, 1000, 10, 500)), solve),
)

PRESETS = {"heterodyne": (("向外平移一波长", {"time": 1000}), ("反向平移", {"travel": -633}),
                          ("振动 · 4 Hz", {"motion": 1, "travel": 300, "time": 62.5}),
                          ("静止参考", {"travel": 0}))}
SCAN_KEYS = {"heterodyne": "time"}
ENABLED = {"heterodyne": lambda v: {"freq": bool(v["motion"])}}
