"""Lessons and guided settings for real dispersion and spectroscopy models."""

LESSONS = {
    "prism_sellmeier": ("不同波长在玻璃中的折射率不同，棱镜因此把白光展开。", "短波折射率较高，出射光偏向更大；阿贝数衡量可见光色散。", ((r"n^2(\lambda)=1+\sum_{k=1}^3\frac{B_k\lambda^2}{\lambda^2-C_k}", "波长以微米代入 Schott Sellmeier 系数。"), (r"V_d=\frac{n_d-1}{n_F-n_C}", "F、d、C 对应蓝、黄、红 Fraunhofer 谱线。")), "较高阿贝数表示单位折射能力下的色散较弱。"),
    "achromatic_doublet": ("冕牌和火石玻璃搭配，使两条指定谱线重新聚焦。", "正负光焦度的色散抵消后，剩余差异成为二级光谱。", ((r"\phi_1+\phi_2=1/f_d", "d 线总光焦度决定目标焦距。"), (r"\phi_1/V_1+\phi_2/V_2=0", "一阶色差相消仍留下非零的二级光谱。")), "消色差不是无色差，比较双胶合与单片的焦移幅度。"),
    "fts_spectrometer": ("移动 Michelson 反射镜，记录干涉图并以傅里叶变换恢复光谱。", "更大的最大光程差带来更细波数分辨率，窗函数抑制旁瓣但展宽主瓣。", ((r"I(\Delta)=\int S(\tilde\nu)[1+\cos(2\pi\tilde\nu\Delta)]d\tilde\nu", "干涉条纹编码不同波数分量。"), (r"\Delta\tilde\nu\approx(2L_{\max})^{-1}", "有限扫描长度限定谱线分辨能力。")), "提高光程差有助分开钠双线，窗函数则在旁瓣和分辨率之间权衡。"),
    "voigt_broadening": ("热运动与碰撞共同塑造原子谱线的峰形和远翼。", "Maxwell 速度分布给出高斯 Doppler 核心，碰撞和辐射寿命产生洛伦兹翼。", ((r"\sigma_G=\frac{\nu_0}{c}\sqrt{\frac{k_BT}{M m_u}}", "温度升高或质量降低会增大 Doppler 宽度。"), (r"V(\Delta\nu)=\mathrm{voigt\_profile}(\Delta\nu,\sigma_G,\gamma_L)", "Faddeeva 函数给出面积归一的精确 Voigt 线型。")), "升压扩宽洛伦兹翼，升温扩宽高斯核心。"),
}

HINTS = {
    ("prism_sellmeier", "glass"): "更换玻璃会改变色散强弱并重新分开光谱颜色。",
    ("prism_sellmeier", "apex"): "增大棱镜顶角会使光线偏向增大并拉开彩色光束。",
    ("prism_sellmeier", "inc"): "调整入射角会改变棱镜偏向并可接近最小偏向位置。",
    ("prism_sellmeier", "w"): "改变读取波长可以比较同块玻璃对各色光的折射。",
    ("achromatic_doublet", "mode"): "切换镜组能够直接比较消色差与单片透镜焦移。",
    ("achromatic_doublet", "f_target"): "增大目标焦距会降低组合光焦度并缩小色焦位移。",
    ("achromatic_doublet", "ap"): "增大半口径会让同一纵向焦差形成更宽的色斑。",
    ("achromatic_doublet", "w"): "移动读取波长可观察焦点相对设计波长如何漂移。",
    ("fts_spectrometer", "source"): "切换光源可以观察离散谱线或连续谱的干涉恢复。",
    ("fts_spectrometer", "opd_max"): "增大最大光程差会提升分辨能力并帮助分开钠双线。",
    ("fts_spectrometer", "apod"): "选择平滑窗可以压低旁瓣但会让谱线主瓣变宽。",
    ("fts_spectrometer", "w_zoom"): "移动谱心能够平移连续光源中心并改变观察波段。",
    ("voigt_broadening", "temp"): "升高温度会加快原子热运动并拓宽高斯核心。",
    ("voigt_broadening", "pressure"): "升高缓冲气压会增强碰撞展宽并抬高洛伦兹谱翼。",
    ("voigt_broadening", "mass"): "增大原子质量会减慢热速度并收窄多普勒谱线。",
    ("voigt_broadening", "detune"): "移动频率游标可读取峰心附近或远离峰心的线型强度。",
}

PRESETS = {
    "prism_sellmeier": (("BK7 最小偏向附近", {"glass": 0, "apex": 60, "inc": 49}), ("重火石强色散", {"glass": 1, "apex": 60, "inc": 49})),
    "achromatic_doublet": (("双胶合消色差", {"mode": 0}), ("BK7 单片色差", {"mode": 1}), ("SF11 单片色差", {"mode": 2})),
    "fts_spectrometer": (("钠双线高分辨", {"source": 0, "opd_max": 1.2, "apod": 1}), ("短光程合并", {"source": 0, "opd_max": .2, "apod": 0}), ("汞线谱", {"source": 1, "opd_max": .8})),
    "voigt_broadening": (("低压多普勒主导", {"temp": 600, "pressure": .1}), ("高压碰撞主导", {"temp": 600, "pressure": 120}), ("高温轻原子", {"temp": 1800, "mass": 4})),
}

SCAN_KEYS = {"prism_sellmeier": "inc", "achromatic_doublet": "w", "fts_spectrometer": "opd_max", "voigt_broadening": "pressure"}

COVERAGE = {
    "prism_sellmeier": ("使用专用实验", None, "Sellmeier 色散、棱镜偏向和 Fraunhofer 阿贝数由独立材料模型计算。"),
    "achromatic_doublet": ("使用专用实验", None, "薄透镜组合的精确光焦度条件与二级光谱由专用模型计算。"),
    "fts_spectrometer": ("使用专用实验", None, "有限光程 Michelson 干涉图、窗函数和傅里叶光谱由专用模型计算。"),
    "voigt_broadening": ("使用专用实验", None, "热 Doppler 与压力碰撞合成的 Voigt 线型由 Faddeeva 实现计算。"),
}
