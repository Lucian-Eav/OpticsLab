"""Schematic optical benches for Pack 3B numerical experiments."""


def psi_unwrap(s, v, result):
    s.part('source', -2.7, '相干测试光源')
    s.part('splitter', -1.7, '四步相移干涉仪')
    s.part('mirror', -.45, '参考镜')
    s.part('sample', .55, '待测镜面')
    s.beam(-2.7, -1.7); s.beam(-1.7, -.45); s.beam(-1.7, .55); s.beam(.55, 1.65)
    s.screen(2.35, result.panels[0], '相移干涉相机')
    return '四个相移强度帧由数值模型反演为镜面高度。'


def step_fiber(s, v, result):
    s.part('laser', -2.8, '耦合激光')
    s.part('chip', -.25, '阶跃折射率光纤')
    s.beam(-2.8, -.25, .7); s.beam(-.25, 1.7, .45)
    s.part('detector', 1.8, '模式输出')
    s.screen(2.7, result.panels[0], '纤芯模式截面')
    return '纤芯边界与导模强度由阶跃光纤特征方程确定。'


def telescope_microscope(s, v, result):
    s.part('source', -2.7, '目标物')
    s.part('lens', -.8, '物镜')
    s.part('lens', .75, '目镜')
    s.part('screen', 2.5, '眼瞳/像面')
    s.beam(-2.7, -.8); s.beam(-.8, .75); s.beam(.75, 2.5)
    s.screen(3.0, result.panels[0], '旁轴光线图')
    return '薄透镜位置和光线斜率对应当前仪器配置。'


def shack_hartmann(s, v, result):
    s.part('source', -2.8, '待测波前')
    s.part('chip', -.65, '微透镜阵列')
    s.part('detector', 1.15, '焦斑相机')
    s.beam(-2.8, -.65); s.beam(-.65, 1.15)
    s.screen(2.55, result.panels[0], '质心阵列')
    return '局部波前斜率使焦斑偏离子孔径中心。'


def oct_tomography(s, v, result):
    s.part('source', -2.8, '宽带低相干光源')
    s.part('splitter', -1.7, '干涉分束器')
    s.part('mirror', -.35, '参考臂')
    s.part('sample', .65, '分层组织')
    s.part('detector', 1.75, '光谱探测器')
    s.beam(-2.8, -1.7); s.beam(-1.7, -.35); s.beam(-1.7, .65); s.beam(.65, 1.75)
    s.screen(2.8, result.panels[0], 'OCT B 扫')
    return '谱干涉信号经反变换形成组织深度反射图。'


SCENES = {'psi_unwrap': psi_unwrap, 'step_fiber': step_fiber,
          'telescope_microscope': telescope_microscope, 'shack_hartmann': shack_hartmann,
          'oct_tomography': oct_tomography}
