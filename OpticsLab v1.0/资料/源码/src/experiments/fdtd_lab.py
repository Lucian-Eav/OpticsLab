"""One-dimensional Maxwell experiment. Lengths are in μm, times in fs.

The staggered fields are E_y and Z0 H_z. The auxiliary polarization is
P_y/ε0, so D_y/ε0 = ε∞ E_y + P_y/ε0. All stored observations are sampled
from the time-domain solution, including the incident-field reference.
"""

from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from ..model import Experiment, Knob, Result, Trace, choice, panel


C = 0.299792458
DX = 0.01
COURANT = 0.90
DT = COURANT * DX / C
X = np.arange(1201) * DX
TIMES = np.arange(401) * 0.25
OMEGA_0 = 2 * np.pi * C / 0.600
DELTA_EPS = 0.45
GAMMA = 0.10 * OMEGA_0


@dataclass(frozen=True)
class FieldMovie:
    electric: np.ndarray
    magnetic: np.ndarray  # Scaled by Z0 and centred on electric nodes/times.
    plot_limit: float


def _source(times, wavelength_nm, kind):
    period = wavelength_nm * 0.001 / C
    if kind == 2:
        # A smooth three-cycle turn-on suppresses the initial broadband flash.
        envelope = np.sin(0.5 * np.pi * np.clip(times / (3 * period), 0, 1)) ** 2
        return envelope * np.sin(2 * np.pi * times / period)
    width = (0.9 if kind == 0 else 2.1) * period  # rms width of the field envelope
    centered = times - 4.5 * width
    return np.exp(-0.5 * (centered / width) ** 2) * np.cos(2 * np.pi * centered / period)


def _cell(position):
    return int(round(position / DX))


@lru_cache(maxsize=5)
def _run(wavelength, source, source_x, layers, layer_x, material, d1, n1, d2, n2):
    epsilon = np.ones(X.size)
    first = slice(_cell(layer_x), _cell(layer_x + d1))
    if layers:
        epsilon[first] = n1**2
    if layers == 2:
        epsilon[first.stop:_cell(layer_x + d1 + d2)] = n2**2
    e = np.zeros(X.size)
    h = np.zeros(X.size - 1)
    electric = np.empty((TIMES.size, X.size), dtype=np.float32)
    magnetic = np.empty_like(electric)
    electric_update = COURANT / epsilon[1:-1]
    dispersive = layers > 0 and material == 1
    if dispersive:
        polarization = np.zeros(first.stop - first.start)
        current = np.zeros_like(polarization)
        damping = 1 + GAMMA * DT / 2
        decay = (1 - GAMMA * DT / 2) / damping
        drive = DT * OMEGA_0**2 / damping

    # First-order outgoing (Mur) boundaries in the exterior vacuum.
    mur = (COURANT - 1) / (COURANT + 1)
    sample_steps = np.floor(TIMES / DT).astype(int)
    sample_fraction = TIMES / DT - sample_steps
    steps = sample_steps[-1] + 1
    source_cell = _cell(source_x)
    # A soft current sheet radiates both ways and transmits returning fields.
    injection = 2 * COURANT * _source((np.arange(steps) + 0.5) * DT, wavelength, source)
    frame = 0
    for step in range(steps):
        sample = frame < len(TIMES) and step == sample_steps[frame]
        if sample:
            old_e = e.copy()
        left, next_left, next_right, right = e[0], e[1], e[-2], e[-1]
        h -= COURANT * np.diff(e)
        if dispersive:
            # J at n+1/2 and P at n+1, both driven by E at n.
            current *= decay
            current += drive * (DELTA_EPS * e[first] - polarization)
            polarization += DT * current
        e[1:-1] -= electric_update * np.diff(h)
        if dispersive:
            e[first] -= (DT / n1**2) * current
        e[source_cell] += injection[step]
        e[0] = next_left + mur * (e[1] - left)
        e[-1] = next_right + mur * (e[-2] - right)

        if sample:
            # Interpolate staggered E/H to the same displayed time and space.
            alpha = sample_fraction[frame]
            electric[frame] = (1 - alpha) * old_e + alpha * e
            half_cells = h - (alpha - 0.5) * COURANT * np.diff(old_e if alpha < 0.5 else e)
            magnetic[frame, 1:-1] = 0.5 * (half_cells[:-1] + half_cells[1:])
            magnetic[frame, 0], magnetic[frame, -1] = half_cells[0], half_cells[-1]
            frame += 1

    limit = max(1.0, float(np.max(np.abs(electric))), float(np.max(np.abs(magnetic))))
    return FieldMovie(electric, magnetic, 1.08 * limit)


def _physical(v):
    # Inactive controls and observation settings never invalidate a field movie.
    layers = int(v["layers"])
    return _run(
        v["w"], int(v["source"]), v["source_x"], layers, v["layer_x"] if layers else 0,
        int(v["material"]) if layers else 0,
        v["d1"] if layers else 0, v["n1"] if layers else 1,
        v["d2"] if layers == 2 else 0, v["n2"] if layers == 2 else 1,
    )


def _ratios(v, incident_a, incident_b, reflected, transmitted):
    if int(v["source"]) == 2:
        # Fit complex carrier amplitudes over the last eight optical periods.
        omega = 2 * np.pi * C / (v["w"] * 0.001)
        use = TIMES >= TIMES[-1] - 8 * (2 * np.pi / omega)
        basis = np.stack((np.cos(omega * TIMES[use]), np.sin(omega * TIMES[use])), axis=1)
        signals = np.column_stack((incident_a[use], incident_b[use], reflected[use], transmitted[use]))
        amplitudes = np.linalg.lstsq(basis, signals, rcond=None)[0]
        powers = np.sum(amplitudes**2, axis=0)
    else:
        # Both ports are vacuum; relative fluence is the ratio of ∫E²dt.
        powers = [np.dot(y.astype(float), y) for y in (incident_a, incident_b, reflected, transmitted)]
    return powers[2] / powers[0], powers[3] / powers[1]


def fdtd(v):
    movie = _physical(v)
    vacuum = _physical(dict(v, layers=0))
    a, b = _cell(v["probe_a"]), _cell(v["probe_b"])
    frame = int(np.clip(round(v["time"] / 0.25), 0, TIMES.size - 1))
    t = TIMES[frame]
    at_a, at_b = movie.electric[:, a], movie.electric[:, b]
    incident_a, incident_b = vacuum.electric[:, a], vacuum.electric[:, b]
    reflected = at_a - incident_a
    reflectance, transmittance = _ratios(v, incident_a, incident_b, reflected, at_b)

    extent = (-movie.plot_limit, movie.plot_limit)
    snapshot = panel(
        np.asarray([movie.electric[frame], movie.magnetic[frame]]),
        f"E 与 Z₀H 快照 · {t:g} fs", X, extent, "x / μm", "相对场", "vector",
    )
    snapshot.paths = [(X, movie.electric[frame], "trajectory"), (X, movie.magnetic[frame], "vector")]
    spacetime = panel(
        movie.electric[:, ::2], "电场 E(x,t) 时空图", X, TIMES, "x / μm", "t / fs", "signed"
    )
    edges = [] if not v["layers"] else [v["layer_x"], v["layer_x"] + v["d1"]]
    if v["layers"] == 2:
        edges.append(edges[-1] + v["d2"])
    spacetime.paths = [([edge, edge], [0, TIMES[-1]], "line") for edge in edges]
    spacetime.paths.append(([X[0], X[-1]], [t, t], "section"))
    window = "末 8 周期" if v["source"] == 2 else "全时窗"
    return Result(
        [snapshot, spacetime],
        Trace(TIMES, [("A 总场", at_a), ("B 总场", at_b), ("A 反射", reflected)],
              "真空区探针时序", "时间 / fs", "归一化 E", t),
        [(f"{t:g} fs · E(A) / E(B)", f"{at_a[frame]:+.2f} / {at_b[frame]:+.2f}"),
         (f"反射率 R · {window}", f"{100 * reflectance:.2f}%"),
         (f"透射率 T · {window}", f"{100 * transmittance:.2f}%")],
        "快照实线 E、虚线 Z₀H。时空图白正黑负，竖线为界面，横线为快照时刻。",
    )


EXPERIMENTS = (
    Experiment(
        "fdtd", "一维 Maxwell 时域工作台", "数值实验 · Yee 交错网格",
        "用波包或连续光照射可调单层、双层介质，移动探针并回放电场与磁场。",
        "先在真空里比较两个探针的到达时刻，再插入介质。第一束回波何时回到 A？",
        "∂ₜB = −∂ₓE，∂ₜD = −∂ₓH；P″ + γP′ + ω₀²P = ε₀Δεω₀²E",
        "一维正入射，μᵣ=1，真空外区与 Mur 吸收边界。Δx=10 nm，cΔt/Δx=0.90。"
        "第一层可选洛伦兹介质：ε∞=n₁²，λ₀=600 nm，Δε=0.45，γ/ω₀=0.10；第二层透明。",
        (
            choice("source", "光源", ("高斯波包", "窄带波包", "连续正弦")),
            Knob("w", "真空波长 λ", "nm", 450, 800, 5, 600),
            Knob("source_x", "光源位置", "μm", 0.40, 1.50, 0.05, 1.25),
            choice("layers", "样品结构", ("真空", "单层", "双层"), 1),
            Knob("layer_x", "第一层左边界", "μm", 4.25, 5.50, 0.05, 5.00),
            choice("material", "第一层材料", ("透明介质", "洛伦兹色散")),
            Knob("d1", "第一层厚度 d₁", "μm", 0.10, 2.0, 0.05, 1.20),
            Knob("n1", "第一层背景折射率 n₁", "", 1, 2.5, 0.05, 1.50),
            Knob("d2", "第二层厚度 d₂", "μm", 0.10, 2.0, 0.05, 0.80),
            Knob("n2", "第二层折射率 n₂", "", 1, 2.5, 0.05, 2.00),
            Knob("probe_a", "探针 A 位置", "μm", 1.75, 4.00, 0.05, 3.00),
            Knob("probe_b", "探针 B 位置", "μm", 9.75, 11.5, 0.05, 10.00),
            Knob("time", "快照时刻", "fs", 0, 100, 0.25, 28),
        ), fdtd,
    ),
)
