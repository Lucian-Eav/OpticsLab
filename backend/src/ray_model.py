"""Cartesian, millimetre-based scene format for the independent ray workbench."""
from dataclasses import dataclass, replace
import json
from uuid import uuid4


KINDS = {
    "ray": "单光线", "point": "点光源", "beam": "平行光束",
    "mirror": "平面镜", "lens": "薄透镜", "slab": "玻璃板",
    "prism": "三棱镜", "screen": "接收屏",
}
SOURCE_KINDS = {"ray", "point", "beam"}
GLASS_KINDS = {"slab", "prism"}
MAX_OBJECTS = 80
MAX_RAYS = 240
MAX_FILE_BYTES = 256_000


@dataclass(frozen=True)
class Parameter:
    label: str
    minimum: float
    maximum: float
    step: float
    unit: str


PARAMETERS = {
    "x": Parameter("中心 X", -1000, 1000, 1, " mm"),
    "y": Parameter("中心 Y", -1000, 1000, 1, " mm"),
    "angle": Parameter("方向角", -180, 180, 1, " °"),
    "spread": Parameter("发散全角", 1, 360, 1, " °"),
    "count": Parameter("光线数", 1, 41, 1, ""),
    "size": Parameter("口径", 2, 500, 1, " mm"),
    "focal": Parameter("焦距", -1000, 1000, 1, " mm"),
    "thickness": Parameter("厚度", 1, 250, 1, " mm"),
    "index": Parameter("折射率", 1, 3, .01, ""),
}
SPECIFIC = {
    "ray": (), "point": ("spread", "count"), "beam": ("size", "count"),
    "mirror": ("size",), "lens": ("size", "focal"),
    "slab": ("size", "thickness", "index"), "prism": ("size", "thickness", "index"),
    "screen": ("size",),
}


@dataclass(frozen=True)
class Element:
    id: str
    kind: str
    name: str
    x: float
    y: float
    angle: float = 0
    size: float = 75
    focal: float = 50
    thickness: float = 32
    index: float = 1.5
    spread: float = 38
    count: int = 7

    @property
    def keys(self):
        return ("x", "y", "angle") + SPECIFIC[self.kind]


def element(kind, x=0, y=0, **values):
    defaults = {"name": KINDS[kind]}
    if kind == "beam":
        defaults["size"] = 40
    if kind == "prism":
        defaults.update(size=80, thickness=69.28)
    defaults.update(values)
    return Element(uuid4().hex, kind, x=x, y=y, **defaults)


@dataclass(frozen=True)
class Scene:
    title: str = "空白光路"
    elements: tuple = ()
    extensions: bool = False

    def get(self, ident):
        return next((e for e in self.elements if e.id == ident), None)

    def changed(self, updated):
        return replace(self, elements=tuple(updated if e.id == updated.id else e
                                            for e in self.elements))

    def to_json(self):
        validate(self)
        objects = [{key: getattr(e, key) for key in ("id", "kind", "name", *e.keys)}
                   for e in self.elements]
        return json.dumps({"format": "opticslab.rays", "version": 1, "unit": "mm",
                           "title": self.title, "extensions": self.extensions, "elements": objects},
                          ensure_ascii=False, indent=2, allow_nan=False)

    @classmethod
    def from_json(cls, text):
        try:
            if len(text) > MAX_FILE_BYTES:
                raise ValueError("光路文件过大。")
            doc = json.loads(text)
            if (type(doc) is not dict or doc.get("format") != "opticslab.rays"
                    or type(doc.get("version")) is not int or doc["version"] != 1
                    or doc.get("unit") != "mm"):
                raise ValueError("请选择版本 1 的 OpticsLab 几何光路文件。")
            raw = doc["elements"]
            if type(raw) is not list or len(raw) > MAX_OBJECTS:
                raise ValueError(f"光路最多支持 {MAX_OBJECTS} 个元件。")
            objects = []
            for values in raw:
                if type(values) is not dict:
                    raise ValueError("元件记录无效。")
                required = {"id", "kind", "name", "x", "y", "angle", *SPECIFIC[values["kind"]]}
                if set(values) != required:
                    raise ValueError("元件字段缺失或无法识别。")
                objects.append(Element(**values))
            scene = cls(doc["title"], tuple(objects), doc["extensions"])
        except (KeyError, TypeError, RecursionError, json.JSONDecodeError) as exc:
            raise ValueError("文件中的几何光路数据无效。") from exc
        validate(scene)
        return scene


def validate(scene):
    if not _label(scene.title, 80) or type(scene.extensions) is not bool:
        raise ValueError("光路名称或显示设置无效。")
    if len(scene.elements) > MAX_OBJECTS:
        raise ValueError(f"光路最多支持 {MAX_OBJECTS} 个元件。")
    ids = set()
    total = 0
    for e in scene.elements:
        if not _label(e.id, 80) or e.id in ids:
            raise ValueError("元件标识无效或重复。")
        if e.kind not in KINDS or not _label(e.name, 48):
            raise ValueError("元件类型或名称无效。")
        ids.add(e.id)
        for key in e.keys:
            value, spec = getattr(e, key), PARAMETERS[key]
            if (type(value) not in (int, float) or not spec.minimum <= value <= spec.maximum
                    or (key == "count" and type(value) is not int)
                    or (key == "focal" and abs(value) < .5)):
                raise ValueError(f"{e.name}的{spec.label}超出范围。")
        if e.kind in SOURCE_KINDS:
            total += 1 if e.kind == "ray" else e.count
    if total > MAX_RAYS:
        raise ValueError(f"单个光路最多追迹 {MAX_RAYS} 条入射光线。")


def _label(value, limit):
    return (isinstance(value, str) and 0 < len(value.strip()) <= len(value) <= limit
            and all(c.isprintable() for c in value))


EXAMPLES = {
    "lens": "薄透镜 · 实像", "virtual": "凹透镜 · 虚焦点",
    "glass": "玻璃板 · 平行侧移", "mirror": "平面镜 · 反射",
    "prism": "三棱镜 · 全反射", "empty": "空白光路",
}


def example(key):
    """Stable keys for entry points in future textbook chapters."""
    if key == "lens":
        items = (element("point", -100, 18, angle=-10, count=9),
                 element("lens", size=108), element("screen", 100, 0, size=100))
    elif key == "virtual":
        items = (element("beam", -100, 0, size=45), element("lens", focal=-50))
    elif key == "glass":
        items = (element("beam", -108, 0, size=30, count=5),
                 element("slab", angle=35, thickness=45, size=118),
                 element("screen", 105, 0, size=90))
    elif key == "mirror":
        items = (element("beam", -106, -30, angle=15, size=24, count=5),
                 element("mirror", angle=-42, size=104),
                 element("screen", 6, 70, angle=90, size=110))
    elif key == "prism":
        # Right isosceles prism. A beam crosses the upper sloping face normally,
        # meets the vertical face at 45°, then leaves along the lower face normal.
        items = (element("beam", 12, 75, angle=-135, size=10, count=5),
                 element("prism", size=112, thickness=56),
                 element("screen", 85, -59.33, angle=-45, size=55))
    elif key == "empty":
        items = ()
    else:
        raise KeyError(key)
    return Scene(EXAMPLES[key], items, key == "virtual")
