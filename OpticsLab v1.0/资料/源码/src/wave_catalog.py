"""Chapter navigation and reproducible starting conditions."""

WAVE_GROUPS = (
    ("波的传播", ("wave", "beats", "standing", "sphere")),
    ("介质响应", ("material", "oscillator", "rayleigh", "dipole")),
    ("数值实验", ("pulse", "fdtd")),
)

WAVE_PRESETS = {
    "beats": (("双频光拍", {}), ("追踪高斯波包", {"mode": 1, "view": 0}),
              ("在两个探针上比较强度", {"mode": 1, "view": 2}),
              ("慢探头下的光拍", {"view": 2, "response": 20})),
    "pulse": (("测飞行时间 · 10 μm", {}), ("透明材料中的脉冲展宽", {"medium": 1, "gvd": 8}),
              ("负啁啾补偿 · 在出口压缩", {"medium": 1, "gvd": 8, "chirp": -80}),
              ("吸收介质的透射谱", {"medium": 2, "view": 1})),
    "fdtd": (("真空参考", {"layers": 0}), ("单层介质回波", {}),
             ("双层介质", {"layers": 2}), ("共振吸收", {"material": 1})),
    "standing": (("等幅驻波", {}), ("单向行波", {"ratio": 0}),
                 ("反向波更强", {"ratio": 1.5})),
    "sphere": (("半径加倍", {"r1": 1, "r2": 2}), ("同半径校验", {"r1": 1.5, "r2": 1.5})),
    "oscillator": (("低频驱动", {"freq": 0.5}), ("共振处的相位滞后", {"freq": 1}),
                   ("扫描折射与吸收谱", {"view": 1})),
    "dipole": (("沿偶极轴观测", {}), ("垂直偶极轴观测", {"axis": 90}),
               ("非偏振光侧向散射", {"mode": 1})),
}
