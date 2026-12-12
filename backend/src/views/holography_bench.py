from math import radians, degrees, atan2, sin


def hologram(s, v, result):
    z = 1.25
    split, object_mirror = (-2.15,-.82,z), (-2.15,.85,z)
    ref_mirror = (.45,-.82 + 3.8*sin(radians(v["angle"])),z)
    sample, plate = (-.72,.85,z), (1.08,.85,z)
    if v.get("_empty"):
        s.part("sample", plate, "空底片架", width=.87, height=.9, depth=.045)
        return result.scale
    readout = v["stage"] == 2
    s.part("laser", (-3.25,-.82,z), "相干光源")
    s.part("splitter", split, "分束镜", yaw=45, width=.72, height=.8)
    if not readout:
        s.part("mirror", object_mirror, "物臂反射镜", yaw=45)
        s.part("sample",sample,"透明台阶" if v["sample"] else "分层字母",width=.65,height=.85,depth=.06)
    s.part("mirror", ref_mirror, "参考镜", yaw=.5*degrees(atan2(plate[1]-ref_mirror[1],plate[0]-ref_mirror[0])))
    s.beam((-3.25,-.82,z),split,radius=.034)
    if not readout and v["shutter"] != 2:
        s.beam(split, object_mirror,.55)
        s.beam(object_mirror, sample,.55)
        s.beam(sample,plate,.50,radius=.05,spread=.16)
    if readout or v["shutter"] != 1:
        s.beam(split,ref_mirror,.6)
        s.beam(ref_mirror,plate,.60,radius=.044,spread=.13)
    if readout:
        s.part("sample",plate,"已曝光底片",width=.87,height=.9,depth=.045)
        detector = (plate[0]-.13*v["focus"],.85,z)
        virtual = v["focus"] > 0
        s.screen(detector,result.panels[0],"虚像回传面" if virtual else "再现屏",width=1.04,height=1.0)
        if virtual:
            s.path([plate, detector], colour="#999999")
        else:
            s.beam(plate,detector,.50,radius=.15,spread=.18)
        s.scene["handles"] = [("focus",detector,(-.13,0,0))]
        return "由参考光单独照明记录的强度底片。移动观察面可比较零级、物像与共轭像。"
    s.screen(plate,result.panels[0],"记录面",width=1.03,height=1.0)
    if not v["stage"]:
        s.scene["handles"] = [("angle",ref_mirror,(0,.066,0))]
    else:
        return "显示所选底片曝光时的光路。到定量分析中选择侧带与回传深度。"
    return "物光与倾斜参考光在记录面重叠。参考镜转角放大显示。"


SCENES = {"hologram": hologram}
