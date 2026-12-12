"""Polarimeter measurements and a twisted-nematic liquid crystal pixel."""
from functools import lru_cache

import numpy as np

from ..model import Experiment, Knob, Result, Trace, choice, panel


# Monochromatic sucrose measurements at 589 nm and 20 °C. Concentrations
# shown on the instrument are g per 100 mL, and tube lengths are dm.
SPECIFIC_ROTATION = 66.5
STANDARD = 30 * 100 / (SPECIFIC_ROTATION * 2)
BLINDS = (13.75, 19.50)
DIAL_OFFSET = 2.4
SAMPLES = ("空白水管", "标准糖液", "盲样 A", "盲样 B", "配制糖液", "法拉第玻璃")
FARADAY = 5
VERDET_DEG = 300.0  # degrees per tesla metre in this model glass


def rotations(v):
    """Signed rotations with respect to one fixed pair of laboratory axes."""
    sample = int(v["sample"])
    if sample == FARADAY:
        forward = VERDET_DEG * v["field"] * (v["length"] / 10)
        backward = forward
    else:
        concentration = (0., STANDARD, *BLINDS, v["concentration"])[sample]
        forward = SPECIFIC_ROTATION * v["length"] * concentration / 100
        backward = -forward
    return forward, forward + backward if v["mirror"] else forward


def polarimeter_power(v, dial):
    _, output = rotations(v)
    return np.cos(np.deg2rad(np.asarray(dial) - DIAL_OFFSET - output)) ** 2


def _difference(angle, reference):
    # A linear analyzer has a 180° ambiguity. The available sugar solutions
    # give less than 90° of rotation over the supported lengths.
    return (angle - reference + 90) % 180 - 90


def _sample_setting(v):
    sample = int(v["sample"])
    tuning = v["field"] if sample == FARADAY else v["concentration"] if sample == 4 else 0
    return sample, bool(v["mirror"]), tuning


def _record_null(v, state):
    sample = int(v["sample"])
    if polarimeter_power(v, v["analyzer"]) > .00003:
        return state | {"message": "尚未消光，请转动检偏器，使相对光强低于 0.00003。"}
    saved = dict(state.get("nulls", {}))
    dial = float(v["analyzer"])
    if not v["mirror"] and sample <= 3:
        saved[sample] = dial
    observations = state.get("observations", {}) | {_sample_setting(v): dial}
    return state | {"nulls": saved, "observations": observations,
                    "message": f"已记录{SAMPLES[sample]}的{'往返' if v['mirror'] else '单程'}刻度 {dial:.1f}°。"}


def _estimated_concentration(nulls, sample):
    if not {0, 1, sample}.issubset(nulls):
        return None
    calibration = _difference(nulls[1], nulls[0])
    if calibration <= 0:
        return None
    return STANDARD * _difference(nulls[sample], nulls[0]) / calibration


def _direction_panel(forward, output):
    p = panel(np.zeros((2, 2)), "固定实验室坐标", [-1.1, 1.1], [-1.1, 1.1], "x", "y", "vector")
    p.equal = True
    for angle, radius, style in ((0, 1., "line"), (forward, .83, "section"), (output, .64, "trajectory")):
        unit = np.array([np.cos(np.deg2rad(angle)), np.sin(np.deg2rad(angle))])
        xy = radius * np.outer(unit, [-1, 1])
        p.paths.append((*xy, style))
    return p


def rotation(v):
    sample = int(v["sample"])
    forward, output = rotations(v)
    state = v.get("_state") or {}
    saved = state.get("nulls", {})
    power = float(polarimeter_power(v, v["analyzer"]))
    x = np.linspace(-1.8, 1.8, 121)
    irradiance = power * np.exp(-2 * (x[:, None]**2 + x[None, :]**2) / .72**2)
    camera = panel(irradiance, "检偏后相机", x, x)
    angles = np.linspace(0, 180, 721)
    trace = Trace(angles, [("透过光强", polarimeter_power(v, angles))], "检偏刻度扫描",
                  "检偏器刻度 / °", "I / I₀", v["analyzer"], "analyzer")
    observation = state.get("observations", {}).get(_sample_setting(v))
    if observation is not None:
        trace.marks = [("记", observation)]
    readings = [("光斑峰值 I/I₀", f"{power:.5f}")]
    if sample in (2, 3):
        estimate = _estimated_concentration(saved, sample)
        readings.append(("实测盲样浓度", "待记录三次消光" if estimate is None else f"{estimate:.2f} g/100 mL"))
        readings.append(("盲样消光刻度", "未记录" if sample not in saved else f"{saved[sample]:.1f}°"))
    else:
        readings += [("单程旋角", f"{forward:+.1f}°"), ("出射旋角（固定轴）", f"{output:+.1f}°")]
    def dial_text(index):
        return f"{saved[index]:.1f}°" if index in saved else "—"
    readings.append(("已记空白 / 标准", f"{dial_text(0)} / {dial_text(1)}"))
    if sample == 1:
        readings.append(("标准液浓度", f"{STANDARD:.3f} g/100 mL"))
    if observation is not None and 0 in saved:
        measured = _difference(observation, saved[0])
        readings.append(("相对空白的实测旋角", f"{measured:+.1f}°"))
    instructions = state.get("message", "点选角扫描曲线寻找暗点，再记录消光刻度。")
    return Result([camera, _direction_panel(forward, output)], trace, readings,
                  f"{instructions} 方向图中长线、点划线、短实线分别表示入射、首程和出射偏振。")


# Normal incidence, positive uniaxial medium, ideal polarizers. Azimuth twists
# by 90° from one rubbed glass surface to the other. Surface tilt is anchored.
N_O, N_E, THRESHOLD, LAYERS = 1.50, 1.70, 1.2, 64
FACES = np.linspace(0., 1., LAYERS + 1)
SWEEP = np.linspace(0., 6., 25)
PITCH = 24


def director(fraction, voltage):
    f = np.asarray(fraction)
    drive = np.sqrt(max(0., (voltage / THRESHOLD)**2 - 1))
    tilt = np.arctan(2.25 * drive * np.sin(np.pi * f))
    return f * np.pi / 2, tilt


@lru_cache(maxsize=480)
def lcd_layers(voltage, wavelength, thickness):
    """Jones vectors at cell faces. Lengths supplied in V, nm and μm."""
    azimuth, tilt = director((FACES[:-1] + FACES[1:]) / 2, voltage)
    effective = (np.cos(tilt)**2 / N_E**2 + np.sin(tilt)**2 / N_O**2)**-.5
    delay = 2 * np.pi * (effective - N_O) * thickness * 1000 / (wavelength * LAYERS)
    axes = np.stack((np.cos(azimuth), np.sin(azimuth)), axis=1)
    jones = np.empty((LAYERS + 1, 2), dtype=complex)
    jones[0] = (1, 0)
    for i, (axis, phase) in enumerate(zip(axes, np.expm1(1j * delay))):
        # Extraordinary axis gets the excess phase; ordinary phase is common.
        jones[i + 1] = jones[i] + phase * np.dot(axis, jones[i]) * axis
    jones.setflags(write=False)
    return jones


def transmittance(v, voltage):
    field = lcd_layers(float(voltage), v["w"], v["thickness"])[-1]
    component = 0 if v["analyzer"] else 1  # crossed polarizer transmits y
    return float(np.clip(abs(field[component])**2, 0, 1))


def pixel_voltages(v, state):
    mode = int(v["pattern"])
    if not mode:
        return np.array([[v["voltage"]]], dtype=float)
    row, column = np.indices((4, 4))
    if mode == 1:
        powered = (row + column) % 2 == 0
    else:
        powered = (column == 0) | (row == 0)
    drives = np.where(powered, 5., 0.)
    for (pattern, y, x), voltage in state.get("edits", {}).items():
        if pattern == mode:
            drives[y, x] = voltage
    return drives


def address(v):
    return (int(v["row"]), int(v["column"])) if v["pattern"] else (0, 0)


def lcd_camera(v, drives):
    """Linear simulated camera samples, including the opaque electrode border."""
    powers = np.empty_like(drives)
    for voltage in np.unique(drives):
        powers[drives == voltage] = transmittance(v, voltage)
    tile = np.ones((PITCH, PITCH))
    tile[[0, -1], :] = tile[:, [0, -1]] = 0
    image = np.kron(powers, tile)
    coords = (np.arange(image.shape[0]) + .5) / PITCH - .5
    camera = panel(image, "液晶像素相机", coords, coords, "列", "行")
    camera.equal = True
    if v["pattern"]:
        row, col = address(v)
        camera.pick_x, camera.pick_y = "column", "row"
        camera.paths = [(col + np.array([-.47, .47, .47, -.47, -.47]),
                         row + np.array([-.47, -.47, .47, .47, -.47]), "section")]
    return camera


def _sensor_read(image, at):
    row, col = at
    return float(np.mean(image[row * PITCH + 8:row * PITCH + 16,
                               col * PITCH + 8:col * PITCH + 16]))


def _configuration(v, analyzer=None):
    return (v["w"], v["thickness"], int(v["analyzer"] if analyzer is None else analyzer))


def _lcd_action(action_id, v, state):
    mode, at = int(v["pattern"]), address(v)
    if action_id == "write":
        if not mode:
            return state | {"message": "切换到 4×4 图案后，可向选中的电极写入电压。"}
        edits = state.get("edits", {}) | {(mode, *at): float(v["voltage"])}
        return state | {"edits": edits, "message": f"已向第 {at[1]} 列、第 {at[0]} 行写入 {v['voltage']:.2f} V。"}
    drives = pixel_voltages(v, state)
    config = _configuration(v)
    if action_id == "sweep":
        values = []
        for voltage in SWEEP:
            drives[at] = voltage
            values.append(_sensor_read(lcd_camera(v, drives).data, at))
        scans = state.get("scans", {}) | {config: tuple(values)}
        return state | {"scans": scans, "message": "已从同一像素采集 25 帧，扫描后恢复原驱动。"}
    if action_id == "record":
        value = _sensor_read(lcd_camera(v, drives).data, at)
        singles = state.get("singles", {}) | {config: (float(drives[at]), value)}
        return state | {"singles": singles, "message": "已记录选中像素中央 8×8 个相机采样点的平均亮度。"}
    return state


def _microscopy(voltage, depth, fields):
    index = round(depth * LAYERS / 100)
    azimuth, tilt = director(FACES, voltage)
    z = FACES * 100
    profile = panel(np.zeros((2, 2)), "分子指向随深度", z, [0, 95], "深度 %", "角度 °", "vector")
    profile.pick_x = "depth"
    profile.paths = [(z, np.rad2deg(azimuth), "line"), (z, np.rad2deg(tilt), "trajectory"),
                     ([z[index], z[index]], [0, 95], "section")]
    ellipse = panel(np.zeros((2, 2)), "选层横截面", [-1.08, 1.08], [-1.08, 1.08], "Eₓ", "Eᵧ", "vector")
    ellipse.equal = True
    xy = np.real(fields[index, :, None] * np.exp(-1j * np.linspace(0, 2*np.pi, 121)))
    axis = np.array([np.cos(azimuth[index]), np.sin(azimuth[index])]) * np.cos(tilt[index])
    ellipse.paths = [(xy[0], xy[1], "trajectory"), (*np.outer(axis, [-1, 1]), "section")]
    return profile, ellipse, index, tilt[index]


def lcdpixel(v):
    state = v.get("_state") or {}
    at = address(v)
    drives = pixel_voltages(v, state)
    voltage = drives[at]
    camera = lcd_camera(v, drives)
    power = _sensor_read(camera.data, at)
    fields = lcd_layers(voltage, v["w"], v["thickness"])
    profile, ellipse, index, tilt = _microscopy(voltage, v["depth"], fields)
    config = _configuration(v)
    scan = state.get("scans", {}).get(config)
    if scan is None:
        curves = [("分层模型", [transmittance(v, u) for u in SWEEP])]
    else:
        curves = [("本方向实测", scan)]
    opposite = state.get("scans", {}).get(_configuration(v, 1 - int(v["analyzer"])))
    if opposite is not None:
        curves.append(("另一方向实测", opposite))
    trace = Trace(SWEEP, curves, "亮度与像素电压", "像素电压 / V", "I / I₀", voltage,
                  "voltage" if not v["pattern"] else None)
    recorded = state.get("singles", {}).get(config)
    readings = [("选中像素电压", f"{voltage:.2f} V"), ("相机亮度 I/I₀", f"{power:.4f}"),
                ("取样层 / 分子倾角", f"{index}/{LAYERS} · {np.rad2deg(tilt):.1f}°"),
                ("本方向扫描", "未采集" if scan is None else "25 帧")]
    if recorded is not None:
        trace.marks = [("记", recorded[0])]
        readings.append(("单点记录 U / I", f"{recorded[0]:.2f} V / {recorded[1]:.4f}"))
    hint = state.get("message", "点选深度图查看各层，采集电压扫描可记录亮度曲线。")
    return Result([camera, profile, ellipse], trace, readings,
                  f"{hint} 深度图直线为方位角，粗线为倾角。截面实线为偏振椭圆，点划线为分子轴投影。")


EXPERIMENTS = (
    Experiment("rotation", "旋光量糖与法拉第效应", "教材 §10.3 · 第八章课件第 150–155 页",
               "用空白与标准液校准检偏刻度，反推未知糖液浓度。装上回程镜比较天然旋光与磁致旋光。",
               "糖液和磁光玻璃单程都旋转 30°。原路返回后哪一个需要再转动检偏器？",
               "α糖 = [α]ℓc，α磁 = VBL，I/I₀ = cos²(θ − α)",
               "589 nm、20 ℃。实验室横轴 x、纵轴 y 固定，返回光路按展开坐标读数。I₀ 为当前通道检偏前的峰值。",
               (choice("sample", "放入样品", SAMPLES, 0),
                Knob("analyzer", "检偏器刻度", "°", 0, 180, .1, 70),
                choice("mirror", "回程镜", ("移开 · 单程", "装上 · 往返")),
                Knob("length", "样品有效长度", "dm", .5, 2.5, .05, 2.),
                Knob("concentration", "配制液浓度", "g/100 mL", 0, 28, .05, 15.),
                Knob("field", "轴向磁场 B", "T", -.65, .65, .01, .5)), rotation),
    Experiment("lcdpixel", "扭曲向列液晶像素", "教材 §10.3 · 第八章课件第 156–158 页",
               "逐层查看 90° 扭曲液晶，给像素加电并采集亮度曲线，再旋转检偏器使图案黑白反转。",
               "正交偏振片之间的液晶在零电压时为什么会亮？把分子竖起后，偏振怎样穿过各层？",
               "Eⱼ₊₁ = JⱼEⱼ，δⱼ = 2π(n_eff − nₒ)Δz/λ，I/I₀ = |aᵀE出|²",
               "单色法向入射，两偏振片理想，忽略反射。64 个无损薄层。电压到分子倾角采用表面锚定的经验近似。",
               (Knob("voltage", "像素驱动 / 写入电压", "V", 0, 6, .05, 0),
                choice("analyzer", "检偏器方向", ("90° · 与起偏器正交", "0° · 与起偏器平行")),
                Knob("depth", "显微取样深度", "%", 0, 100, 1, 50),
                choice("pattern", "像素阵列", ("单像素", "4×4 棋盘", "4×4 字母 L")),
                Knob("column", "寻址列（横向）", "", 0, 3, 1, 1),
                Knob("row", "寻址行（自下而上）", "", 0, 3, 1, 1),
                Knob("w", "背光波长", "nm", 450, 650, 1, 550),
                Knob("thickness", "液晶层厚度", "μm", 3, 9, .1, 5.3)), lcdpixel),
)

PRESETS = {
    "rotation": (("空白 · 校零", {}), ("标准糖液 · 单程 30°", {"sample": 1, "analyzer": 120}),
                 ("盲样 A · 测浓度", {"sample": 2}), ("糖液 · 回程抵消", {"sample": 1, "mirror": 1}),
                 ("磁光玻璃 · 单程 30°", {"sample": FARADAY, "analyzer": 120}),
                 ("磁光玻璃 · 往返 60°", {"sample": FARADAY, "mirror": 1, "analyzer": 150}),
                 ("磁场反向", {"sample": FARADAY, "field": -.5, "mirror": 1, "analyzer": 30})),
    "lcdpixel": (("零压 · 正交明态", {}), ("升压 · 正交暗态", {"voltage": 5}),
                 ("阈值以上的灰阶", {"voltage": 1.7}), ("棋盘电极图案", {"pattern": 1}),
                 ("平行偏振片 · 反白字母", {"pattern": 2, "analyzer": 1})),
}
SCAN_KEYS = {"rotation": "analyzer", "lcdpixel": "voltage"}
ENABLED = {
    "rotation": lambda v: {"field": v["sample"] == FARADAY, "concentration": v["sample"] == 4},
    "lcdpixel": lambda v: {"row": bool(v["pattern"]), "column": bool(v["pattern"])},
}
ACTIONS = {
    "rotation": (("记录当前消光刻度", "null"),),
    "lcdpixel": (("采集 0–6 V 亮度曲线", "sweep"), ("记录当前亮度", "record"), ("写入选中像素", "write")),
}
RESET_KEYS = {"rotation": ("length",), "lcdpixel": ()}


def act(key, action_id, v, state):
    state = state or {}
    if key == "rotation" and action_id == "null":
        return _record_null(v, state)
    if key == "lcdpixel":
        return _lcd_action(action_id, v, state)
    return state
