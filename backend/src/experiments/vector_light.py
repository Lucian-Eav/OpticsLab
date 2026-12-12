"""Coherent superposition of two monochromatic plane waves propagating along +z."""
import numpy as np

from ..model import Experiment, Knob, Result, Trace, choice, panel, wave_knob
from .polar_measure import coherency, describe, stokes


C = 299792458.
Z0 = 376.730313668
SENSOR_REFERENCE = .010  # W/m² at unit relative irradiance
POLARIZATIONS = ("水平线偏振 x", "竖直线偏振 y", "左旋圆偏振", "右旋圆偏振")
# Under exp[i(kz-ωt)], (1,+i) rotates from +x toward +y at z = 0.
_BASIS = np.array(((1, 0), (0, 1), (1, 1j), (1, -1j)), dtype=complex)
_BASIS[2:] /= np.sqrt(2)


def channel_phasors(v):
    """Rows are the Jones amplitudes (Ex,Ey) for wave 1, wave 2 and their sum."""
    delta = v["delta"]
    # Exact quadrature keeps anti-phase inputs exactly dark for the detector.
    phase = ((1, 1j, -1, -1j)[int(delta / 90) % 4] if delta % 90 == 0
             else np.exp(1j * np.deg2rad(delta)))
    first = v["ax"] * _BASIS[int(v.get("pol1", 0))]
    second = v["ay"] * phase * _BASIS[int(v.get("pol2", 1))]
    return np.stack((first, second, first + second))


def electric_channels(v, z, t):
    """Three (Ex,Ey) pairs in V/m; z/λ and t/T may be scalars or broadcastable arrays."""
    carrier = np.exp(2j * np.pi * (np.asarray(z) - np.asarray(t)))
    return tuple(((x * carrier).real, (y * carrier).real) for x, y in channel_phasors(v))


def fields(v, z, t):
    """z is in local wavelengths, t in periods; return Ex,Ey,Hx,Hy,Sz in SI."""
    ex, ey = electric_channels(v, z, t)[2]
    impedance = Z0/v["index"]
    hx, hy = -ey/impedance, ex/impedance
    return ex, ey, hx, hy, ex*hy - ey*hx


def solve(v):
    total = channel_phasors(v)[2]
    norm_sq = np.vdot(total, total).real
    mean_flux = norm_sq * v["index"] / (2*Z0)
    state, orientation = "无光", "—"
    if norm_sq:
        normalized = stokes(coherency(total) / norm_sq)
        state, _ = describe(normalized)
        if np.hypot(normalized[1], normalized[2]) > 1e-6:
            angle = .5 * np.rad2deg(np.arctan2(normalized[2], normalized[1]))
            orientation = f"{angle:.1f}°" if abs(angle) >= .05 else "0.0°"
    detector = panel(np.full((40, 60), mean_flux/SENSOR_REFERENCE),
                     "相机 · 周期平均照度", [-.3,.3], [-.2,.2])
    t = np.linspace(0,1,129)
    ex, ey, *_ = fields(v, v["probe"], t)
    flip = -1 if v["observe"] else 1
    ex0, ey0, hx0, hy0, sz = fields(v, v["probe"], v["time"])
    eta = Z0/v["index"]
    limit = max(1., *np.abs(total))*1.12
    cross = panel(np.zeros((2,2)), "固定探针 · 端点轨迹",
                  [-limit,limit], [-limit,limit], "V/m","V/m", "vector")
    cross.equal = True
    if v["vectors"] != 2:
        cross.paths.extend([(flip*ex, ey, "trajectory"),([0,flip*ex0],[0,ey0],"marker")])
    if v["vectors"] != 1:
        cross.paths.extend([(-flip*ey, ex, "section"),([0,flip*eta*hx0],[0,eta*hy0],"vector")])
    if v["trace"] == 0:
        tr = Trace(t, [("Eₓ",ex),("Eᵧ",ey)], "探针处分量随时间变化",
                   "时间 t / T","E / V·m⁻¹", v["time"], "time")
    elif v["trace"] == 1:
        z = np.linspace(0,2,241)
        e, f, *_ = fields(v,z,v["time"])
        tr = Trace(z,[("Eₓ",e),("Eᵧ",f)],"同一时刻的空间截线",
                   "位置 z / λ介质","E / V·m⁻¹",v["probe"],"probe")
    else:
        flux = fields(v,v["probe"],t)[-1]*1e3
        tr = Trace(t,[("瞬时",flux),("周期平均",np.full(t.shape,mean_flux*1e3))],
                   "探针处的能流密度","时间 t / T","mW/m²",v["time"],"time")
    return Result([detector,cross], tr,
                  [("瞬时能流",f"{sz*1e3:.3f} mW/m²"),("周期平均",f"{mean_flux*1e3:.3f} mW/m²"),
                   ("当前时刻",f"{v['time']*v['w']*1e6/C:.3f} fs"),
                   ("探针距原点",f"{v['probe']*v['w']/v['index']:.1f} nm"),
                   ("合成偏振态", state), ("主轴方位", orientation)],
                  "两束同频相干波沿 +z 传播。相机测量合场的周期平均能流，磁场以 ηH 表示。")


EXPERIMENTS = (Experiment(
    "vectorlight", "偏振光的时空演化", "教材 §9.2.1、§9.4.1 · 第八章课件第 8–11、50–54 页",
    "为两束相干光分别选择偏振态，旋转三维场景观察合场，再移动探针比较不同截面。",
    "把等幅的左、右圆偏振叠加。改变相对相位时，合场的振动方向和平均能流如何变化？",
    "H = k̂ × E / η，S = E × H", "均匀、各向同性、无损的非磁性介质中沿 +z 传播的平面波。",
    (choice("pol1","波 1 偏振",POLARIZATIONS,0),
     Knob("ax","波 1 振幅 A₁","V/m",0,1.5,.05,1),
     choice("pol2","波 2 偏振",POLARIZATIONS,1),
     Knob("ay","波 2 振幅 A₂","V/m",0,1.5,.05,1),
     Knob("delta","波 2 相对相位 δ","°",-180,180,1,90),
     Knob("time","时间 t / T","",0,1,.005,0),
     Knob("probe","探针位置 z / λ","",0,2,.01,.5),
     choice("observe","端视方向",("迎着光看","顺着光看")),
     choice("vectors","显示矢量",("E、H 和能流","仅电场 E","仅磁场 H","E 和 H")),
     choice("trace","定量截线",("探针处的时间","冻结的空间","瞬时与平均能流")),
     wave_knob(),Knob("index","介质折射率 n","",1,1.7,.01,1)), solve),)

PRESETS = {"vectorlight": (("线偏振 · 同相",{"delta":0}),("圆偏振 · +90°",{}),
                          ("圆偏振 · −90°",{"delta":-90}),
                          ("倾斜椭圆 · +45°",{"delta":45,"ay":.65}),
                          ("冻结空间 · 一段螺旋",{"trace":1,"time":.25}),
                          ("线偏振 · 瞬时能流",{"delta":0,"trace":2}),
                          ("反向旋转的圆偏振 · 合成线偏振",{"pol1":2,"pol2":3,"delta":0}),
                          ("同向线偏振 · 反相相消",{"pol1":0,"pol2":0,"delta":180}),
                          ("单束左旋圆偏振",{"pol1":2,"ay":0}))}
SCAN_KEYS = {"vectorlight":"time"}
ENABLED = {}
