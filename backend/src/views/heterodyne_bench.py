import numpy as np


def bench(s, v, result):
    z = 1.25
    t = v["time"] / 1000
    factor = np.sin(2*np.pi*v["freq"]*t) if v["motion"] else t
    mirror = (2.25 + .00072*v["travel"]*factor, 0., z)
    sample = (-1.65, 0., z)
    split = (0., 0., z)
    fixed = (0., 1.62, z)
    reference = (-1.65, -1.42, z)
    sensor = (0., -1.58, z)
    s.part("laser", -3.1, "双频激光")
    s.part("splitter", sample, "取样", yaw=45)
    s.part("splitter", split, "偏振分束", yaw=45)
    s.part("mirror", fixed, "固定镜", yaw=90)
    s.part("mirror", mirror, "测量镜")
    s.detector(reference, 1, "参考接收器", yaw=90, width=.68, height=.60)
    s.detector(sensor, 1, "测量接收器", yaw=90, width=.68, height=.60)
    for a,b in ((-3.1,sample), (sample,reference), (sample,split),
                (split,fixed), (split,mirror), (split,sensor)):
        s.beam(a, b, .65, radius=.035)
    for end in (fixed, mirror):
        s.path([end, split, sensor], "#dddddd", width=1, flow=True)
    if abs(factor) > .035:
        s.scene["handles"] = [("travel", mirror, (.00072*factor, 0, 0))]
    return "测量镜位移放大显示。取样光给出参考拍频，两臂返回光进入测量接收器。"


SCENES = {"heterodyne": bench}
