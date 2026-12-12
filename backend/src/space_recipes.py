"""Rebuildable prescriptions for the free-space bench; lengths are millimetres.

Axis presets are translated from their actual saved prescriptions, so future
changes to an old exercise cannot silently leave a second copy out of date.
"""
from dataclasses import replace
from functools import partial
from . import axis_model
from .lesson_notes.geometric_reading import COVERAGE as GEOMETRIC_COVERAGE
from .lesson_notes.gaussian_laser_reading import COVERAGE as GAUSSIAN_LASER_COVERAGE
from .lesson_notes.light_matter_pack2_reading import COVERAGE as LIGHT_MATTER_PACK2_COVERAGE
from .lesson_notes.dispersion_pack2_reading import COVERAGE as DISPERSION_PACK2_COVERAGE
from .lesson_notes.fourier_polar_pack3_reading import COVERAGE as FOURIER_POLAR_PACK3_COVERAGE
from .lesson_notes.instruments_pack3_reading import COVERAGE as INSTRUMENTS_PACK3_COVERAGE


# A 10 µm spacer preserves the order of elements that shared an axial plane.
SPACER_MM = .010
MICHELSON = '迈克尔逊双程干涉'
SPECTRUM = '光栅焦面光谱'
FILTER = '窄带滤光与中性衰减'
COMPENSATOR = '双波片相位补偿'
POLARIMETRY = '偏振六态测量'
ZONE = '波带片聚焦'
POISSON = '圆盘泊松亮斑'
ABBE = '交叉光栅与阿贝滤波'
CORE, PARTIAL, DEDICATED = '核心现象已核验', '部分现象已核验', '使用专用实验'
ANTIREFLECTION = '单层减反膜'
ETALON = '平行平板透射共振'
BRAGG = '布拉格多层膜'
ROTATION = '旋光角检偏测量'
DOUBLE_SPECTRUM = '光栅双线分辨与滤光'
SODIUM = '钠双线干涉消隐'
MARKER = '偏振标记与干涉擦除'
TWIST = '扭曲液晶的等效波片组'
NEWTON = '牛顿环的暗环半径'
LIFT = '牛顿环的中心升降'
WEDGE = '空气劈尖条纹间距'
WEDGE_THICKNESS = '劈尖两点膜厚差'
BREWSTER = '布儒斯特测角与折射'
RHOMB = '双次全反射与偏振'
FILM_THICKNESS = '扫描谱线测膜厚'
COUPLER = '定向耦合器的双端功率'
RING = '微环谐振与分插端口'


def _piece(kind, x, y=0., z=42., *, yaw=None, pitch=0., roll=0., **params):
    from .space_model import new_element
    e = new_element(kind, (x, y, z))
    return replace(e, yaw_deg=e.yaw_deg if yaw is None else yaw, pitch_deg=pitch,
                   roll_deg=roll, params={**e.params, **params})


def _scene(*elements):
    from .space_model import Scene
    return Scene(tuple(elements))


def from_axis(title):
    """Build the original prescription along X. Earlier readouts transmit light."""
    entries = axis_model.PRESETS[title]().ordered()
    parts = []
    previous = float('-inf')
    midpoint = (entries[0].z_mm + entries[-1].z_mm)/2
    for index, e in enumerate(entries):
        x = max(e.z_mm - midpoint, previous + SPACER_MM)
        previous = x
        params = dict(e.params)
        kind = e.kind
        if 'angle_deg' in params:
            params['axis_deg'] = params.pop('angle_deg')
        if kind == 'camera':
            kind = 'probe' if index < len(entries)-1 else 'camera'
            params['width_mm'] = 4.0
        parts.append(_piece(kind, x, **params))
    return _scene(*parts)


def michelson():
    # Split horizontal/vertical arms. The vertical, lower port receives both returns.
    return _scene(_piece('source', -65, z=75), _piece('splitter', 0, z=75, yaw=0, pitch=-45),
                  _piece('mirror', 70, z=75, yaw=0), _piece('mirror', 0, z=145, yaw=0, pitch=90),
                  _piece('camera', 0, z=15, yaw=0, pitch=-90, width_mm=5))


def grating_spectrum():
    return _scene(_piece('source', -90, waist_mm=1.2), _piece('grating', -65, period_mm=.16, duty=.45),
                  _piece('lens', -60, f_mm=120, diameter_mm=2.4), _piece('camera', 60, width_mm=3))


def filter_stack():
    return _scene(_piece('source', -60), _piece('probe', -35, width_mm=6),
                  _piece('bandpass', -15, center_nm=532, fwhm_nm=20, peak_transmission=.8),
                  _piece('nd_filter', 10, od=1.), _piece('camera', 45, width_mm=6))


def two_plates():
    return _scene(_piece('source', -60), _piece('waveplate', -35, axis_deg=45, retardance_deg=90),
                  _piece('waveplate', -10, axis_deg=45, retardance_deg=90),
                  _piece('polarizer', 10, axis_deg=90), _piece('camera', 35, width_mm=6))


def polarimetry():
    # First plate prepares circular light; last two perform the selected projection.
    return _scene(_piece('source', -70), _piece('waveplate', -45, axis_deg=45, retardance_deg=90),
                  _piece('waveplate', -20, axis_deg=45, retardance_deg=0),
                  _piece('polarizer', 5, axis_deg=0), _piece('camera', 35, width_mm=6))


def zone_focus():
    return _scene(_piece('source', -90, waist_mm=1.),
                  _piece('zone_plate', -70, diameter_mm=1.65, design_wavelength_nm=532, design_f_mm=100),
                  _piece('camera', 30, width_mm=2))


def poisson_spot():
    return _scene(_piece('source', -90, waist_mm=1.2),
                  _piece('disk_stop', -60, diameter_mm=6., stop_diameter_mm=.8),
                  _piece('camera', 40, width_mm=2))


def crossed_gratings():
    # Two crossed rulings form a 2-D amplitude object. Rotate the slit in the Fourier plane.
    return _scene(_piece('source', -220, waist_mm=1.),
                  _piece('grating', -200, period_mm=.20, duty=.5),
                  _piece('grating', -200+SPACER_MM, roll=90, period_mm=.20, duty=.5),
                  _piece('lens', -100, diameter_mm=2.4, f_mm=100),
                  _piece('slit', 0, width_mm=.16), _piece('lens', 100, diameter_mm=2.4, f_mm=100),
                  _piece('camera', 200, width_mm=3))


def spec(description):
    return (DEDICATED, None, description)


def part(recipe, description):
    return (PARTIAL, recipe, description)


def core(recipe, description):
    return (CORE, recipe, description)


def coated_sample(*, design_nm=532., high_index=1.25, high_nm=None,
                  low_index=1.45, low_nm=0., pairs=1, substrate=1.5625):
    thickness = design_nm/(4*high_index) if high_nm is None else high_nm
    return _scene(_piece('source', -60, wavelength_nm=design_nm), _piece('probe', -35, width_mm=6),
                  _piece('film_stack', -10, n_high=high_index, high_nm=thickness,
                         n_low=low_index, low_nm=low_nm, pairs=pairs, defect_nm=0., n_substrate=substrate),
                  _piece('camera', 30, width_mm=6))


def optical_rotation():
    return _scene(_piece('source', -60), _piece('rotator', -25, rot_deg=30),
                  _piece('polarizer', 5, axis_deg=30), _piece('camera', 35, width_mm=6))


def double_spectrum():
    return _scene(_piece('source', -90, waist_mm=1.2, spectrum_mode=1, wavelength_nm=450.,
                         second_nm=650., second_fraction=.5),
                  _piece('grating', -65, period_mm=.16, duty=.45),
                  _piece('lens', -60, f_mm=120, diameter_mm=2.4), _piece('camera', 60, width_mm=3))


def sodium():
    baseline = michelson()
    source, *parts = baseline.elements
    return _scene(replace(source, params={**source.params,'spectrum_mode':1, 'wavelength_nm':589.0,
                                           'second_nm':589.6, 'second_fraction':.5}), *parts)


def polarization_marker():
    # Both arms reach the output along +X with identical input polarization.
    # A half-wave plate turns the field of one arm by 90°. The final polarizer
    # then projects the two path markers onto the same axis to erase them.
    return _scene(_piece('source', -75), _piece('splitter', 0, 0),
                  _piece('mirror', 100, 0), _piece('mirror', 0, 80),
                  _piece('waveplate', 30, 80, axis_deg=45, retardance_deg=180),
                  _piece('phase_plate', 55, 80), _piece('splitter', 100, 80),
                  _piece('polarizer', 125, 80, axis_deg=45), _piece('camera', 165, 80, width_mm=6))


def twisted_cell(voltage=0., thickness_um=5.):
    # A scaled bench of physical waveplates approximates one normally illuminated
    # twisted-nematic pixel. The empty separations let users change individual
    # axes without placing several elements on the same geometrical surface.
    from math import cos, sin, degrees
    from .experiments.active_polar import director, N_E, N_O
    n = 24
    wave = 532.
    plates = []
    for k in range(n):
        azimuth, tilt = director((k+.5)/n, voltage)
        neff = (cos(tilt)**2/N_E**2 + sin(tilt)**2/N_O**2)**-.5
        delay = 360*(neff-N_O)*thickness_um*1e3/(wave*n)
        plates.append(_piece('waveplate', -34.5+3*k, axis_deg=float(degrees(azimuth)-90),
                             retardance_deg=float(delay)))
    return _scene(_piece('source',-65,wavelength_nm=wave), *plates,
                  _piece('polarizer',50,axis_deg=90), _piece('camera',70,width_mm=6))


def reflected_gap(radius=0., slope=0., gap=0., wavelength=532.):
    return _scene(_piece('source',-50,waist_mm=1.25,wavelength_nm=wavelength),
                  _piece('air_gap',0,diameter_mm=4.,gap_um=gap,wedge_mrad=slope,
                         radius_mm=radius,glass_n=1.5),
                  _piece('camera', .20, width_mm=2.8))


def brewster(incidence=None):
    from math import atan, asin, radians, degrees, sin, cos
    angle = atan(1.50) if incidence is None else radians(incidence)
    transmitted = angle - asin(sin(angle)/1.5)
    reflected = 2*angle - radians(180)
    def output(direction):
        return _piece('camera', 75*cos(direction),75*sin(direction),yaw=degrees(direction),width_mm=6.)
    return _scene(_piece('source',-60,polarization_deg=90),
                  _piece('interface',0,yaw=degrees(angle),n_front=1.,n_back=1.5),
                  output(transmitted),output(reflected))


def fresnel_rhomb():
    from math import radians, cos, sin
    incidence = 50.229449755524406  # two reflections give a net 90° s/p retardance
    bounce = radians(2*incidence-180)
    x,y = 60*cos(bounce),60*sin(bounce)
    return _scene(_piece('source',-60,medium_n=1.5,polarization_deg=45),
                  _piece('interface',0,yaw=incidence,n_front=1.5,n_back=1.),
                  _piece('interface',x,y,yaw=incidence-180,n_front=1.5,n_back=1.),
                  _piece('polarizer',x+25,y,axis_deg=0),_piece('camera',x+55,y,width_mm=6))


def guided_coupler():
    from .space_chips import directional_example
    return directional_example()


def guided_ring():
    from .space_chips import ring_example
    return ring_example()


RECIPES = {name: partial(from_axis, name) for name in axis_model.PRESETS}
RECIPES.update({
    MICHELSON: michelson,
    SPECTRUM: grating_spectrum,
    FILTER: filter_stack,
    COMPENSATOR: two_plates,
    POLARIMETRY: polarimetry,
    ZONE: zone_focus,
    POISSON: poisson_spot,
    ABBE: crossed_gratings,
    ANTIREFLECTION: coated_sample,
    ETALON: partial(coated_sample, high_index=2., high_nm=532., substrate=1.),
    BRAGG: partial(coated_sample, design_nm=600., high_index=2.2, low_index=1.45,
                               low_nm=600/(4*1.45), pairs=6, substrate=1.),
    ROTATION: optical_rotation,
    DOUBLE_SPECTRUM: double_spectrum,
    SODIUM: sodium,
    MARKER: polarization_marker,
    TWIST: twisted_cell,
    NEWTON: partial(reflected_gap,radius=500.),
    LIFT: partial(reflected_gap,radius=600.,gap=.133),
    WEDGE: partial(reflected_gap,slope=.8,gap=1.596),
    WEDGE_THICKNESS: partial(reflected_gap,slope=1.4,gap=2.660),
    BREWSTER: brewster,
    RHOMB: fresnel_rhomb,
    FILM_THICKNESS: partial(coated_sample, high_index=1.5, high_nm=1330., substrate=1.),
    COUPLER: guided_coupler,
    RING: guided_ring,
})


# Each status describes measured observables in the named original exercise.
COVERAGE = {
    **GEOMETRIC_COVERAGE, **GAUSSIAN_LASER_COVERAGE,
    **LIGHT_MATTER_PACK2_COVERAGE, **DISPERSION_PACK2_COVERAGE,
    **INSTRUMENTS_PACK3_COVERAGE, **FOURIER_POLAR_PACK3_COVERAGE,
    'wave': spec('瞬时有符号电场与等相位面需要时相或相位读出。'),
    'material': spec('阻尼色散模型需要复介电函数与吸收谱。'),
    'rayleigh': spec('粒子半径的六次方散射截面和立体角分布需要散射体。'),
    'standing': spec('反向行波需要局域瞬时场、波节和能流读数。'),
    'sphere': spec('两球面的通量积分需要点源与球面探测。'),
    'oscillator': spec('电子受迫振动需要振子动力学与极化相位。'),
    'dipole': spec('偶极角分布需要矢量辐射源与角向采样。'),
    'beats': spec('拍频与群延迟需要多频波包的时域传播。'),
    'pulse': spec('脉宽恢复需要材料群速度色散和脉冲时域读数。'),
    'fdtd': spec('介质反射到达时间需要时域 Maxwell 网格。'),
    'interface': part(BREWSTER, '可测反射、折射方向及 s/p 分束功率，也可在双全反射配方中取反射偏振。倏逝场空间分布见专题。'),
    'film': core(ANTIREFLECTION, '正入射时令 n膜² = n基底、n膜d = λ/4，可由透射功率复核减反条件。斜入射效应见专题。'),
    'window': part(BREWSTER, '可在空气—玻璃界面测布儒斯特角与 p 分量消光。多层橱窗、景物偏振合成与照片见专题。'),
    'boundary': spec('法向电位移和电场需要分介质电磁场探针。'),
    'tirpolar': core(RHOMB, '两次玻璃—空气全反射累积相位差，45° 线偏振变为圆偏振，可用线检偏扫描与四分之一波片鉴别。'),
    'ftir': spec('受抑全反射需要间隙倏逝波隧穿。'),
    'ghshift': spec('反射侧移需要各角谱分量的 Fresnel 相位。'),
    'plate': part(ETALON, '可测无损平板的多光束透射共振和反共振。单独分解和截断内部各回程见专题。'),
    'filmcolor': part(FILM_THICKNESS, '在无损孤立膜两侧为空气时，扫描波长并由两个透射极大反演膜厚。更换白光照明与颜色积分见专题。'),
    'bragg': part(BRAGG, '可测四分之一波堆栈的禁带低透射及中心缺陷透射。膜内节点和空间储能由专题处理。'),
    'double': part('双缝衍射', '可测相干照明的条纹间距。扩展光源宽度、谱宽及单缝强度比由专题处理。'),
    'michelson': core(MICHELSON, '两臂均折返同一分束镜。移动端镜 λ/4 时亮暗交换，λ/2 时复现。'),
    'newton': core(NEWTON, '由反射暗环直径反推曲率半径，也可选择中心升降配方，以共同间隙改变中心明暗。'),
    'fp': part(ETALON, '可测表面反射率改变时的透射峰位置、峰值和峰宽。仅支持平行无损介质板的正入射。'),
    'youngpol': part(MARKER, '两干涉臂可分别编码正交偏振。在合束端加入 45° 检偏器可恢复相位调制。原实验的双缝空间条纹和扩展源相干度见专题。'),
    'virtual': spec('双棱镜与洛埃镜的虚光源及重叠边界需要分波前模型。'),
    'localization': part(WEDGE, '可用近贴气膜的观察面测等厚直条纹。比较扩展源的等厚、等倾条纹定域与调焦见专题。'),
    'wedge': core(WEDGE_THICKNESS, '从劈尖三个条纹间隔反推膜厚变化。切换牛顿环配方后可从左右两侧的环径差测曲率。'),
    'whitescan': spec('形貌重建需要宽带相干包络与反射表面高度图。'),
    'michelsonlab': part(SODIUM, '可移动端镜扫描细条纹、测钠双线可见度消隐并恢复。扩展源等倾圆环与环纹计数界面由专题处理。'),
    'fplab': part(ETALON, '可复核单色标准具的共振周期。双线分辨和自由光谱范围反演由专题处理。'),
    'heterodyne': spec('带符号速度和振动需要频移本振、时序光电流与正交解调。'),
    'fresnel': core('单缝近场与远场', '透射探针与终端相机分别采样近远场。可比较两处剖面与解析菲涅耳积分。'),
    'grating': part(SPECTRUM, '可测焦面一级峰位随波长变化。光束为高斯照明，没有等权整数缝数控制。'),
    'airy': part('圆孔的焦面衍射', '可测单个圆瞳的第一暗环。非相干双点像的强度合成与分辨由专题处理。'),
    'abbe': core(ABBE, '两片正交振幅栅生成网格。将傅里叶面的狭缝转过 90°，像面的条纹方向随之交换。'),
    'pinhole': spec('最佳孔径的物距和曝光权衡需要扩展非相干目标。'),
    'babinet': part(POISSON, '可测圆盘几何阴影中心的泊松亮斑。互补复场相加和细丝测径由专题处理。'),
    'zones': part(ZONE, '可测波带片焦距与入射波长的反比。逐带开闭、三色叠加由专题处理。'),
    'talbot': core('光栅泰伯自成像', '可在半泰伯面测量半周期横移，在整泰伯面与栅后探针比较同相复现。'),
    'aperturefield': part('单缝近场与远场', '可测矩形缝的近、远场强度。任意孔形编辑、全角谱与远场相位读出由专题处理。'),
    'imagequality': part('圆孔的焦面衍射', '可测点扩散函数的第一零点。暗伴星、非相干叠加和调制传递曲线由专题处理。'),
    'fourierbench': part('4f 空间滤波', '可在共同焦面改变低通孔径并测透过功率。任意谱级点选与奇数级掩模由专题处理。'),
    'gratingspec': part(DOUBLE_SPECTRUM, '可用同次曝光的双峰测波长差，加带通片可抑制其中一峰。闪耀反射光栅、紫外叠级以及原专题的精细双线由专用模型处理。'),
    'hologram': spec('离轴全息需要感光记录、复现与多深度物体。'),
    'vectorlight': part('四分之一波片与检偏', '相机可测圆偏振通过不同轴向线检偏器的等强投影。瞬时矢量与旋向显示由专题处理。'),
    'waveplate': core('四分之一波片与检偏', '检偏角扫描给出四分之一波片的等强圆偏振投影，半波片则实现线偏振旋转。'),
    'crystal': spec('折射率椭球截面需要三主折射率与传播方向。'),
    'polarimeter': part(POLARIMETRY, '两片波片和检偏器可制备纯态并依次测六个投影。部分偏振与非偏振盲样由专题处理。'),
    'compensator': part(COMPENSATOR, '可测同轴双四分之一波片的半波延迟。巴比涅楔形补偿器、整波级次和刻度标定由专题处理。'),
    'calcite': spec('双像位置需要晶体中的普通光、异常光和能流走离。'),
    'prisms': spec('棱镜输出角需要双折射界面与胶合层全反射。'),
    'rotation': part(ROTATION, '以检偏角的极大和消光测单程旋光角。浓度反演与法拉第非互易回程由专题处理。'),
    'lcdpixel': part(TWIST, '24 层不同轴向的可调波片模拟一个扭曲液晶像素，交叉检偏后测透射。压控寻址、多像素图像与分子深度视图见专题。'),
    'slab': spec('导模拍长需要平板波导本征模和端面激发系数。'),
    'coupler': part(COUPLER, '可测两条匹配波导随耦合段长度交换功率及完全转移长度。横向超模剖面和单独超模激发见专题。'),
    'rect_guide': spec('截止和能流需要金属壁 TE/TM 本征模。'),
    'ring': core(RING, '两输出端可测临界耦合、共振分插与环内损耗的功率分配。扫波长可比较透射谱。'),
    'rect_cavity': spec('简并模和节点需要三维封闭边界的矢量本征模。'),
    'cavity_decay': part(RING, '可比较环形谐振器随外耦合增强而展宽的稳态线宽。腔内储能建立及衰荡时间仍由时域专题处理。'),
    'dual_cavity': spec('反交叉与能量交换需要双腔耦合动力学。'),
}
