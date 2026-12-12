"""Free-space world coordinates in millimetres. +Z is up, angles are degrees."""
from dataclasses import dataclass, replace
import json
import math
from uuid import uuid4

import numpy as np

from .axis_model import finite_value
from .model import Knob, choice

MAX_JSON_CHARS = 196608
MAX_ELEMENTS = 64
LABELS = dict(source="光源", mirror="反射镜", splitter="分束镜", lens="薄透镜",
              aperture="圆孔", object="物面", slit="单缝", double_slit="双缝",
              phase_plate="相位片", camera="相机", grating="透射光栅",
              bandpass="带通滤光片", nd_filter="中性密度片", polarizer="偏振片",
              waveplate="波片", rotator="旋光器", zone_plate="菲涅耳波带片",
              disk_stop="不透明圆盘", probe="透射观察面", film_stack="薄膜叠层",
              air_gap="反射气膜", interface="介质界面",
              directional_coupler="定向耦合器", ring_chip="微环芯片")


def diameter(initial=25.4):
    return Knob("diameter_mm", "有效直径", "mm", 0.10, 100, 0.01, initial)


SPECS = {
    "source": (Knob("wavelength_nm", "主谱线波长", "nm", 400, 700, .01, 532),
               Knob("waist_mm", "束腰半径", "mm", .15, 5, .01, 1),
               Knob("polarization_deg", "初始线偏振方位", "°", -180, 180, .1, 0),
               Knob("medium_n", "发射侧介质折射率", "", 1., 4., .001, 1.),
               choice("spectrum_mode", "光谱", ("单线", "非相干双线")),
               Knob("second_nm", "第二谱线波长", "nm", 400, 700, .01, 589.6),
               Knob("second_fraction", "第二谱线功率占比", "", 0, 1, .01, .5)),
    "mirror": (diameter(),),
    "splitter": (diameter(), Knob("reflectance", "功率反射率", "", 0., 1., .01, .5)),
    "lens": (diameter(), Knob("f_mm", "焦距", "mm", -1000., 1000., .1, 100)),
    "aperture": (diameter(6.),),
    "object": (diameter(), choice("pattern", "图案", ("字母 F", "条纹", "圆点")),
               Knob("size_mm", "图案尺寸", "mm", .2, 4, .01, .8)),
    "slit": (diameter(), Knob("width_mm", "缝宽", "mm", .04, 2, .01, .12)),
    "double_slit": (diameter(), Knob("width_mm", "单缝宽", "mm", .04, 1, .01, .08),
                    Knob("spacing_mm", "双缝中心距", "mm", .08, 3, .01, .30)),
    "phase_plate": (diameter(), Knob("phase_deg", "附加相位", "°", -360, 360, .1, 0)),
    "camera": (Knob("width_mm", "感光面宽度", "mm", 1., 30., .1, 12),),
    "probe": (Knob("width_mm", "观测宽度", "mm", 1., 30., .1, 6),),
    "grating": (diameter(), Knob("period_mm", "栅距", "mm", .04, 1., .001, .15),
                Knob("duty", "每周期透光比例", "", .05, .95, .01, .5)),
    "bandpass": (diameter(), Knob("center_nm", "通带中心", "nm", 400, 700, .1, 532),
                 Knob("fwhm_nm", "半高全宽", "nm", 1, 200, .1, 20),
                 Knob("peak_transmission", "峰值功率透射率", "", 0, 1, .01, .9)),
    "nd_filter": (diameter(), Knob("od", "光密度 OD", "", 0, 5, .01, 1)),
    "polarizer": (diameter(), Knob("axis_deg", "透振轴方位", "°", -180, 180, .1, 0)),
    "waveplate": (diameter(), Knob("axis_deg", "快轴方位", "°", -180, 180, .1, 45),
                  Knob("retardance_deg", "相位延迟", "°", -360, 360, .1, 90)),
    "rotator": (diameter(), Knob("rot_deg", "旋光角", "°", -180, 180, .1, 30)),
    "zone_plate": (diameter(1.6), Knob("design_wavelength_nm", "设计波长", "nm", 400, 700, 1, 532),
                   Knob("design_f_mm", "一级焦距", "mm", 15, 1000, .1, 100)),
    "disk_stop": (diameter(), Knob("stop_diameter_mm", "中心遮挡直径", "mm", .05, 10, .01, .6)),
    "film_stack": (diameter(), Knob("n_high", "H 层折射率", "", 1, 4, .001, 2.2),
                   Knob("high_nm", "H 层厚度", "nm", 0, 5000, .01, 60.45),
                   Knob("n_low", "L 层折射率", "", 1, 4, .001, 1.45),
                   Knob("low_nm", "L 层厚度", "nm", 0, 5000, .01, 91.72),
                   Knob("pairs", "周期数", "", 1, 24, 1, 5),
                   Knob("defect_nm", "中心 L 缺陷层厚度", "nm", 0, 5000, .01, 0),
                   Knob("n_substrate", "基底折射率", "", 1, 4, .001, 1)),
    "air_gap": (diameter(4), Knob("gap_um", "中心间隙", "µm", 0, 300, .001, 0),
                Knob("wedge_mrad", "楔角", "mrad", -5, 5, .001, 0),
                Knob("radius_mm", "曲率半径（0 为平面）", "mm", 0, 20000, .1, 1500),
                Knob("glass_n", "两侧玻璃折射率", "", 1, 3, .001, 1.52)),
    "interface": (diameter(), Knob("n_front", "法线起点侧折射率", "", 1., 4., .001, 1.),
                  Knob("n_back", "法线指向侧折射率", "", 1., 4., .001, 1.5)),
    "directional_coupler": (diameter(), Knob("length_mm", "相互作用长度", "mm", 0, 200, .01, 5),
                            Knob("coupling_length_mm", "完全耦合长度", "mm", .01, 100, .01, 10),
                            Knob("port_spacing_mm", "两输出端间距", "mm", 1, 50, .1, 12)),
    "ring_chip": (diameter(), Knob("roundtrip_um", "微环周长", "µm", 1, 1000, .001, 53.2),
                  Knob("n_eff", "有效折射率", "", 1, 4, .001, 2),
                  Knob("t1", "输入耦合器自耦振幅", "", 0, 1, .001, .88),
                  Knob("t2", "输出耦合器自耦振幅", "", 0, 1, .001, .90),
                  Knob("roundtrip_power", "环行一周的功率保留率", "", 0, 1, .001, .96),
                  Knob("port_spacing_mm", "两输出端间距", "mm", 1, 50, .1, 12)),
}


@dataclass(frozen=True)
class Element:
    id: str
    kind: str
    position: tuple
    yaw_deg: float
    pitch_deg: float
    roll_deg: float
    params: dict


def new_element(kind, position=(0., 0., 42.)):
    if kind not in SPECS:
        raise ValueError("未知空间元件")
    return Element(uuid4().hex, kind, tuple(position), -45. if kind in ("mirror", "splitter") else 0.,
                   0., 0., {k.key: k.initial for k in SPECS[kind]})


def suggested_pose(elements, active, kind):
    direction = np.array([1., 0., 0.])
    if active is None:
        return (-90. if kind == "source" else 0., 0., 42.), direction
    origin = np.asarray(active.position, dtype=float)
    previous = elements[:elements.index(active)]
    normal = np.asarray(frame(active)[2])
    if active.kind == "source":
        direction = normal
    elif previous:
        delta = origin - np.asarray(previous[-1].position)
        length = np.linalg.norm(delta)
        direction = delta / length if length > 1e-10 else direction
    else:
        direction = normal
    if kind == "source" or (active.kind == "camera" and kind != "camera"):
        # Add the source upstream, or insert an optic before an existing camera.
        distance = -80. if kind == "source" or not previous else -min(80., length / 2)
    else:
        distance = 80.
        if active.kind == "mirror":
            direction = direction - 2 * np.dot(direction, normal) * normal
    suggested = np.clip(origin + distance * direction, (-2000, -2000, 0), (2000, 2000, 2000))
    return tuple(float(v) for v in suggested), direction

def placed_element(elements, active, kind, position=None):
    suggested, direction = suggested_pose(elements, active, kind)
    e = new_element(kind, tuple(position) if position is not None else suggested)
    if position is not None and active is not None and active.kind == 'splitter' and kind != 'source':
        offset = np.subtract(position, active.position)
        n = frame(active)[2]
        reflected = direction - 2*(direction @ n)*n
        r = active.params['reflectance']
        if r >= 1 or (r > 0 and offset @ reflected > offset @ direction):
            direction = reflected
    # Clicking and dragging differ only in where the mount lands. Both inherit
    # the selected port's propagation direction, including after a mirror.
    yaw = math.degrees(math.atan2(direction[1], direction[0]))
    if kind in ("mirror", "splitter"):
        tangent = np.array([-np.sin(np.deg2rad(yaw)), np.cos(np.deg2rad(yaw)), 0.])
        direction = (direction - tangent) / np.sqrt(2.)
        yaw = math.degrees(math.atan2(direction[1], direction[0]))
    pitch = math.degrees(math.atan2(direction[2], math.hypot(*direction[:2])))
    return replace(e, yaw_deg=yaw, pitch_deg=pitch)


def frame(e):
    yaw, pitch, roll = np.radians([e.yaw_deg, e.pitch_deg, e.roll_deg])
    n = np.array((np.cos(pitch)*np.cos(yaw), np.cos(pitch)*np.sin(yaw), np.sin(pitch)))
    u = np.array((-np.sin(yaw), np.cos(yaw), 0.))
    v = np.cross(n, u)
    return u*np.cos(roll) + v*np.sin(roll), v*np.cos(roll) - u*np.sin(roll), n


@dataclass(frozen=True)
class Scene:
    elements: tuple = ()

    def to_json(self):
        validate(self)
        return json.dumps({"format": "opticslab.space", "version": 1, "length_unit": "mm",
                           "angle_unit": "deg", "elements": [vars(e) for e in self.elements]},
                          indent=2, ensure_ascii=False, allow_nan=False)

    @classmethod
    def from_json(cls, text):
        if not isinstance(text, str) or len(text) > MAX_JSON_CHARS:
            raise ValueError("空间光路文件过大或无效")
        try:
            data = json.loads(text)
            if (not isinstance(data, dict) or data.get("format") != "opticslab.space"
                    or type(data.get("version")) is not int or data["version"] != 1
                    or data.get("length_unit") != "mm" or data.get("angle_unit") != "deg"):
                raise ValueError("请选择三维自由空间光路文件")
            records = data.get("elements")
            if not isinstance(records, list) or len(records) > MAX_ELEMENTS:
                raise ValueError("元件列表无效")
            elements = []
            for row in records:
                if not isinstance(row, dict) or not isinstance(row.get("position"), list):
                    raise ValueError("元件坐标缺失")
                # Version 1 sources saved before the Jones model were linearly polarized at 0°.
                if row.get("kind") == "source" and isinstance(row.get("params"), dict):
                    row = {**row, "params": {"polarization_deg": 0, "medium_n": 1., "spectrum_mode": 0,
                                             "second_nm": 589.6, "second_fraction": .5, **row["params"]}}
                elements.append(Element(**{**row, "position": tuple(row["position"])}))
        except (TypeError, RecursionError, json.JSONDecodeError) as exc:
            raise ValueError("三维光路文件格式无效") from exc
        scene = cls(tuple(elements))
        validate(scene)
        return scene


def validate(scene):
    if not isinstance(scene, Scene) or len(scene.elements) > MAX_ELEMENTS:
        raise ValueError(f"最多可放置 {MAX_ELEMENTS} 件器件")
    ids = set()
    sources = 0
    for e in scene.elements:
        if not isinstance(e, Element) or not isinstance(e.kind, str) or e.kind not in SPECS:
            raise ValueError("未知空间元件")
        if not isinstance(e.id, str) or not 1 <= len(e.id.strip()) <= 96 or e.id in ids:
            raise ValueError("元件标识缺失或重复")
        ids.add(e.id)
        sources += e.kind == "source"
        if sources > 1:
            raise ValueError("当前工作台支持一束相干光源")
        if (not isinstance(e.position, (tuple, list)) or len(e.position) != 3
                or not all(finite_value(x) and abs(x) <= 2000 for x in e.position)
                or e.position[2] < 0):
            raise ValueError("水平位置须在 ±2000 mm 内，高度须在 0 至 2000 mm 内")
        for value, limit in ((e.yaw_deg, 180), (e.pitch_deg, 90), (e.roll_deg, 180)):
            if not finite_value(value) or abs(value) > limit:
                raise ValueError("元件角度超出范围")
        specs = SPECS[e.kind]
        if not isinstance(e.params, dict) or e.params.keys() != {s.key for s in specs}:
            raise ValueError("元件参数不匹配")
        for s in specs:
            x = e.params[s.key]
            if not finite_value(x) or not s.low <= x <= s.high or (s.choices and x != int(x)):
                raise ValueError(f"{s.label}不在允许范围内")
        if e.kind == "lens" and abs(e.params["f_mm"]) < 5:
            raise ValueError("焦距绝对值至少为 5 mm")
        if e.kind == "double_slit" and e.params["spacing_mm"] <= e.params["width_mm"]:
            raise ValueError("两条缝的中心距须大于缝宽")
        if e.kind == "disk_stop" and e.params["stop_diameter_mm"] > e.params["diameter_mm"]:
            raise ValueError("中心遮挡直径须不大于元件通光直径")
        if e.kind == "film_stack" and int(e.params["pairs"]) != e.params["pairs"]:
            raise ValueError("膜系周期数须为整数")


def _part(kind, x, y, z=42., yaw=None, pitch=0., **params):
    e = new_element(kind, (x, y, z))
    return replace(e, yaw_deg=e.yaw_deg if yaw is None else yaw, pitch_deg=pitch,
                   params={**e.params, **params})


def folded():
    # Normal halfway between the incident direction and the negative outgoing direction.
    return Scene((_part("source", -80, 0), _part("mirror", 0, 0, yaw=0, pitch=-45),
                  _part("camera", 0, 0, 122, yaw=0, pitch=90)))


def interferometer():
    return Scene((_part("source", -75, 0), _part("splitter", 0, 0),
                  _part("mirror", 100, 0), _part("mirror", 0, 80),
                  _part("phase_plate", 55, 80), _part("splitter", 100, 80),
                  _part("camera", 155, 80), _part("camera", 100, 135, yaw=90)))


def diffraction():
    return Scene((_part("source", -60, 0), _part("double_slit", -30, 0),
                  _part("mirror", 0, 0), _part("camera", 0, 220, yaw=90, width_mm=6)))


def folded_image():
    return Scene((_part("source", -185, 0), _part("object", -175, 0),
                  _part("lens", -25, 0, f_mm=100, diameter_mm=2.4),
                  _part("mirror", 0, 0), _part("camera", 0, 275, yaw=90, width_mm=6)))


PRESETS = {"立体折转": folded, "双输出干涉仪": interferometer,
           "折转双缝衍射": diffraction, "折转成像": folded_image}

from .space_recipes import RECIPES
PRESETS.update(RECIPES)
