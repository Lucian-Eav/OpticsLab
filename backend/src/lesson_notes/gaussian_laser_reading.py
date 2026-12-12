"""Reading cards and reproducible starting points for Gaussian optics."""
from .geometric_reading import DEDICATED


LESSONS = {
    'gaussian_beam': ('从束腰向两侧移动屏，光斑扩大，古依相移却改变符号。',
        '束腰处波前平坦。离开束腰后先变弯，再逐渐接近从一点发出的球面波。',
        ((r'z_R=\pi w_0^2/\lambda,\quad w=w_0\sqrt{1+(z/z_R)^2}', '半径按光强降至轴上值的 1/e² 定义。'),
         (r'R=z+z_R^2/z,\quad\zeta=\arctan(z/z_R)', '曲率半径的绝对值在一个瑞利长度处最小，为两个瑞利长度。')),
        '将束腰缩小一半，瑞利长度缩到四分之一，而远场半角加倍。'),
    'gaussian_lens': ('把入射束腰放到前焦面，比较几何像距和实际出腰位置。',
        '透镜改变波前曲率，透镜面上的光斑连续。出射 q 的虚部给出新的瑞利长度。',
        ((r'q_1=s+i z_{R1},\quad q_2=q_1/(1-q_1/f)', '透镜后传播距离 d，相应的 q 增加 d。'),
         (r"s'=-\Re(q_2),\quad w'_0=\sqrt{\lambda\Im(q_2)/\pi}", '几何像面并不普遍等于出腰面。')),
        '取 s=f 时几何成像在无穷远，高斯束腰却在后焦面。'),
    'hermite_gauss': ('数一数相邻亮瓣之间的暗线，再看相位图。',
        '厄米多项式在每条节线处变号，相邻两瓣的复振幅相差一个负号。',
        ((r'I\propto H_m^2(\sqrt{2}x/w)H_n^2(\sqrt{2}y/w)e^{-2r^2/w^2}', '横向有 m 条、纵向有 n 条节线。'),
         (r'M_x^2=2m+1,\quad\zeta_{mn}=(m+n+1)\arctan(z/z_R)', '交换 m、n 会互换两个方向的质量因子。')),
        '选奇数阶时中心截线可能全暗，因此剖面取过最亮点的行和列。'),
    'laguerre_gauss': ('把拓扑荷由正改负，比较光强、相位与叉纹的变化。',
        '绕中心一周，相位累积 2πℓ。倾斜参考波把绕转方向转换成可见的条纹错位。',
        ((r'E\propto u^{|\ell|}L_p^{|\ell|}(u^2)e^{-u^2/2}e^{i\ell\varphi},\quad u=\sqrt{2}r/w_0', '径向多项式产生额外暗环。'),
         (r'r_{\max}=w_0\sqrt{|\ell|/2}\quad(p=0)', '零径向阶时可直接从亮环位置核对束腰。')),
        '相反拓扑荷具有相同的径向强度，但单光子的轨道角动量相反。'),
    'beam_m2': ('一个屏面只能给出一个束宽；十一处测量可以分开束腰与发散。',
        '在近腰和远场测量二阶矩半径，对半径平方作二次拟合，允许拟合束腰偏离原点。',
        ((r'W^2=A+Bz+Cz^2,\quad z_0=-B/(2C)', '抛物线的顶点给出拟合束腰。'),
         (r'M^2=\frac{\pi}{\lambda}\sqrt{AC-B^2/4}', '束腰半径乘以发散半角就是束参数积。')),
        '关掉噪声核对设定值；再加噪比较拟合与理想基模。'),
    'cavity_stability': ('调节两镜曲率，看工作点何时穿出双曲线边界。',
        '稳定时往返传播把高斯本征模变回自身。边界可能简并，不能套用一般稳腔束腰公式。',
        ((r'g_i=1-L/R_i,\quad 0<g_1g_2<1', '正曲率表示向腔内凹；曲率为零是平面镜。'),
         (r'z_0=L\frac{g_2(1-g_1)}{g_1+g_2-2g_1g_2}', '从镜 1 起计；不对称时束腰不一定在腔中心。')),
        '比较平凹稳腔、双平面临界腔与非稳腔；后两者不报告唯一束腰。'),
    'laser_rates': ('打开泵浦，先看反转建立，再看光子数的第一个尖峰。',
        '慢变量反转储能，快变量光子消耗反转。阈上二者交换能量并逐渐趋于稳态。',
        ((r'\dot n=(r-n-n\phi)/\tau_f,\quad\dot\phi=(n-1)\phi/\tau_c+\beta n/\tau_f', '时间统一换成微秒；自发辐射为启动提供种子。'),
         (r'\omega_{ro}^2=(r-1)/(\tau_f\tau_c),\quad\gamma=r/(2\tau_f)', '读数是忽略种子的小信号本征频率与阻尼率。')),
        '把泵浦降至阈下，不再有阈上弛豫振荡，自发背景仍不严格为零。'),
    'qswitch_modelock': ('单次释放反转与周期性相干叠加都能产生短脉冲，但机制不同。',
        '调 Q 先储能再降低损耗；锁模让不同纵模在特定时刻同相，失锁后峰值降低。',
        ((r'\phi+n-\ln n=\mathrm{const},\quad\phi_{\max}\simeq n_i-1-\ln n_i', '峰值出现在 n=1；种子趋零时右式精确。'),
         (r'P(t)=|\sum_{k=0}^{N-1}e^{i(2\pi k\Delta\nu t+\varphi_k)}|^2', '同相时峰值为 N²；重复周期为纵模间距的倒数。')),
        '固定纵模间距，增加模式数使短脉冲变窄，但不改变重复周期。'),
}

_HINTS = {
    'gaussian_beam': dict(w='束腰不变时，增大波长会提高远场发散角。', w0='缩小束腰，比较光斑扩至根号二倍所需的距离。', z='移动观察面穿过束腰，观察古依相移变号。'),
    'gaussian_lens': dict(w='固定入射束腰时，波长越长，入射瑞利长度越短。', w0='大束腰在透镜后可聚得更细。', f='缩短焦距，观察出射束腰的位置和半径。', s='移动入腰，比较几何像与出射束腰。'),
    'hermite_gauss': dict(m='增加沿 x 方向的零点。', n='增加沿 y 方向的零点。', w0='设定腰面亮瓣的长度尺度。', z_ratio='传播扩大模斑，同时积累古依相移。'),
    'laguerre_gauss': dict(p='提高径向阶数，数一数光强剖面中增加的暗环。', l='符号决定螺旋手性，绝对值决定绕数。', w0='按比例放大或缩小涡旋环。', tilt='干涉模式下倾角越大，叉纹越密。', view='加入参考波可将相位缺陷变成叉纹。'),
    'beam_m2': dict(w='固定束腰时长波更快扩展。', w0='真实束腰决定无噪声焦散的最小半径。', m2='固定束腰和波长，增大质量因子会增大发散半角。', z_probe='移动屏对照实束包络与理想包络。', noise='改变十一站束宽误差的幅度，随机样本保持相同。'),
    'cavity_stability': dict(L='改变两镜间距，工作点随之移动。', inv_r1='零为平面，正为凹面，负为凸面。', inv_r2='扫过零曲率，可连续通过平面镜。', w='改变本征模尺度，不改变稳定区域。'),
    'laser_rates': dict(pump='超过 1 后受激辐射可维持出光。', tau_f='寿命越长，反转建立越慢。', tau_c='缩短光子寿命会提高弛豫本征频率。', time='沿时间曲线读取瞬时反转和光子数。'),
    'qswitch_modelock': dict(mode='选择储能释放或相干叠加。', r='调 Q 起始反转越高，可提取的储能越多。', N_modes='增加锁定纵模数，理想脉冲变窄。', fsr='纵模间距越大，脉冲重复周期越短。', phase_jitter='在锁模模式中加大固定随机相位偏移。'),
}
HINTS = {(exp, key): text for exp, knobs in _HINTS.items() for key, text in knobs.items()}

PRESETS = {
    'gaussian_beam': (('束腰面', {}), ('一个瑞利长度附近', {'w0': .20, 'z': 236})),
    'gaussian_lens': (('前焦面入腰', {}), ('物距两倍焦距', {'s': 200})),
    'hermite_gauss': (('基模', {'m': 0, 'n': 0}), ('双向节线', {'m': 2, 'n': 1, 'z_ratio': 1})),
    'laguerre_gauss': (('正荷叉纹', {'view': 1, 'l': 2}), ('反向叉纹', {'view': 1, 'l': -2}), ('双亮环', {'p': 1, 'l': 1})),
    'beam_m2': (('理想基准', {'m2': 1, 'noise': 0}), ('带噪劣化束', {'m2': 3, 'noise': 3})),
    'cavity_stability': (('平凹稳腔', {'inv_r1': 0}), ('共焦临界腔', {'inv_r1': 5, 'inv_r2': 5}), ('双凸非稳腔', {'inv_r1': -3, 'inv_r2': -3})),
    'laser_rates': (('阈下泵浦', {'pump': .8}), ('开启尖峰', {'pump': 3, 'time': 24})),
    'qswitch_modelock': (('高反转调 Q', {'mode': 0, 'r': 5}), ('同相锁模', {'mode': 1}), ('随机失锁', {'mode': 1, 'phase_jitter': 1})),
}
SCAN_KEYS = dict(gaussian_beam='z', gaussian_lens='s', hermite_gauss='z_ratio', laguerre_gauss='tilt',
                 beam_m2='z_probe', cavity_stability='L', laser_rates='time', qswitch_modelock='phase_jitter')
COVERAGE = {key: (DEDICATED, None, lesson[1]) for key, lesson in LESSONS.items()}
