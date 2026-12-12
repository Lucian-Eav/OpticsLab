"""Searchable metadata for the original experiment registry, independent of Qt."""

from dataclasses import dataclass
from types import MappingProxyType


@dataclass(frozen=True)
class CatalogEntry:
    key: str
    domain: str
    sub_category: str
    phenomena: tuple[str, ...]
    aliases: tuple[str, ...]
    summary: str
    tags: tuple[str, ...] = ()
    archived: bool = False


SUBCATEGORIES = MappingProxyType({
    '几何光学': ('基本定律与成像', '经典像差', '光学系统与光阑'),
    '波动光学': ('光波与界面', '经典干涉', '经典衍射', '时域电磁波'),
    '高斯光束与激光': ('高斯光束与横模', '光学谐振腔', '激光动力学'),
    '傅里叶光学': ('空间频谱与衍射', '相干成像与传递函数', '计算全息与相衬'),
    '偏振光学': ('偏振态与表征', '界面与波片调控', '晶体光学与电光'),
    '光与物质相互作用': ('吸收与极化', '辐射与散射', '界面与非线性'),
    '色散与光谱': ('材料色散与脉冲', '多层膜与带隙', '高分辨光谱仪'),
    '光学仪器与系统': ('精密干涉计量', '导波与集成光子', '现代成像与传感'),
})
DOMAINS = tuple(SUBCATEGORIES)
RETIRED_KEYS = frozenset({'wave', 'sphere', 'plate', 'newton', 'abbe'})


PILOT_CATALOG = MappingProxyType({
    "double": CatalogEntry(
        "double", "波动光学", "经典干涉",
        ("条纹间距", "干涉条纹", "双缝干涉", "相干可见度", "条纹可见度"),
        ("杨氏双缝", "双缝"), "双缝干涉条纹与相干性测量",
    ),
    "wedge": CatalogEntry(
        "wedge", "光学仪器与系统", "精密干涉计量",
        ("环径测曲率", "曲率半径", "测丝径", "空气劈尖", "牛顿环测量"),
        ("牛顿环", "劈尖干涉"), "由环径和干涉条纹反演曲率半径",
    ),
    "fdtd": CatalogEntry(
        "fdtd", "波动光学", "时域电磁波",
        ("电磁脉冲反射", "时域脉冲", "Yee 网格", "一维麦克斯韦", "脉冲传播与反射"),
        ("FDTD", "时域有限差分"), "一维麦克斯韦方程的时域脉冲传播与反射",
    ),
})

PILOT_QUICK_TERMS = (("条纹间距", "double"), ("环径测曲率", "wedge"), ("电磁脉冲反射", "fdtd"))


# Rows: registry key, phenomenon, alternative name, observable, optional cross-domain tags.
_GROUPS = {
    '基本定律与成像': (
        ('pinhole', '几何模糊', '针孔成像', '比较孔径引起的几何模糊和衍射，寻找最小点像。', '波动光学', '光学仪器与系统'),
        ('snell_depth', '视深变化', '斯涅耳折射', '比较折射角、视深与临界角。'),
        ('fermat_path', '光程驻值', '费马原理', '移动试探折点，寻找最短光程。'),
        ('thin_lens', '共轭成像', '牛顿成像公式', '比较正负薄透镜的像距和放大率。'),
        ('thick_lens', '主面偏移', '厚透镜', '测量两主面位置与有效焦距。'),
        ('mirror_caustic', '反射焦散', '球面镜', '比较边缘光线和近轴光线的交轴位置。'),
    ),
    '经典像差': (
        ('spherical_aberration', '纵向球差', '非球面透镜', '改变圆锥常数，比较焦移和弥散斑。'),
        ('coma_astigmatism', '彗差与像散', '轴外点列图', '比较子午与弧矢焦面。'),
        ('field_distortion', '桶形与枕形畸变', '匹兹瓦尔场曲', '移动光阑，对比实际网格和理想网格。'),
    ),
    '光学系统与光阑': (
        ('stops_pupils', '渐晕', '入瞳与出瞳', '测量不同视场的有效通光比例。'),
        ('grin_mirage', '光线连续弯曲', '渐变折射率与蜃景', '沿传播路径读取射线高度和局部折射率。'),
        ('tir_prisms', '像旋转与回射', '全反射棱镜', '比较道威、五角与普罗棱镜的角响应。'),
    ),
    '高斯光束与横模': (
        ('gaussian_beam', '束腰与古依相移', '瑞利长度', '移动观察面，测量光斑半径与波前曲率。'),
        ('gaussian_lens', '束腰变换', '复光束参数', '比较出射束腰位置和几何像距。'),
        ('hermite_gauss', '横模节点', '厄米高斯模', '改变模阶，比较正交方向的暗节线。'),
        ('laguerre_gauss', '螺旋相位', '拉盖尔高斯模', '改变拓扑荷，观察环形光斑与叉形干涉纹。'),
        ('beam_m2', '远场发散', '光束质量因子', '由多站束宽测量拟合 M²。'),
    ),
    '激光动力学': (
        ('laser_rates', '弛豫振荡', '四能级速率方程', '比较泵浦阈值两侧的光子数和反转。'),
        ('qswitch_modelock', '脉冲压窄', '调Q与锁模', '对比储能释放与多纵模相干叠加的脉冲峰值。'),
    ),
    '光波与界面': (
        ('wave', '波前传播', '行波', '沿中心截线读取不同相位下的瞬时电场。'),
        ('beats', '包络延迟', '光拍', '比较两个探针的包络峰到达时间与载波相位。'),
        ('standing', '驻波节点', '反向波叠加', '改变反向波振幅，比较场极小值和净能流。'),
        ('sphere', '平方反比衰减', '点源辐射', '比较两个球面上的局部强度和积分功率。'),
        ('interface', '折射与反射', '菲涅耳界面', '对比 s、p 入射的反射率及临界角两侧的场。'),
        ('ftir', '倏逝衰减', '光学隧穿', '扫描棱镜间隙，比较近场振幅与透射功率。'),
        ('ghshift', '反射光斑侧移', 'Goos-Hänchen', '比较反射光束质心与几何光线参考位置。'),
    ),
    '经典干涉': (
        ('film', '薄膜减反射', '单层增透膜', '比较膜厚、反射谱和四分之一波厚。'),
        ('plate', '多束干涉', '平行平板', '逐束累加复振幅，与精确反射率对照。'),
        ('youngpol', '检偏恢复干涉', '偏振双缝', '改变两缝偏振和检偏轴，观察条纹可见度。', '偏振'),
        ('virtual', '虚源干涉', '洛埃镜', '比较双面镜、双棱镜和洛埃镜的虚源间距与交叠区。'),
        ('localization', '条纹离焦', '定域干涉', '移动观察面，比较定域面内外的可见度。'),
        ('newton', '中心明暗变化', '等厚圆环', '调整透镜与平板间隙，观察中心强度与暗环。'),
        ('michelson', '移镜干涉', '迈克耳孙', '移动或倾斜反射镜，比较往返光程和干涉周期。'),
    ),
    '经典衍射': (
        ('fresnel', '近远场衍射', '菲涅尔单缝', '改变屏距，比较单缝强度剖面和菲涅尔数。'),
        ('babinet', '泊松亮斑', '互补屏', '比较圆盘与互补孔的轴上强度，由暗纹估计宽度。'),
        ('zones', '波带聚焦', '菲涅尔波带片', '开闭半波带，比较各波长的轴上强度。'),
        ('talbot', '周期自像', 'Talbot 地毯', '比较周期孔径在不同传播距离的原位与错位像。'),
        ('grating', '多缝主极大', '衍射光栅', '改变缝数与周期，比较角强度分布及一级衍射角。', '光谱'),
    ),
    '光学谐振腔': (
        ('cavity_stability', '腔模稳定性', '双镜激光腔', '改变镜面曲率与腔长，观察稳定区和腔内束腰。'),
        ('fp', '多光束共振', 'Fabry-Perot', '调节镜反射率与腔长，观察透射环及自由光谱范围。'),
        ('rect_cavity', '模式简并', '矩形谐振腔', '改变腔尺寸，比较三维本征模节点和简并谱峰。'),
        ('dual_cavity', '避免交叉', '双腔耦合', '比较频率劈裂与脉冲激发后的两腔储能交换。'),
        ('cavity_decay', '光腔衰荡', '腔寿命', '由储能衰减时间和频谱半高宽分别估计加载 Q。'),
    ),
    '空间频谱与衍射': (
        ('fourier_props', '频谱伸缩', '傅里叶变换性质', '比较物面缩放与频谱宽度，检验能量守恒。'),
        ('speckle_polygon', '星芒与散斑', '多边形衍射', '改变边数和表面粗糙度，测量星芒数量与散斑对比度。'),
        ('aperturefield', '孔径衍射', '角谱法', '传播预置或手绘孔径场，比较屏面强度和相位。'),
    ),
    '相干成像与传递函数': (
        ('zernike_psf', '像差展宽', '泽尼克像差', '改变瞳面像差，测量点扩散函数和斯特列尔比。'),
        ('airy', '两点分辨', '艾里斑', '比较非相干双点像的剖面与瑞利间距。'),
        ('imagequality', '对比度传递', 'MTF', '比较离焦及数值孔径对测试靶对比度的影响。'),
        ('abbe', '空间频谱截取', '阿贝成像', '改变频域光阑，对照网格物面、频谱与像面。'),
        ('fourierbench', '谱级筛选', '4f 滤波', '移动滤片选择衍射级次，比较滤后像和通过功率。'),
    ),
    '计算全息与相衬': (
        ('phase_contrast', '相位转强度', '相衬显微术', '比较明场和正负相衬下透明样品的对比度。'),
        ('gs_cgh', '相位恢复', 'GS 计算全息', '改变迭代次数和量化级数，比较全息重建相关系数。'),
        ('optical_correlator', '相关峰定位', '匹配滤波', '移动目标并比较经典与纯相位滤波的峰旁瓣比。'),
        ('hologram', '侧带再现', '离轴数字全息', '记录物光与参考光的干涉图，选择侧带并回传重建。'),
    ),
    '界面与波片调控': (
        ('window', '倒影消光', '布儒斯特角', '比较橱窗倒影亮度，由 p 偏振反射谷反演折射率。'),
        ('tirpolar', '全反射相位延迟', '全反射移相器', '累加 s、p 分量反射相差，观察偏振椭圆。'),
        ('waveplate', '相位延迟', '延迟片', '旋转快轴与检偏器，对照偏振椭圆与透射功率。'),
        ('compensator', '晶楔消光补偿', '巴比涅补偿器', '比较空架和插片消光刻度，标定相位延迟。'),
    ),
    '偏振态与表征': (
        ('poincare_mueller', '偏振态变换', '邦加球与穆勒矩阵', '比较波片、偏振片与退偏器对偏振度和透过率的影响。'),
        ('vectorlight', '电场矢量旋转', '偏振椭圆', '调节正交分量相差，追踪瞬时电场与能流。'),
        ('polarimeter', '六通道检偏', '斯托克斯测量', '从六个分析态的功率重建 Stokes 参数和偏振度。'),
    ),
    '晶体光学与电光': (
        ('calcite', '能流走离', '冰洲石', '测量寻常光与非寻常光双像间距并反推走离角。'),
        ('crystal', '有效折射率变化', '光率体', '改变波矢方向，在椭球截面上比较两支折射率。'),
        ('prisms', '偏振分束', '分束棱镜', '比较两束光的质心距离、夹角和前向功率。'),
        ('rotation', '磁致旋光', '旋光糖量计', '比较单程与回程旋角，用消光刻度标定糖浓度。'),
        ('lcdpixel', '液晶电光调制', '扭曲向列显示', '写入像素电压，比较分子倾角和检偏后的亮度。'),
    ),
    '吸收与极化': (
        ('oscillator', '极化滞后', '洛伦兹振子', '改变驱动频率和阻尼，读取极化相位与样品透过率。'),
        ('beer_lambert', '双组分吸收', '比尔-朗伯定律', '由双波长吸光度反演两种组分浓度。'),
        ('drude_metal', '自由电子色散', '德鲁德金属', '比较等离子体边界两侧的反射率与趋肤深度。'),
        ('rabi_saturation', '饱和吸收', '光学拉比振荡', '观察失谐、饱和参数与稳态激发态布居。'),
    ),
    '辐射与散射': (
        ('rayleigh', '短波散射增强', 'Rayleigh 散射', '改变小球半径和波长，比较尺寸参数与相对散射截面。'),
        ('dipole', '偶极辐射方向性', '电偶极子', '改变入射偏振与探头方位，比较侧向和前向强度。'),
        ('mie_scattering', '米氏前向散射', '米氏散射', '从瑞利小球到大球比较散射效率和不对称因子。'),
        ('blackbody_planck', '热辐射谱', '黑体辐射', '检验维恩峰值和斯忒藩-玻尔兹曼温标。'),
        ('photoelectric', '光电发射', '光电效应', '由截止电压和截止波长测定逸出功。'),
    ),
    '界面与非线性': (
        ('boundary', '界面分量连续性', '电磁边界条件', '在界面两侧比较电磁场的法向和切向分量。'),
        ('spr_kretschmann', '表面等离激元', 'Kretschmann SPR', '比较 p 偏振共振谷与 s 偏振反射。'),
        ('shg_phase_match', '二次谐波相位匹配', 'SHG', '扫描波矢失配和准相位匹配周期。'),
    ),
    '材料色散与脉冲': (
        ('material', '共振吸收', '复折射率', '扫描驱动频率，比较折射率、消光系数与场衰减。'),
        ('pulse', '群速度色散', '脉冲压缩', '比较补偿前后的时域半高宽及探针延迟。'),
        ('prism_sellmeier', '棱镜材料色散', 'Sellmeier', '由材料系数预测折射率、阿贝数与最小偏向。'),
        ('achromatic_doublet', '消色差', '双胶合透镜', '比较双胶合镜组和单片透镜的色焦差。'),
    ),
    '多层膜与带隙': (
        ('filmcolor', '薄膜干涉色', '白光测厚', '在色带选点，由反射谱谷和干涉级次反推膜厚。'),
        ('bragg', '光子禁带', '介质多层反射镜', '改变层对数或插入缺陷层，观察高反带和层内场。'),
    ),
    '高分辨光谱仪': (
        ('michelsonlab', '双线消隐', '迈克尔逊', '移镜数环，由钠双线的消隐间距反演波长差。', '干涉'),
        ('fplab', '双线分辨', 'Fabry-Perot 标准具', '扫描双线透射峰，比较线间隔、峰宽与自由光谱范围。'),
        ('gratingspec', '谱线标定', '光栅分光仪', '用两条已知谱线标定游标，再测未知双线间隔。'),
        ('fts_spectrometer', '傅里叶光谱', 'FTS', '改变最大光程差检验钠双线分辨率。'),
        ('voigt_broadening', 'Voigt 展宽', '原子谱线展宽', '比较多普勒高斯核与碰撞洛伦兹翼。'),
    ),
    '精密干涉计量': (
        ('psi_unwrap', '面形重建', '相移干涉', '解包裹四步相移数据，测量步进误差引入的面形残差。'),
        ('whitescan', '相干包络测高', '白光扫描干涉', '采集轴向帧序列，由包络峰位置重建表面高度差。'),
        ('heterodyne', '正交拍频解调', '外差干涉仪', '利用正交信号解调运动镜面的位移与速度。'),
    ),
    '导波与集成光子': (
        ('step_fiber', '光纤模式截止', '阶跃光纤', '改变纤芯半径与波长，比较导模有效折射率和截止条件。'),
        ('slab', '模式拍频', '平板介质波导', '偏移入射光斑，比较模式捕获份额和传播拍长。', '导模', '激光耦入'),
        ('rect_guide', '截止衰减', '矩形波导', '比较 TE、TM 模的截止频率、截面场与传播常数。'),
        ('coupler', '波导功率转移', '定向耦合器', '改变失配和耦合强度，比较双端功率及首转移峰位置。'),
        ('ring', '临界耦合', '微环滤波器', '扫描失谐与耦合，比较直通、下载端口谱及环内增强。', '谐振', '光谱'),
    ),
    '现代成像与传感': (
        ('telescope_microscope', '视角放大', '望远镜与显微镜', '比较透镜组合对视觉倍率和像向的影响。'),
        ('shack_hartmann', '波前斜率测量', '夏克哈特曼传感器', '由微透镜阵列光斑质心重建波前并计算残差。'),
        ('oct_tomography', '低相干层析', 'OCT', '改变光源带宽，比较组织界面间距和轴向分辨率。'),
    ),
}

CATALOG = MappingProxyType({**PILOT_CATALOG, **{
    key: CatalogEntry(key, domain, sub, (phenomenon,), (alias,), summary, tuple(tags), key in RETIRED_KEYS)
    for domain, subs in SUBCATEGORIES.items() for sub in subs
    for key, phenomenon, alias, summary, *tags in _GROUPS.get(sub, ())
}})
ACTIVE_COUNT = sum(not entry.archived for entry in CATALOG.values())


def validate_catalog(themes):
    """Raise ValueError on registry drift; never silently drop or reassign a key."""
    keys = [exp.key for theme in themes for exp in theme.experiments]
    if len(keys) != len(CATALOG) or set(keys) != CATALOG.keys():
        raise ValueError('实验注册表与目录不一致')
    if any(entry.key != key or entry.domain not in DOMAINS or
           entry.sub_category not in SUBCATEGORIES[entry.domain] or
           entry.archived != (key in RETIRED_KEYS) for key, entry in CATALOG.items()):
        raise ValueError('实验目录键、分类或归档状态无效')
    return True


def domain_counts(themes, *, include_archived=False):
    counts = dict.fromkeys(DOMAINS, 0)
    for theme in themes:
        for exp in theme.experiments:
            entry = CATALOG[exp.key]
            if include_archived or not entry.archived:
                counts[entry.domain] += 1
    return tuple(counts.values())


def experiments_by_domain(themes, domain, *, include_archived=False):
    rows = [(ti, ei, theme, exp, entry) for ti, theme in enumerate(themes)
            for ei, exp in enumerate(theme.experiments) if (entry := CATALOG[exp.key]).domain == domain
            and (include_archived or not entry.archived)]
    return sorted(rows, key=lambda row: SUBCATEGORIES[domain].index(row[4].sub_category))


def search_experiments(themes, query, domain=None, *, include_archived=False):
    tokens = query.casefold().split()
    if not tokens and domain is None:
        return []
    found = []
    seen = set()
    for theme_index, theme in enumerate(themes):
        for exp_index, exp in enumerate(theme.experiments):
            if exp.key in seen:
                continue
            entry = CATALOG.get(exp.key)
            if entry and entry.archived and not include_archived:
                continue
            if domain is not None and (entry is None or entry.domain != domain):
                continue
            fields = [theme.name, exp.name]
            if entry:
                fields.extend((entry.domain, entry.sub_category, *entry.phenomena, *entry.aliases, *entry.tags, entry.summary))
            haystack = " ".join(fields).casefold()
            if not all(token in haystack for token in tokens):
                continue
            match_hint = ""
            if entry:
                for phenomenon in (*entry.phenomena, *entry.aliases):
                    if any(token in phenomenon.casefold() for token in tokens):
                        match_hint = f"{entry.domain} · 现象：{phenomenon}"
                        break
            found.append((theme_index, exp_index, theme, exp, match_hint))
            seen.add(exp.key)
    return found
