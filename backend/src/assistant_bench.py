"""Translate a model's proposed edits into a validated, reversible bench scene."""
from dataclasses import replace
from collections import Counter
import json
import math

import numpy as np

from .space_model import LABELS, PRESETS, SPECS, Scene, placed_element, validate


def object_schema(fields):
    return {"type": "object", "properties": fields, "required": list(fields),
            "additionalProperties": False}


COMPONENT = {"type": "string", "enum": list(SPECS)}
POSE = ("x_mm", "y_mm", "z_mm", "yaw_deg", "pitch_deg", "roll_deg")
EDIT = {"oneOf": [
    object_schema({"kind": {"const": kind}, "number": {"type": "integer"},
                   "key": {"enum": [s.key for s in specs] + list(POSE)}, "value": {"type": "number"}})
    for kind, specs in SPECS.items()
]}
SCHEMA = object_schema({
    "preset": {"type": "string", "enum": ["", *PRESETS]},
    "add": {"type": "array", "items": COMPONENT},
    "edits": {"type": "array", "items": EDIT},
    "reply": {"type": "string"},
})


def propose(scene, plan, selected=None):
    if not isinstance(plan, dict) or set(plan) != set(SCHEMA["properties"]):
        raise ValueError("回复中缺少有效的光路方案。")
    preset, add, edits, reply = (plan[k] for k in ("preset", "add", "edits", "reply"))
    if not isinstance(preset, str) or (preset and preset not in PRESETS):
        raise ValueError("未找到模型指定的光路。")
    if not isinstance(add, list) or not isinstance(edits, list) or len(add) + len(edits) > 64:
        raise ValueError("本次修改过多，请分两次描述。")
    if not isinstance(reply, str):
        raise ValueError("未收到文字回复。")
    elements = list((PRESETS[preset]() if preset else scene).elements)
    active = next((e for e in elements if e.id == selected), elements[-1] if elements else None)
    notes = [f"载入「{preset}」，替换当前台面"] if preset else []
    for kind in add:
        if not isinstance(kind, str) or kind not in SPECS:
            raise ValueError("方案含有未知器件。")
        active = placed_element(elements, active, kind)
        elements.append(active)
        notes.append(f"添加{LABELS[kind]}")
    for edit in edits:
        if not isinstance(edit, dict) or set(edit) != {"kind", "number", "key", "value"}:
            raise ValueError("器件参数修改格式无效。")
        kind, number, key, value = (edit[k] for k in ("kind", "number", "key", "value"))
        if not isinstance(kind, str) or kind not in SPECS or type(number) is not int or number < 1:
            raise ValueError("请指明需要修改的器件及其序号。")
        if not isinstance(key, str) or type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError("器件参数需要有限数值。")
        matches = [i for i, e in enumerate(elements) if e.kind == kind]
        if number > len(matches):
            raise ValueError(f"光路中没有第 {number} 个{LABELS[kind]}。")
        i = matches[number - 1]
        e = elements[i]
        if key in POSE[:3]:
            pos = list(e.position)
            pos[POSE.index(key)] = value
            elements[i] = replace(e, position=tuple(pos))
            label, unit = key[0].upper(), "mm"
        elif key in POSE[3:]:
            elements[i] = replace(e, **{key: value})
            label, unit = ("偏航", "俯仰", "滚转")[POSE.index(key)-3], "°"
        else:
            spec = next((s for s in SPECS[kind] if s.key == key), None)
            if spec is None:
                raise ValueError(f"{LABELS[kind]}没有参数 {key}。")
            elements[i] = replace(e, params={**e.params, key: value})
            label, unit = spec.label, spec.unit
        notes.append(f"{LABELS[kind]} {number} · {label} → {value:g} {unit}".rstrip())
    candidate = Scene(tuple(elements))
    validate(candidate)
    return candidate, notes


def detector_reading(result):
    if result is None:
        return "当前没有已完成的相机读数。"
    if result.intensity is None:
        return result.message or "相机暂无光强图。"
    text = f"到达 {result.arrivals} 路，探测功率 {result.power:.5g} P₀，视场 {result.width_mm:g} mm。"
    row = result.intensity[len(result.intensity) // 2]
    if len(row) > 4 and row.max() > 0:
        peaks = np.flatnonzero((row[1:-1] > row[:-2]) & (row[1:-1] >= row[2:])
                               & (row[1:-1] > row.max() * .08)) + 1
        offsets = (peaks - (len(row)-1)/2) * result.width_mm / len(row)
        right = offsets[offsets > result.width_mm / len(row)]
        if right.size:
            text += f" 中心右侧首个显著峰 x = {right[0]:.4f} mm。"
    return text


def messages(question, scene, selected, observation, history, geometry="", camera_id=None):
    catalog = "\n".join(f"{k} {LABELS[k]}: " +
                        ", ".join(f"{s.key}={s.label}({s.unit})" for s in specs)
                        for k, specs in SPECS.items())
    system = (
        "你是 OpticsLab 物理光学实验助手。用简洁中文对话，以结构化结果回答。"
        "preset 为预设名或空字符串；add 依次添加器件；edits 修改参数；reply 给学生解释。"
        "当前台面、追迹和读数来自仿真器。根据实物布局作答，不从实验名称猜布局。选择预设时 add=[]。"
        "只修改学生点名的参数，禁止自行调整缝宽、相机宽度等其余参数。"
        "只有明确要求新建或载入时才能选预设。调整现有台面时 preset 留空。"
        "学生问为什么、询问读数或需求不明确时，只回答或澄清，不改光路。"
        "number 是同一种器件从 1 开始的序号。沿 +X 直线搭建时可指定 x_mm,y_mm,z_mm；"
        "姿态 yaw_deg,pitch_deg,roll_deg。注意单位换算。测量数据只引用提供的相机读数，预计值须标明。"
        "修改只生成预览，点击应用后才会仿真。例：要 532 nm 双缝，preset=双缝衍射，"
        "设置波长须用 {\"kind\":\"source\",\"number\":1,\"key\":\"wavelength_nm\",\"value\":532}。"
        "设置双缝中心距用 {\"kind\":\"double_slit\",\"number\":1,\"key\":\"spacing_mm\",\"value\":0.3}。"
        "\n可用预设：" + "、".join(PRESETS) + "\n器件与参数：\n" + catalog)
    counts = Counter()
    rows = []
    for e in scene.elements:
        counts[e.kind] += 1
        rows.append({"kind": e.kind, "number": counts[e.kind], "selected": e.id == selected,
                     "detector": e.id == camera_id, "position_mm": e.position,
                     "angles_deg": [e.yaw_deg, e.pitch_deg, e.roll_deg], "params": e.params})
    # The context window is shared with the catalogue, few-shot examples and reply.
    # Keep selected and active measuring instruments in view on a crowded bench.
    rows.sort(key=lambda r: not (r['selected'] or r['detector'] or r['kind'] == 'source'))
    context = json.dumps(rows[:15], ensure_ascii=False, separators=(",", ":"))
    if len(rows) > 15:
        context += f'（参数表另有 {len(rows)-15} 件未展开；需要时请选中目标元件）'
    inventory = '、'.join(f'{LABELS[k]}×{n}' for k,n in counts.items()) or '空台面'
    examples = [
        {"role": "user", "content": "用双缝衍射预设，给我波长 600 nm、缝距 0.40 mm 的实验。"},
        {"role": "assistant", "content": '{"preset":"双缝衍射","add":[],"edits":['
         '{"kind":"source","number":1,"key":"wavelength_nm","value":600},'
         '{"kind":"double_slit","number":1,"key":"spacing_mm","value":0.4}],"reply":"准备好双缝方案，应用后可观察条纹。"}'},
        {"role": "user", "content": "只把波长改成 550 nm。"},
        {"role": "assistant", "content": '{"preset":"","add":[],"edits":['
         '{"kind":"source","number":1,"key":"wavelength_nm","value":550}],"reply":"将沿用当前光路，只改变光源波长。"}'},
    ]
    return [{"role": "system", "content": system}, *examples, *history[-6:],
            {"role": "user", "content": f"台面清单：{inventory}\n当前台面：{context}\n现场几何与追迹：\n{geometry}\n当前相机：{observation}\n学生：{question}"}]
