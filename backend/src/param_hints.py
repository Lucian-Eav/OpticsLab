"""Learner-facing explanations. Keys refer to controls, not translated UI labels."""

from .lesson_notes.geometric_reading import HINTS as GEOMETRIC_HINTS
from .lesson_notes.gaussian_laser_reading import HINTS as GAUSSIAN_LASER_HINTS
from .lesson_notes.light_matter_pack2_reading import HINTS as LIGHT_MATTER_PACK2_HINTS
from .lesson_notes.dispersion_pack2_reading import HINTS as DISPERSION_PACK2_HINTS
from .lesson_notes.fourier_polar_pack3_reading import HINTS as FOURIER_POLAR_PACK3_HINTS
from .lesson_notes.instruments_pack3_reading import HINTS as INSTRUMENTS_PACK3_HINTS

COMMON_HINTS: dict[str, str] = {
    'w': '波长越长，相同光程差对应的相位差越小；比较相邻波峰的间距。',
    'd': '改变两界面的距离，观察两路光积累的相位差如何改变明暗。',
    'a': '增大通光宽度会缩小远场衍射主瓣的张角。',
    'L': '将屏移远，相同出射角对应更大的横向距离。',
    'z': '沿传播方向移动接收面，比较不同截面上的光强分布。',
    'angle': '改变光束相对界面法线的方向，比较反射和透射的分配。',
    'theta': '转动观察方向，对比不同角度测到的响应。',
    'n': '折射率越大，相同厚度内积累的相位延迟越大。',
    'time': '向后推进快照时刻，比较同一位置的场在何时达到峰值。',
    'phase': '改变振荡周期的起点，观察同一时刻波峰移到哪里。',
    'mode': '切换实验配置，比较同一系统在不同测量方式下的读数。',
    'sample': '换一块样品，保持其他设置不变，对比测出的光学响应。',
    'source': '改变照明条件，比较屏上亮暗分布与条纹清晰度。',
    'analyzer': '转动检偏器，将电场投影到新的透光轴上，观察透射强度。',
    'axis': '转动光轴会改变电场在两个正交方向上的分量。',
    'gap': '改变间隙宽度，观察两侧光场的相位或强度如何变化。',
    'count': '增加相干叠加的狭缝数，主极大变窄，相邻主峰间距不变。',
    'probe': '移动探针只改变取样点，对比亮区和暗区的局部读数。',
    'response': '增大探测器响应时间，短时间内的快速起伏会被平均。',
    'reveal': '对照盲样的参考值检查测量偏差；原始图像不会改变。',
    'active': '指定下一次点选要移动的游标，另一测量点保持不动。',
}

EXPERIMENT_HINTS: dict[tuple[str, str], str] = {}
EXPERIMENT_HINTS.update(GEOMETRIC_HINTS)
EXPERIMENT_HINTS.update(GAUSSIAN_LASER_HINTS)
EXPERIMENT_HINTS.update(LIGHT_MATTER_PACK2_HINTS)
EXPERIMENT_HINTS.update(DISPERSION_PACK2_HINTS)
EXPERIMENT_HINTS.update(FOURIER_POLAR_PACK3_HINTS)
EXPERIMENT_HINTS.update(INSTRUMENTS_PACK3_HINTS)


def _add(experiment, **hints):
    EXPERIMENT_HINTS.update({(experiment, key): text for key, text in hints.items()})


for _exp in ('oscillator', 'material'):
    _add(_exp, freq='驱动频率扫过共振时，电子振幅先增后减，振动相对驱动的滞后增大。',
         damping='阻尼越强，共振峰越低越宽，响应不再集中于单一频率。',
         strength='增大振子强度，介质极化增强，吸收谱的峰更明显。')
_add('oscillator', gamma=EXPERIMENT_HINTS['oscillator', 'damping'], f=EXPERIMENT_HINTS['oscillator', 'strength'],
     time='推进一个周期，比较驱动电场与电子位移先后达到峰值的时刻。', view='在时间曲线看响应滞后，在光谱曲线看共振附近的折射与吸收。')
_add('double', d='两缝越远，相邻亮纹的间距越小，中央亮纹的位置不变。', a='加宽单缝，宽大的衍射包络会收窄，能容纳的干涉条纹减少。', z='屏越远，相邻亮纹在屏上的距离越大。', source='扩大光源角宽，不同入射方向的条纹错开，明暗反差减弱。', band='谱宽越大，各颜色的条纹越容易在远离中心处互相洗掉。', ratio='让两缝强度接近相等，暗纹更暗，条纹对比度提高。')
_add('wedge', length='保持细丝不变而增大劈尖长度，夹角变小，暗纹间距增大。', bump='下板局部凸起使空气层变薄，条纹向空气层较厚的一侧弯曲。', order='给当前测得的环径标记级次，用直径平方随级次的斜率求曲率。', intervals='输入两游标跨过的暗纹间隔数，把总距离换算成单个条纹周期。')
_add('fdtd', time='推进快照，跟踪波包抵达界面后分成反射波与透射波的过程。', layer_x='把界面移远，反射波返回入射侧探针的时刻将推迟。', source_x='移动发射点，两探针与波源的距离及波抵达时间随之改变。')
_add('hologram', angle='增大参考光倾角，底片载频条纹变密，频谱侧带远离中心。', focus='沿深度回传光场，不同物层会依次变清晰再失焦。', bandx='移动频窗选择不同衍射级，看重建像是否被零级背景淹没。', radius='放宽频窗可保留更多细节，过宽也会引入邻近级次。')
_add('whitescan', z='扫描参考光程，只有光程接近平衡的表面区域才出现清晰条纹。', band='光谱越宽，相干长度越短，高对比度条纹集中在更窄的高度范围。')
_add('vectorlight', delta='改变两分量相位差，端视电场轨迹可在线段与椭圆之间过渡。', observe='从相反方向看同一偏振轨迹，表观旋向反转，光本身没有变化。')
_add('polarimeter', setting='比较三对正交检偏配置的强度差，分别判断偏振的方向与旋向。', qwp='插入四分之一波片后，圆偏振分量可转成检偏器能区分的线偏振。')
_add('compensator', position='平移晶楔会连续改变相位补偿量，在消光点附近透射强度最低。')
_add('rotation', field='反转磁场后，法拉第旋光的方向也反转，消光角移向另一侧。', concentration='糖液浓度越高，同样长度内偏振方向转过的角度越大。')
_add('lcdpixel', voltage='升高电压使液晶分子重排，偏振跟随扭转的程度改变，像素亮度随之变化。')
_add('grating', d='增大刻线周期，同一级主峰向中央靠近，级次间距缩小。')
_add('gratingspec', grooves='照亮更多刻线，每条谱线的主峰变窄，更容易分开相邻双线。')
for _exp in ('fp', 'fplab'):
    _add(_exp, r='提高镜面反射率，共振峰变窄，两个相邻频率更容易分辨。', gap='增大腔长，相邻纵模之间的频率间隔变小。')
_add('michelson', move='镜面每移动半个波长，往返光程改变一个波长，条纹扫过一个周期。')
_add('michelsonlab', fine='细调反射镜，观察中心条纹逐级吞吐；相邻亮峰间位移约为半个波长。')
_add('airy', s='拉开两点光源，看重叠的亮斑何时出现中间凹陷并分成双峰。')
_add('abbe', cut='提高截止频率，更多高阶衍射光通过，网格的细节逐渐恢复。')
_add('fourierbench', mask_x='横移滤片选择不同空间频率，观察对应方向的条纹出现或消失。')
_add('aperturefield', rotate='旋转孔径时，衍射图样相应转动，可对照孔边与条纹的方向。')
_add('film', d='增加膜厚，前后表面反射的相位差逐渐增大，反射强度交替出现峰谷。')
_add('filmcolor', w='移动选谷游标去对准反射谱暗谷，读出测厚用的波长，不改变照明。', slope='增大楔形梯度，同样的横向距离内膜厚变化更多，彩纹变密。')
_add('bragg', pairs='增加高低折射率膜对数，阻带内各层反射叠加得更强。')
_add('pulse', gvd='累积的二阶色散可使脉冲展宽，也可抵消反号的入射啁啾使它压缩。')
_add('cavity_decay', coupling='加强外耦合，能量更快逸出腔体，关光后的衰荡更快、谱峰更宽。')
_add('dual_cavity', g='增强腔间耦合，共振时两峰分得更开，两腔交换能量也更快。')
_add('rect_cavity', slice='沿法向平移剖面，在同一驻波中依次看到波节和波腹截面。')
_add('rect_guide', f='把工作频率从截止以下扫到以上，场由沿程衰减转为可传播。', a='加宽波导，横向有起伏的模式会在更低的频率达到截止。')
_add('slab', offset='把入射光斑移离中心，可激发原先因对称性而很弱的奇模。', d='加厚芯层，可容纳更多横向导模，端面强度可出现更多波瓣。')
_add('ring', r='增大环半径，光绕行一周用时更长，相邻共振谷靠得更近。')
_add('coupler', gap='增大波导间隙，两芯倏逝场重叠减弱，能量交换所需距离变长。')
_add('ftir', gap='拉大空气隙，倏逝场更难到达第二棱镜，透射功率下降。')
_add('ghshift', waist='增大束腰，入射角谱收窄，反射光斑更接近单一入射角的位移预测。')
_add('window', angle='接近布儒斯特角时，玻璃反射的平行偏振分量降到极小。')
_add('tirpolar', bounces='增加全反射次数，两偏振分量的相位差累积，端视椭圆形状改变。')
_add('crystal', theta='沿光轴观察时两折射率相等，转离光轴后截面两主轴逐渐不同。')
_add('calcite', rotation='转动晶片时非常像绕普通像转动，比较两像间距与连线方向。')
_add('prisms', z='将屏移远，有夹角的出射光束会在屏上形成间距更大的双斑。')
_add('pinhole', d='从小孔径逐渐开大，衍射模糊先减弱；继续开大后几何模糊加重。')
_add('newton', r='增大曲率半径，透镜更平，同一级暗环向外扩张。')
_add('fresnel', z='移远接收屏，近场内的多个峰逐渐过渡为远场宽主峰和较弱旁瓣。')
_add('babinet', stop='挡住直射光后，比较互补屏在零级以外的衍射图样。')
_add('zones', pattern='只开奇数带或偶数带能避免相邻波带抵消，焦点会明显变亮。')
_add('talbot', d='增大光栅周期，自成像的轴向重复距离按周期的平方增大。')
_add('rayleigh', w='缩短波长，小粒子的散射增强，短波光比长波光更易被散向侧方。')
_add('dipole', axis='旋转线偏振方向，辐射暗轴跟着转，固定探测器的强度随之起伏。')
_add('boundary', probe='让探针跨越界面，比较所选场分量在两侧是连续还是发生跳变。')
_add('wave', angle='旋转传播方向，等相位条纹随之转动，条纹间的法向距离不变。')
_add('beats', delta='双频间隔越大，相邻拍峰在时间上越接近；高斯谱越宽，波包越短。')
_add('standing', ratio='反向两波的振幅越接近，驻波的波节越暗，等振幅时可完全抵消。')
for _key in ('r1', 'r2'):
    _add('sphere', **{_key: '增大探测球半径，局部强度按平方反比下降，穿过整球的功率不变。'})
_add('interface', angle='从高折射率向低折射率入射时，超过临界角后透射行波变成倏逝场。')
_add('plate', orders='逐步加入内部往返的出射束，合成反射强度逐渐收敛到多束干涉值。')
_add('youngpol', p2='把第二缝偏振转到与第一缝正交，不加公共检偏器时干涉条纹消失。')
_add('virtual', height='增大洛埃镜上方的源高，实源与虚像间距变大，屏上条纹变密。')
_add('localization', focus='移动相机寻找条纹最清晰的截面，可区分定域于薄膜与无穷远的条纹。')
_add('imagequality', defocus='让接收面偏离焦面，点像扩散，细条纹的明暗反差通常减小。')
_add('waveplate', delay='逐步增加两轴间相位差，端视轨迹可从直线张开为椭圆再合拢。')
_add('heterodyne', carrier='提高参考拍频，探测信号的载波振荡变密，镜面的实际运动不变。')


def hint_for(exp_key: str, knob) -> str:
    key, label = knob.key, knob.label
    if (exp_key, key) in EXPERIMENT_HINTS:
        return EXPERIMENT_HINTS[exp_key, key]
    if '游标' in label or '探针' in label and not knob.choices:
        return f'移动{label}，比较此处与另一位置的读数；取样本身不改变光场。'
    if knob.choices:
        if key.startswith('ring') and exp_key == 'zones':
            return f'切换{label}，观察这一圈光与其余波带在轴上相长还是相消。'
        return f'将{label}从「{knob.choices[0]}」切换为「{knob.choices[-1]}」，对照两种条件下显示的图像与读数。'
    if key in COMMON_HINTS:
        return COMMON_HINTS[key]
    return f'保持其余条件不变，把{label}从 {knob.low:g} 调到 {knob.high:g} {knob.unit}，比较曲线峰值的位置和大小。'
