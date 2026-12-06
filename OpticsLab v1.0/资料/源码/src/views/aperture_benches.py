"""Native optical benches for Chapter 6. Mask dimensions are enlarged on the table."""
import numpy as np

from ..experiments.aperture_studio import RGB_WAVES, WIRES_UM, open_zones, zone_radii


AXIS = 1.24


def _handle(s, key, point, derivative, label):
    s.scene.setdefault('handles', []).append((key, tuple(point), tuple(derivative)))
    s.part('marker', point, label, radius=.047, tone='#dadcde')


def _mask(s, pos, label, transmission, width=1.48):
    # Warm grey for transmitted areas, a cool dark mask for the opaque areas.
    dark = np.array([31, 34, 37])
    light = np.array([220, 224, 220])
    texture = np.asarray(dark+(light-dark)*transmission[::-1, :, None], dtype=np.uint8)
    s.part('slit', (pos, 0, AXIS), label, texture=texture, width=width, height=width)


def _mounted_screen(s, v, screen, panel, label, width, height, key, scale):
    s.screen((screen, 0, AXIS), panel, label, width=width, height=height)
    _handle(s, key, (screen, width/2+.09, AXIS-height/2), (scale, 0, 0), '屏距滑座')


def _mask_grid(size=201):
    axis = np.linspace(-1., 1., size)
    return axis[None, :], axis[:, None]


def pinhole(s, v, result):
    source = -1.32 - .0025*v['obj']
    aperture = -.32
    screen = .85+.012*v['z']
    s.screen((source, 0, AXIS), result.panels[1], '背照蜡烛与线靶', width=1.48, height=1.184, yaw=180)
    _handle(s, 'obj', (source, -.82, AXIS-.51), (-.0025, 0, 0), '物面滑座')
    x, y = _mask_grid()
    diameter = .12+.73*v['d']
    _mask(s, aperture, '可更换针孔片', np.hypot(x, y) < diameter/2)
    _handle(s, 'd', (aperture-.08, -diameter*.27, AXIS), (0, -.73*.27, 0), '孔径边缘')
    _mounted_screen(s, v, screen, result.panels[0], '暗箱成像屏', 2.24, 1.60, 'z', .012)
    # Construction rays from the two ends of the target, crossing at the pinhole.
    # The drawing is longitudinally compressed; both dimensions are explicitly magnified.
    for sign in (-1, 1):
        start = (source+.04, sign*.19, AXIS+sign*.44)
        end = (screen-.03, -sign*.19*v['z']/v['obj']*3, AXIS-sign*.44*v['z']/v['obj']*3)
        s.path([start, (aperture, 0, AXIS), end], '#dac68a', power=.76, width=1.6)
    s.beam((aperture+.05, 0, AXIS), (screen-.04, 0, AXIS), .19, radius=.024, spread=.25)
    return '主光线在针孔处交叉。拖动物面、孔缘或接收屏，观察物像倒置与三线靶清晰度。孔径与横向尺寸放大显示。'


def babinet(s, v, result):
    aperture = -.38
    source = (-2.92, 0, AXIS)
    s.part('laser', source, '单色光源')
    s.part('lens', -1.70, '扩束准直镜', radius=.31)
    s.beam(source, (-1.70, 0, AXIS), radius=.035)
    s.beam((-1.70, 0, AXIS), (aperture-.08, 0, AXIS), radius=.095, spread=.13)
    mode = int(v['mode'])
    x, y = _mask_grid()
    if mode < 2:
        radius = v['radius']*.88
        hole = np.hypot(x, y) <= radius
        _mask(s, aperture, ('不透明圆盘', '互补圆孔')[mode], ~hole if mode == 0 else hole)
        _handle(s, 'radius', (aperture-.077, radius*.54, AXIS), (0, .88*.54, 0), '圆形边界')
        screen = 1.08 + .006*v['z']
        _mounted_screen(s, v, screen, result.panels[0], '菲涅耳观察屏', 1.62, 1.62, 'z', .006)
        for side in (-1,1):
            a = (aperture+.045, side*radius*.54, AXIS)
            s.path([a, (screen-.025, 0, AXIS)], s.colour, power=.7, width=1)
        return '屏面使用圆形衍射积分。扳动圆形边界改变半径，沿轴移动屏幕，追踪中心点与周围暗环。'
    half = WIRES_UM[int(v['sample'])]*.001
    slit = np.broadcast_to(abs(x)<half, (y.size, x.size))
    _mask(s, aperture, ('狭缝样片', '互补细丝')[mode-2], slit if mode == 2 else ~slit)
    lens = .22
    screen = lens+.0064*v['f']+.90
    s.part('lens', (lens, 0, AXIS), '傅里叶透镜', radius=.46)
    s.beam((aperture+.07, 0, AXIS), (lens-.05, 0, AXIS), .37, radius=.06)
    for lateral in (-.2,.2):
        s.path([(lens, lateral, AXIS), (screen-.04, 0, AXIS)], s.colour, power=.61, width=1.2)
    _mounted_screen(s, v, screen, result.panels[0], '焦面毫米标尺', 2.68, .67, 'f', .0064)
    if v['stop']:
        s.path([(screen-.07, 0, AXIS-.22), (screen-.07, 0, AXIS+.22)], '#87817e', width=2.2)
    for key, sign in (('a', 1), ('b', -1)):
        lateral = -v[key]*2.68/24
        ztip = AXIS+sign*.34
        s.path([(screen-.035, lateral, ztip), (screen-.035, lateral, ztip-sign*.13)], '#eeeeee', width=1.7)
        _handle(s, key, (screen-.04, lateral, ztip), (0, -2.68/24, 0), '游标 '+key.upper())
    return '观察屏固定在透镜后焦面。拖动两个标尺游标瞄准左右同一级暗纹，插入挡片可以截去中央直射光。'


def zones(s, v, result):
    pos = -.62
    source = (-2.94, 0, AXIS)
    s.part('source' if v['illum'] else 'laser', source, '三线合束光源' if v['illum'] else '单色光源')
    s.part('lens', -1.77, '扩束准直镜', radius=.33)
    s.beam(source, (-1.77, 0, AXIS), radius=.04)
    s.beam((-1.77, 0, AXIS), (pos-.06, 0, AXIS), radius=.13, spread=.17)
    x, y = _mask_grid(263)
    radii = zone_radii(v['design'], v['focus'])
    # Fix the mask mount scale across designs so the physical radii visibly change.
    radial = np.hypot(x,y)*1.25
    opened = np.r_[open_zones(v), False]
    _mask(s, pos, '可重构振幅波带片', opened[np.searchsorted(radii[1:], radial)], width=1.68)
    screen = .60+.0067*v['z']
    _mounted_screen(s, v, screen, result.panels[0], '轴向扫描接收屏', 1.42, 1.42, 'z', .0067)
    # Actual axial scan and receiver texture show focus. Decorative focus guides
    # only apply to a regular alternating plate and to the selected wavelengths.
    if np.array_equal(opened[:-1], np.arange(8)%2 == 0) or np.array_equal(opened[:-1], np.arange(8)%2 == 1):
        wavelengths = RGB_WAVES if v['illum'] else (v['w'],)
        colours = ('#ee6467','#6de192','#668dfd') if v['illum'] else (s.colour,)
        for wavelength, colour in zip(wavelengths, colours):
            focal_pos = .60+.0067*v['focus']*v['design']/wavelength
            s.path([(pos+.06, .22, AXIS+.26), (focal_pos, 0, AXIS),
                    (pos+.06, -.22, AXIS-.26)], colour, power=.44, width=1.05)
    return '白环透光、暗环遮挡。移动标尺上的接收屏寻找焦点，修改设计焦距或设计波长后，在同一安装框里比较环半径。'


SCENES = {'pinhole':pinhole, 'babinet':babinet, 'zones':zones}
