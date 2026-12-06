"""Instantaneous real E, H and energy flux of a forward monochromatic plane wave."""
import numpy as np

from ..model import Experiment, Knob, Result, Trace, choice, panel, wave_knob


C = 299792458.
Z0 = 376.730313668
SENSOR_REFERENCE = .010  # W/m² at unit relative irradiance


def fields(v, z, t):
    """z is in local wavelengths, t in periods; return Ex,Ey,Hx,Hy,Sz in SI."""
    phase = 2*np.pi*(np.asarray(z) - np.asarray(t))
    ex = v["ax"] * np.cos(phase)
    ey = v["ay"] * np.cos(phase + np.deg2rad(v["delta"]))
    impedance = Z0/v["index"]
    hx, hy = -ey/impedance, ex/impedance
    return ex, ey, hx, hy, ex*hy - ey*hx


def solve(v):
    mean_flux = (v["ax"]**2+v["ay"]**2)*v["index"]/(2*Z0)
    detector = panel(np.full((40, 60), mean_flux/SENSOR_REFERENCE),
                     "相机 · 周期平均照度", [-.3,.3], [-.2,.2])
    t = np.linspace(0,1,129)
    ex, ey, *_ = fields(v, v["probe"], t)
    flip = -1 if v["observe"] else 1
    ex0, ey0, hx0, hy0, sz = fields(v, v["probe"], v["time"])
    eta = Z0/v["index"]
    limit = max(1., v["ax"], v["ay"])*1.12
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
                   ("探针距原点",f"{v['probe']*v['w']/v['index']:.1f} nm")],
                  "电场用实线，磁场以 ηH 表示。时间以光学周期 T 计，位置以介质中的波长计。")


EXPERIMENTS = (Experiment(
    "vectorlight", "偏振光的时空演化", "教材 §9.2.1、§9.4.1 · 第八章课件第 8–11、50–54 页",
    "用一个固定探针和一段空间快照同步观察偏振光的电场、磁场及能流。",
    "保持振幅不变，把相位差从正九十度变到负九十度。探针和相机分别能区分什么？",
    "H = k̂ × E / η，S = E × H", "均匀、各向同性、无损的非磁性介质中沿 +z 传播的平面波。",
    (Knob("delta","分量相位差 δ","°",-180,180,1,90),
     Knob("ax","电场振幅 Aₓ","V/m",0,1.5,.05,1),
     Knob("ay","电场振幅 Aᵧ","V/m",0,1.5,.05,1),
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
                          ("线偏振 · 瞬时能流",{"delta":0,"trace":2}))}
SCAN_KEYS = {"vectorlight":"time"}
ENABLED = {}
