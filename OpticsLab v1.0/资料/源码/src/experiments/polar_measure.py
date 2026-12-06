"""Six-projection polarimeter and a calibrated Babinet null measurement."""
import numpy as np

from ..model import Experiment, Knob, Result, Trace, choice, panel
from .polarization import vector_panel


DESIGN_NM = 532.
CHANNELS = ("H", "V", "D", "A", "R", "L")
# (QWP fast axis, analyzer angle). With exp(-iwt), +S3 is left-handed
# when viewed from the detector toward the source, as in lecture 8 slide 10.
CHANNEL_OPTICS = ((None, 0), (None, 90), (None, 45), (None, 135), (0, 45), (0, 135))
ANGLES = np.linspace(0., 180., 361)
PIXELS = np.linspace(-1, 1, 81)  # millimetres on the receiver
SPOT = np.exp(-2 * (PIXELS[:, None]**2 + PIXELS[None, :]**2) / .34**2)
REFERENCE_SUM = SPOT.sum()


def axis(angle):
    theta = np.deg2rad(angle)
    return np.array([np.cos(theta), np.sin(theta)])


def retarder(angle, delay):
    fast, slow = axis(angle), axis(angle + 90)
    return np.outer(fast, fast) + np.exp(1j*np.deg2rad(delay))*np.outer(slow, slow)


def coherency(field):
    return np.outer(field, field.conjugate())


def stokes(matrix):
    cross = matrix[1, 0]
    return np.array([matrix.trace().real, (matrix[0, 0]-matrix[1, 1]).real,
                     2*cross.real, 2*cross.imag])


def analyze(matrix, angle):
    a = axis(angle)
    return np.maximum(0., np.einsum("i...,ij,j...->...", a, matrix, a).real)


def detector_frame(power):
    return panel(SPOT*power, "探测器面 · 入射峰值为 1", PIXELS, PIXELS)


def sensor_reading(frame):
    """Integrating power meter, calibrated against a unit incident beam."""
    return float(np.asarray(frame).sum()/REFERENCE_SUM)


def measure(v, power):
    frame = v.get("_sensor")
    return sensor_reading(SPOT*power if frame is None else frame)


def describe(s):
    s0, s1, s2, s3 = s
    if s0 < 1e-9:
        return "无光", None
    degree = float(np.linalg.norm(s[1:])/s0)
    if degree < 1e-6:
        return "非偏振光", degree
    if degree < .999:
        label = "部分偏振"
    elif abs(s3)/s0 < 1e-6:
        label = "线偏振"
    elif np.hypot(s1, s2)/s0 < 1e-6:
        label = "圆偏振"
    else:
        label = "椭圆偏振"
    sense = ("左旋" if s3 > 0 else "右旋") if abs(s3)/s0 > 1e-6 else ""
    return label + (" · " + sense if sense else ""), degree


# Independent source preparations; all have the same incident power.
def unknown_beam(sample):
    linear = axis(28)
    left = np.array([1, 1j])/np.sqrt(2)
    elliptical = retarder(32, 76) @ axis(0)
    unpolarized = np.eye(2)/2
    return (coherency(left), unpolarized, coherency(linear), coherency(elliptical),
            .42*coherency(elliptical) + .58*unpolarized, coherency(left.conjugate()))[sample]


def polarimeter_optics(v):
    setting = int(v["setting"])
    if setting:
        q, angle = CHANNEL_OPTICS[setting-1]
        return q, (angle + v["offset"]) % 180.
    return (v["qaxis"] if v["qwp"] else None), v["analyzer"]


def live_polarimeter(v):
    matrix = unknown_beam(int(v["sample"]))
    q, a = polarimeter_optics(v)
    if q is not None:
        plate = retarder(q, 90)
        matrix = plate @ matrix @ plate.conj().T
    return matrix, a


def reconstruct(readings):
    """Invert only the independently saved detector projections."""
    if any(channel not in readings for channel in CHANNELS):
        return None
    h, v, d, a, r, l = (readings[channel] for channel in CHANNELS)
    return np.array([h+v, h-v, d-a, l-r])


def _stokes_text(values):
    return " / ".join(f"{0 if abs(x)<.0005 else x:.3f}" for x in values)


def polarimeter(v):
    matrix, angle = live_polarimeter(v)
    power = float(analyze(matrix, angle))
    tr = Trace(ANGLES, [("功率", analyze(matrix, ANGLES))], "检偏器角扫描",
               "检偏角 / °", "P / P入", angle, None if v["setting"] else "analyzer")
    state = v.get("_state") or {}
    readings = state.get("channels", {})
    recovered = reconstruct(readings)
    metrics = [("探测功率 P / P入", f"{power:.4f}"), ("已记录通道", f"{len(readings)} / 6")]
    for a, b in zip(CHANNELS[::2], CHANNELS[1::2]):
        values = [f"{readings[k]:.3f}" if k in readings else "—" for k in (a, b)]
        metrics.append((f"{a} / {b}", " / ".join(values)))
    if recovered is not None:
        kind, degree = describe(recovered)
        metrics += [("重建 S₀ / S₁", _stokes_text(recovered[:2])),
                    ("重建 S₂ / S₃", _stokes_text(recovered[2:])),
                    ("判别 · 偏振度", f"{kind}  {degree:.3f}" if degree is not None else kind)]
    if v["reveal"]:
        truth = stokes(unknown_beam(int(v["sample"])))
        label, degree = describe(truth)
        metrics.append(("样品档案 · 已揭晓", f"{label}  {degree:.3f}"))
    hint = state.get("note") or "先自由扫描，再逐一切换 H、V、D、A、R、L 并记录当前通道。"
    return Result([detector_frame(power)], tr, metrics, hint)


PLATE_TYPES = ("四分之一波片", "半波片", "全波片", "空架")
PLATE_DELAYS = (90., 180., 360., 0.)
UNKNOWN_DELAYS = (72., 225., 432.)  # design-wavelength retardances, used only in forward optics/reveal
WEDGE_ZERO_MM = .60  # hidden mechanical offset, found by finding an extinction
WEDGE_K = 90.        # degrees per mm at 532 nm
POSITIONS = np.linspace(-5., 5., 1001)
EXTINCTION_LIMIT = .0001
STATIONS = ("起偏器后", "第一片后", "第二片后", "检偏器后")


def train_order(v):
    return ("b", "a") if v["order"] else ("a", "b")


def train_fields(v):
    field = axis(v["input"]).astype(complex)
    fields = [field]
    for tag in train_order(v):
        design_delay = PLATE_DELAYS[int(v["plate_"+tag])]
        field = retarder(v["axis_"+tag], design_delay*DESIGN_NM/v["w"]) @ field
        fields.append(field)
    analyzer = axis(v["analyzer"])
    fields.append(analyzer*(analyzer @ field))
    return fields


def wedge_slope(wavelength):
    return WEDGE_K*DESIGN_NM/wavelength


def compensation_power(v, position):
    # Decompose the +45° input on the common x/y axes; the −45° analyzer
    # subtracts the two propagated components. Both components carry half the power.
    delay = wedge_slope(v["w"])*(np.asarray(position)-WEDGE_ZERO_MM)
    if v["insert"]:
        delay = delay + UNKNOWN_DELAYS[int(v["sample"])]*DESIGN_NM/v["w"]
    projected = (1-np.exp(1j*np.deg2rad(delay)))/2
    return abs(projected)**2


def measured_delay(x0, x1, wavelength):
    delay = -wedge_slope(wavelength)*(x1-x0) % 360.
    return 0. if np.isclose(delay, 360., atol=1e-9, rtol=0) else delay


def ellipse_panel(field, name):
    ellipse = vector_panel(name)
    phase = np.linspace(0., 2*np.pi, 181)
    orbit = (field[:, None]*np.exp(-1j*phase)).real
    ellipse.paths = [(orbit[0], orbit[1], "trajectory")]
    return ellipse


def compensator(v):
    if not v["mode"]:
        fields = train_fields(v)
        matrix = coherency(fields[-2])
        power = float(np.vdot(fields[-1], fields[-1]).real)
        station = int(v["station"])
        value = stokes(coherency(fields[station]))
        shape, _ = describe(value)
        panels = [detector_frame(power), ellipse_panel(fields[station], STATIONS[station]+" · 电场轨迹")]
        tr = Trace(ANGLES, [("探测功率", analyze(matrix, ANGLES))], "末端检偏器角扫描",
                   "检偏角 / °", "P / P入", v["analyzer"], "analyzer")
        return Result(panels, tr, [("探测功率 P / P入", f"{power:.4f}"), (STATIONS[station], shape),
                                   ("光站 S₀ / S₁", _stokes_text(value[:2])),
                                   ("光站 S₂ / S₃", _stokes_text(value[2:]))],
                      "选择读数光站比较电场轨迹。在 532 nm，两片同轴四分之一波片合成半波片。")
    state = v.get("_state") or {}
    power = float(compensation_power(v, v["position"]))
    tr = Trace(POSITIONS, [("探测功率", compensation_power(v, POSITIONS))], "平移晶楔寻找消光位置",
               "晶楔刻度 x / mm", "P / P入", v["position"], "position")
    metrics = [("探测功率 P / P入", f"{power:.5f}"), ("晶楔标定", f"{wedge_slope(v['w']):.2f} °/mm")]
    for k, label in (("x0", "空架"), ("x1", "插片")):
        if k in state:
            tr.marks.append((label, state[k]))
        metrics.append((label+"消光刻度", f"{state[k]:+.2f} mm" if k in state else "待记录"))
    if "x0" in state and "x1" in state:
        delay = measured_delay(state["x0"], state["x1"], v["w"])
        metrics.append(("实测延迟 · 模 360°", f"{delay:.1f}° + m×360°"))
    if v["reveal"]:
        delay = UNKNOWN_DELAYS[int(v["sample"])]*DESIGN_NM/v["w"]
        metrics.append(("样品档案 · 已揭晓", f"{delay:.1f}°"))
    return Result([detector_frame(power)], tr, metrics, state.get("note") or
                  "抽出未知片，移晶楔至暗点后记录空架零点。再插片，寻找并记录新的暗点。")


def act(key, action_id, v, state):
    if action_id == "clear":
        return {}
    updated = dict(state or {})
    if key == "polarimeter" and action_id == "record":
        if not v["setting"]:
            updated["note"] = "请先选择一个标定通道 H、V、D、A、R 或 L，再按记录。"
            return updated
        if v["offset"] % 180:
            updated["note"] = "当前检偏器已偏离标定方向。把通道检偏偏移调回 0°，再记录。"
            return updated
        channel = CHANNELS[int(v["setting"])-1]
        matrix, angle = live_polarimeter(v)
        reading = measure(v, analyze(matrix, angle))
        updated["channels"] = {**updated.get("channels", {}), channel: reading}
        updated["note"] = f"已记录 {channel} 通道的探测功率 {reading:.4f}。"
    elif key == "compensator" and action_id == "null":
        power = measure(v, compensation_power(v, v["position"]))
        if not v["mode"]:
            updated["note"] = "请先切换到巴比涅消光测量。"
        elif power > EXTINCTION_LIMIT:
            updated["note"] = "探测器尚有透射光。微调晶楔，使相对功率降至 0.0001 以下。"
        else:
            k, label = ("x1", "插片") if v["insert"] else ("x0", "空架")
            updated[k] = v["position"]
            updated["note"] = f"已记录{label}暗点 {v['position']:+.2f} mm。"
    return updated


SOURCE = "教材 §9.2、§10.1–10.2 · 第八章课件 8–21、134–148 页"
EXPERIMENTS = (
    Experiment("polarimeter", "未知光的六态检偏", SOURCE,
               "旋转检偏器、插拔四分之一波片，用六次功率读数识别盲样。",
               "检偏器转一圈，读数始终相同。怎样判断来光是圆偏振光还是非偏振光？",
               "S₀=H+V，S₁=H−V，S₂=D−A，S₃=L−R",
               "532 nm 理想元件，各盲样的入射功率均为 1。从接收端迎光观察，S₃>0 为左旋。",
               (choice("sample", "未知光源", tuple("盲样 "+x for x in "ABCDEF")),
                choice("setting", "测量配置", ("自由调节",)+CHANNELS),
                Knob("analyzer", "检偏角", "°", 0, 180, 1, 0),
                choice("qwp", "四分之一波片", ("抽出", "插入")),
                Knob("qaxis", "波片快轴", "°", 0, 180, 1, 0),
                Knob("offset", "通道检偏偏移", "°", -90, 90, 1, 0),
                choice("reveal", "样品档案", ("保持盲测", "揭晓真值"))), polarimeter),
    Experiment("compensator", "双波片与巴比涅补偿", SOURCE,
               "交换两片波片，逐站读取偏振态，再用晶楔的两次消光刻度测量未知延迟。",
               "两片同轴四分之一波片怎样等效为半波片？一次消光测量能否确定整波级次？",
               "E出=J₂J₁E入，δ未知=−κ(x₁−x₀) mod 360°",
               "正入射、无损、忽略双折射色散。器件标定波长 532 nm，巴比涅测量时两晶轴与未知片对准。",
               (choice("mode", "实验光路", ("双波片串联", "巴比涅消光测量")),
                choice("station", "读数光站", STATIONS, 2),
                choice("order", "沿光路顺序", ("A → B", "B → A")),
                Knob("position", "晶楔刻度 x", "mm", -5, 5, .01, 0),
                choice("insert", "未知片架", ("抽出", "插入")),
                choice("sample", "未知波片", ("盲片甲", "盲片乙", "盲片丙")),
                choice("plate_a", "波片 A", PLATE_TYPES),
                Knob("axis_a", "A 快轴方向", "°", 0, 180, 1, 45),
                choice("plate_b", "波片 B", PLATE_TYPES),
                Knob("axis_b", "B 快轴方向", "°", 0, 180, 1, 45),
                Knob("input", "起偏方向", "°", 0, 180, 1, 0),
                Knob("analyzer", "检偏方向", "°", 0, 180, 1, 90),
                Knob("w", "波长 λ", "nm", 460, 650, 1, 532),
                choice("reveal", "样品档案", ("保持盲测", "揭晓真值"))), compensator),
)
PRESETS = {
    "polarimeter": (("盲样 A · 检偏角扫描", {}), ("盲样 B · 同强度对照", {"sample": 1}),
                    ("盲样 D · 六次投影", {"sample": 3, "setting": 1}),
                    ("盲样 E · 测偏振度", {"sample": 4, "setting": 1})),
    "compensator": (("同轴双四分之一波片", {}),
                    ("斜轴波片 · A 后接 B", {"plate_b": 1, "axis_a": 0, "axis_b": 22}),
                    ("斜轴波片 · 交换次序", {"plate_b": 1, "axis_a": 0, "axis_b": 22, "order": 1}),
                    ("未知片 · 先测空架", {"mode": 1}),
                    ("整波级次 · 盲片丙", {"mode": 1, "sample": 2})),
}
SCAN_KEYS = {"polarimeter": lambda v: "offset" if v["setting"] else "analyzer",
             "compensator": lambda v: "position" if v["mode"] else "analyzer"}
ENABLED = {"polarimeter": lambda v: {"analyzer": not v["setting"], "qwp": not v["setting"],
                                    "qaxis": not v["setting"] and bool(v["qwp"]), "offset": bool(v["setting"])},
           "compensator": lambda v: {
               **{k: not v["mode"] for k in ("station", "order", "input", "analyzer", "plate_a", "plate_b")},
               **{"axis_"+tag: not v["mode"] and v["plate_"+tag] != 3 for tag in ("a", "b")},
               **{k: bool(v["mode"]) for k in ("position", "sample", "insert", "reveal")}}}
ACTIONS = {"polarimeter": (("记录当前通道", "record"), ("清空六态记录", "clear")),
           "compensator": (("记录当前消光位置", "null"), ("清空消光记录", "clear"))}
RESET_KEYS = {"polarimeter": ("sample",), "compensator": ("sample", "w")}
