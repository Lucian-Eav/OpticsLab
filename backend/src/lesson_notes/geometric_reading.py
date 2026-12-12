"""Reading cards, knob help and guided comparisons for geometric optics."""


def card(lead, mechanism, formula, meaning, takeaway):
    return lead, mechanism, ((formula, meaning),), takeaway


LESSONS = {
    "snell_depth": card(
        "斜看水底，虚像还在正上方吗？",
        "相邻折射线反向延长后相交于焦散，不同入射角对应不同视深。",
        r"h_v=h\frac{n_2\cos^3 t}{n_1\cos^3 i}",
        "正入射极限还原近轴视深。",
        "跨过临界角后，没有透射虚像。",
    ),
    "fermat_path": card(
        "让折点沿界面滑动。",
        "两段几何距离分别乘介质折射率；反射模式两段都在上层。",
        r"\partial_x L=n_1\sin i-n_2\sin t",
        "导数过零处是本例的严格极小点。",
        "比较试探路径与驻值路径的残差。",
    ),
    "thin_lens": card(
        "把物体移入焦距以内。",
        "孔径内的光线经过薄镜后改变倾角，发散束的反向延长线确定虚像。",
        r"(s-f)(s^{\prime}-f)=f^2",
        "物距自透镜向物方为正，实像距为正。",
        "焦点上出射光平行，不存在有限像高。",
    ),
    "thick_lens": card(
        "有效焦距从哪里起算？",
        "在约化角坐标中按传播顺序相乘两次折射与一次平移矩阵。",
        r"f=-1/C,\quad BFL=-A/C",
        "有效焦距从后主面起算，后截距从后顶点起算。",
        "改变厚度，两种焦距之差直接反映主面移动。",
    ),
    "mirror_caustic": card(
        "展开反射束，看看密集亮边。",
        "不同截高的球面法线不平行，精确反射线族的包络形成焦散。",
        r"\mathbf{u}_r=\mathbf{u}-2(\mathbf{u}\cdot\mathbf{n})\mathbf{n}",
        "近轴尖点在半曲率半径处。",
        "边缘交点并不等于近轴焦点。",
    ),
    "spherical_aberration": card(
        "同一片平凸镜，翻面后焦斑还一样吗？",
        "追迹两次精确折射，以圆环面积为权重寻找均方根最小的截面。",
        r"\sigma^2(z)=\langle (b+mz)^2\rangle_A",
        "b、m 来自每条出射线，纵向交轴距离与横向误差是不同测量。",
        "平面迎光时令后表面 k=−n²，检查轴上球差。",
    ),
    "coma_astigmatism": card(
        "前后移动接收屏，比较两个方向的斑宽。",
        "偏轴圆瞳通过球面镜片后，各条空间光线的斜率不同。",
        r"z_T=-\mathrm{Cov}(x,m_x)/\mathrm{Var}(m_x)",
        "以参考像面为原点；弧矢方向将 x 换成 y。",
        "两个最窄截面分离是像散；不对称拖尾提示彗差。",
    ),
    "field_distortion": card(
        "直网格为什么变弯？",
        "主光线必须通过光阑中心；真实像高相对理想直线投影的偏差就是畸变。",
        r"D=100\left(\frac{y}{f\tan\theta}-1\right)",
        "D 以百分数表示；场曲描述像面深度，而不是横向坐标。",
        "比较前置与后置光阑，并区分场曲和畸变。",
    ),
    "stops_pupils": card(
        "从物方望去，哪一个开口最小？",
        "入瞳是孔径光阑的物方像；斜束使两个圆形通光区错开。",
        r"E(\theta)/E(0)=V(\theta)\cos^4\theta",
        "V 为重叠圆面积除以轴上有效面积。",
        "轴上通过率为一，并不保证边缘视场无遮拦。",
    ),
    "grin_mirage": card(
        "没有界面，光也能转弯。",
        "连续折射率梯度使轨迹向高折射率一侧弯曲，按四阶 RK 方法沿程推进。",
        r"y^{\prime\prime}=(1+y^{\prime 2})\partial_y\ln n",
        "双曲正割型介质中，sinh(gy) 按空间周期 2π/g 振荡。",
        "热地与冷海模式的梯度方向相反。",
    ),
    "tir_prisms": card(
        "转动棱镜，是光束转动还是像转动？",
        "依次求与有限棱边的交点；道威棱镜滚转改变横向反射轴。五角棱镜依靠两镀膜面。",
        r"J(\theta)=R(\theta)\,\mathrm{diag}(1,-1)\,R(-\theta)",
        "道威棱镜与零位相比的像转角为两倍滚转角。",
        "恒定偏向要求光束走完设计面序，有限口径和临界角不可忽略。",
    ),
}

_HELP = {
    "snell_depth": dict(
        n1="增大水侧折射率可降低临界角。",
        n2="两侧折射率相同时界面不偏折。",
        angle="从界面法线量起；越过临界角观察透射消失。",
        depth="增大真实深度同比例拉长视深。",
    ),
    "fermat_path": dict(
        n1="提高第一段长度的光程代价。",
        n2="仅折射模式下影响第二段光程。",
        x_hit="拖动试探折点，寻找光程曲线最低点。",
        xB="横移固定终点，驻点随之移动。",
        mode="反射时两段均在同一介质中。",
    ),
    "thin_lens": dict(
        mode="切换透镜的光焦度符号，比较会聚与发散时的像距。",
        f_abs="焦距越长，折光能力越弱。",
        s="从镜前移动物体，跨过焦点比较虚实像。",
        h="改变像高，不改变共轭距离。",
        ap="限制可以到达透镜的光线。",
    ),
    "thick_lens": dict(
        r1="减小半径使前表面更弯，观察有效焦距的变化。",
        r2_abs="改变后表面弯曲程度，其朝向由所选镜型决定。",
        shape="选择后表面的符号或将其设为平面。",
        d="改变两个折射面的轴向间距。",
        n="折射率控制每个表面的光焦度。",
    ),
    "mirror_caustic": dict(
        R="增大半径会使近轴焦点远离镜面。",
        ap="扩大反射束以显现边缘球差。",
        angle="倾斜平行入射束，观察焦散偏转。",
        rays="仅改变图示采样，不改变物理孔径。",
    ),
    "spherical_aberration": dict(
        n="保持近轴焦距不变，重新求所需的曲率。",
        f="改变目标焦距与相对孔径。",
        ap="开放边缘瞳区，比较高阶像差。",
        conic="改变非球面高阶形状而保持顶点曲率。",
        orient="翻转平凸镜或对称分配两面光焦度。",
    ),
    "coma_astigmatism": dict(
        field="偏离光轴会打破两个方向的对称性。",
        ap="增大入瞳半径，观察轴外点列的彗尾如何延伸。",
        defocus="扫过子午和弧矢最佳截面。",
        n="保持焦距并改变镜面的折光分配。",
    ),
    "field_distortion": dict(
        stop_z="移动光阑，改变经过其中心的主光线。",
        f="设定理想投影的像高尺度。",
        n="改变折射及参考场曲半径。",
        max_field="增大网格覆盖的最大视场。",
    ),
    "stops_pupils": dict(
        stop_z="跨过透镜时，成瞳元件随之改变。",
        stop_r="扩大光阑后，镜框可能成为限制。",
        lens_r="缩小镜框通光半径，观察边缘光线是否被遮挡。",
        field="增大视场，观察两个通光圆的重叠。",
    ),
    "grin_mirage": dict(
        mode="选择轴对称梯度或不同方向的大气分层。",
        grad="增强梯度可缩短棒透镜节距或增强大气弯曲。",
        y0="改变中央入射线相对参考面的高度。",
        angle="改变入射倾角，比较光线轨迹的起始斜率。",
    ),
    "tir_prisms": dict(
        prism="比较一次与两次反射的棱镜。",
        rot="道威模式绕光轴转动；其他模式改变入射角。",
        n="提高折射率会降低临界角。",
        offset="让光束偏离中心，可能碰到不同棱面。",
    ),
}
HINTS = {
    (key, knob): hint for key, group in _HELP.items() for knob, hint in group.items()
}
PRESETS = {
    "snell_depth": (("正视水底", {"angle": 0}), ("越过临界角", {"angle": 55})),
    "fermat_path": (
        ("折射驻点", {"mode": 0, "x_hit": 35}),
        ("镜面对称", {"mode": 1, "x_hit": 10}),
    ),
    "thin_lens": (
        ("二倍焦距", {"s": 160}),
        ("放大虚像", {"s": 50}),
        ("平行出射", {"s": 80}),
    ),
    "thick_lens": (("薄片极限", {"d": 2}), ("厚双凸镜", {"d": 60})),
    "mirror_caustic": (("近轴细束", {"ap": 10}), ("球面焦散", {"ap": 78})),
    "spherical_aberration": (
        ("平面迎光", {"orient": 1}),
        ("球差校正", {"orient": 1, "n": 1.5, "conic": -2.25}),
        ("凸面迎光", {"orient": 0}),
    ),
    "coma_astigmatism": (
        ("轴上圆斑", {"field": 0}),
        ("子午窄斑", {"field": 12, "defocus": -10}),
    ),
    "field_distortion": (("前置光阑", {"stop_z": -30}), ("后置光阑", {"stop_z": 35})),
    "stops_pupils": (
        ("轴上通光", {"field": 0}),
        ("边缘渐晕", {"field": 24, "stop_z": 155}),
    ),
    "grin_mirage": (
        ("完整节距", {"mode": 0}),
        ("贴地折返", {"mode": 1, "angle": -0.6, "y0": -8}),
        ("冷海逆温", {"mode": 2, "angle": 0.4}),
    ),
    "tir_prisms": (
        ("滚转倍角", {"prism": 0, "rot": 30}),
        ("恒偏向", {"prism": 1, "rot": 0}),
        ("平行折返", {"prism": 2, "rot": 0}),
    ),
}
SCAN_KEYS = dict(
    snell_depth="angle",
    fermat_path="x_hit",
    thin_lens="s",
    thick_lens="d",
    mirror_caustic="ap",
    spherical_aberration="conic",
    coma_astigmatism="defocus",
    field_distortion="stop_z",
    stops_pupils="stop_z",
    grin_mirage="y0",
    tir_prisms="rot",
)
# Match space_recipes without importing its registry during lesson discovery.
DEDICATED = "使用专用实验"
COVERAGE = {key: (DEDICATED, None, lesson[1]) for key, lesson in LESSONS.items()}
