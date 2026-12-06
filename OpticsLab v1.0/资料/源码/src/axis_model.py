"""Saved coaxial prescriptions. Lengths and axial coordinates are in mm."""

from dataclasses import dataclass, field, replace
import json
import math
from uuid import uuid4

from .model import Knob, choice


Z_MIN_MM, Z_MAX_MM = -2000.0, 2000.0
SCHEMA = "opticslab.axis"
FORMAT_VERSION = 1
MAX_ELEMENTS = 64
MAX_JSON_CHARS = 131072

LABELS = {
    "source": "光源", "object": "物面", "lens": "薄透镜", "aperture": "圆孔",
    "slit": "单缝", "double_slit": "双缝", "grating": "振幅光栅",
    "polarizer": "偏振片", "waveplate": "波片", "camera": "相机",
}


def angle():
    return Knob("angle_deg", "轴方位角", "°", -180, 180, 1, 0)


SPECS = {
    "source": (
        Knob("wavelength_nm", "真空波长", "nm", 400, 700, 1, 532),
        Knob("waist_mm", "高斯束腰半径", "mm", 0.15, 2.0, 0.01, 1.20),
        Knob("polarization_deg", "线偏振方位角", "°", -180, 180, 1, 0),
    ),
    "object": (
        choice("pattern", "物面图案", ("字母 F", "条纹", "光点", "全透")),
        Knob("size_mm", "图案尺寸", "mm", 0.12, 2.4, 0.01, 0.80),
    ),
    "lens": (
        Knob("f_mm", "焦距", "mm", -500, 500, 1, 100),
        Knob("diameter_mm", "通光直径", "mm", 0.20, 4.0, 0.01, 2.40),
    ),
    "aperture": (Knob("diameter_mm", "孔径", "mm", 0.04, 4.0, 0.01, 0.60),),
    "slit": (Knob("width_mm", "缝宽", "mm", 0.02, 1.50, 0.01, 0.10),),
    "double_slit": (
        Knob("width_mm", "单缝宽度", "mm", 0.02, 1.0, 0.01, 0.08),
        Knob("spacing_mm", "双缝中心距", "mm", 0.04, 2.4, 0.01, 0.30),
    ),
    "grating": (Knob("period_mm", "光栅周期", "mm", 0.04, 1.0, 0.01, 0.18),),
    "polarizer": (angle(),),
    "waveplate": (angle(), Knob("retardance_deg", "相位延迟", "°", -360, 360, 1, 90)),
    "camera": (),
}


@dataclass(frozen=True)
class Element:
    id: str
    kind: str
    z_mm: float
    params: dict = field(default_factory=dict)


def new_element(kind, z_mm):
    if kind not in SPECS:
        raise ValueError("无法识别元件类型")
    return Element(uuid4().hex, kind, z_mm, {k.key: k.initial for k in SPECS[kind]})


def finite_value(value):
    return type(value) in (int, float) and abs(value) <= 1e100 and math.isfinite(value)


@dataclass(frozen=True)
class Bench:
    elements: tuple = ()

    def ordered(self):
        # Cameras sample the outgoing field. Masks sharing a plane act in insertion order.
        rank = {"source": -1, "camera": 1}
        return tuple(sorted(self.elements, key=lambda e: (e.z_mm, rank.get(e.kind, 0))))

    def to_json(self):
        validate(self)
        return json.dumps({
            "format": SCHEMA, "version": FORMAT_VERSION, "length_unit": "mm",
            "elements": [
                {"id": e.id, "kind": e.kind, "z_mm": e.z_mm, "params": dict(e.params)}
                for e in self.elements
            ],
        }, ensure_ascii=False, indent=2, allow_nan=False)

    @classmethod
    def from_json(cls, text):
        if not isinstance(text, str) or len(text) > MAX_JSON_CHARS:
            raise ValueError("光路文件过大或内容无效")
        try:
            data = json.loads(text)
        except (ValueError, RecursionError) as exc:
            raise ValueError("无法读取光路 JSON") from exc
        if (not isinstance(data, dict) or data.get("format") != SCHEMA
                or type(data.get("version")) is not int or data["version"] != FORMAT_VERSION
                or data.get("length_unit") != "mm"):
            raise ValueError("光路文件的格式、版本或长度单位不受支持")
        records = data.get("elements")
        if not isinstance(records, list) or len(records) > MAX_ELEMENTS:
            raise ValueError(f"光路元件列表无效，每台最多 {MAX_ELEMENTS} 个元件")
        if any(not isinstance(r, dict) or r.keys() != {"id", "kind", "z_mm", "params"} for r in records):
            raise ValueError("光路元件记录不完整")
        bench = cls(tuple(Element(**r) for r in records))
        validate(bench)
        return bench


def validate(bench):
    if not isinstance(bench, Bench) or len(bench.elements) > MAX_ELEMENTS:
        raise ValueError(f"每台最多 {MAX_ELEMENTS} 个元件")
    ids, unique = set(), set()
    for e in bench.elements:
        if not isinstance(e, Element) or not isinstance(e.kind, str) or e.kind not in SPECS:
            raise ValueError("无法识别元件类型")
        if not isinstance(e.id, str) or not 1 <= len(e.id.strip()) <= 96 or e.id in ids:
            raise ValueError("元件标识缺失或重复")
        ids.add(e.id)
        if e.kind in ("source", "object"):
            if e.kind in unique:
                raise ValueError(f"同一光路只能有一个{LABELS[e.kind]}")
            unique.add(e.kind)
        if not finite_value(e.z_mm) or not Z_MIN_MM <= e.z_mm <= Z_MAX_MM:
            raise ValueError("元件轴坐标须在 −2000 至 2000 mm 之间")
        specs = SPECS[e.kind]
        if not isinstance(e.params, dict) or e.params.keys() != {k.key for k in specs}:
            raise ValueError(f"{LABELS[e.kind]}的参数不完整或无法识别")
        for knob in specs:
            value = e.params[knob.key]
            if (not finite_value(value) or not knob.low <= value <= knob.high
                    or (knob.choices and value != int(value))):
                raise ValueError(f"{knob.label}的取值不在有效范围")
        if e.kind == "lens" and abs(e.params["f_mm"]) < 10:
            raise ValueError("焦距绝对值须至少为 10 mm")
        if e.kind == "double_slit" and e.params["spacing_mm"] <= e.params["width_mm"]:
            raise ValueError("双缝中心距须大于单缝宽度")


def _part(kind, z, **params):
    e = new_element(kind, z)
    return replace(e, params={**e.params, **params})


def imaging():
    return Bench((_part("source", -10, waist_mm=1.5), _part("object", 0),
                  _part("lens", 150), _part("camera", 450)))


def double_slit():
    return Bench((_part("source", 0, waist_mm=1.0), _part("double_slit", 20),
                  _part("camera", 270)))


def spatial_filter():
    return Bench((_part("source", -10), _part("object", 0), _part("lens", 80, f_mm=80),
                  _part("aperture", 160, diameter_mm=0.30), _part("lens", 240, f_mm=80),
                  _part("camera", 320)))


def polarization():
    return Bench((_part("source", 0), _part("polarizer", 25), _part("camera", 50),
                  _part("polarizer", 75, angle_deg=45), _part("camera", 100)))


def slit_propagation():
    return Bench((_part("source", 0), _part("slit", 20, width_mm=0.18),
                  _part("camera", 30), _part("camera", 320)))


def circular_pupil():
    return Bench((_part("source", 0, waist_mm=1.5), _part("aperture", 20, diameter_mm=0.60),
                  _part("lens", 20, f_mm=150), _part("camera", 170)))


def grating_self_image():
    # Full Talbot distance for the paraxial, coherent grating: 2 d² / λ.
    return Bench((_part("source", 0), _part("grating", 10, period_mm=0.20),
                  _part("camera", 10), _part("camera", 10 + 2 * .20**2 / .000532)))


def waveplate_analysis():
    return Bench((_part("source", 0), _part("waveplate", 20, angle_deg=45),
                  _part("polarizer", 35), _part("camera", 60)))


PRESETS = {
    "单透镜成像": imaging, "双缝衍射": double_slit,
    "4f 空间滤波": spatial_filter, "偏振片与双相机": polarization,
    "单缝近场与远场": slit_propagation, "圆孔的焦面衍射": circular_pupil,
    "光栅泰伯自成像": grating_self_image, "四分之一波片与检偏": waveplate_analysis,
}
