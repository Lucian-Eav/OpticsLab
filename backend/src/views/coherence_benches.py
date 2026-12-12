"""Native optical benches for double-slit polarimetry and fringe localization."""
import numpy as np

from ..experiments.coherence_workshop import FOCAL, slit_terms


AXIS = 1.25
SILVER = "#dbe3e5"


def _point(xy, z=AXIS):
    return (*xy, z)


def _handle(s, key, point, delta):
    s.scene.setdefault("handles", []).append((key, tuple(point), tuple(delta)))


def _marker(s, point, label="", radius=.051):
    s.part("marker", point, label, radius=radius, tone=SILVER)


def _dashed(s, a, b):
    a, b = np.array(a), np.array(b)
    for t in np.linspace(0, .94, 10):
        s.path([_point(a + t*(b-a)), _point(a + (t+.045)*(b-a))], "#aeb9be", width=1.1)


def _rotator(s, centre, radius, angle, key, label):
    s.part("polarizer", centre, label, radius=radius, angle=angle)
    a = np.radians(angle)
    axis = np.array([0., np.cos(a), np.sin(a)])
    front = np.array(centre) - [.10, 0, 0]
    s.path([front - .84*radius*axis, front + .84*radius*axis], SILVER, width=1.5)
    point = front + (radius+.055)*axis
    _marker(s, point)
    _handle(s, key, point, np.pi/180*(radius+.055)*np.array([0, -np.sin(a), np.cos(a)]))


def youngpol(s, v, result):
    slit, ring_x, screen = -1.96, -.72, 2.65
    gap = .99
    s.part("laser", -3.20, "45° 线偏振光源")
    s.part("slit", slit, "双缝片", count=2, gap=gap, opening=.08, width=1.65, height=1.23)
    s.beam(-3.20, slit, radius=.04, spread=.32)
    powers = slit_terms(v)[:2]
    for i, sign in enumerate((1, -1)):
        y = sign * gap / 2
        key = ("p1", "p2")[i]
        centre = (ring_x, y, AXIS)
        _rotator(s, centre, .27, v[key], key, ("缝一偏振片", "缝二偏振片")[i])
        blocked = v["shutter"] == i+1
        if blocked:
            # Opaque mask over the selected slit.
            s.part("slit", (slit-.08, y, AXIS), "遮光片", width=.33, height=.50,
                   texture=np.zeros((6, 6, 3), dtype=np.uint8))
        else:
            s.beam((slit+.03, y, AXIS), centre, radius=.035)
            middle = (.81, y*.52, AXIS)
            intensity = float(np.cos(np.radians(v[key]-45))**2 * (v["ratio"] if i else 1))
            s.beam(centre, middle, intensity, radius=.028)
            s.beam(middle, screen, powers[i], radius=.031, spread=.16)
    if v["analyzer"]:
        _rotator(s, (.81, 0, AXIS), .51, v["axis"], "axis", "公共检偏器")
    width = 2.48
    s.screen(screen, result.panels[0], "双缝观察屏", width=width, height=1.04)
    y = -v["probe"] * width / 12.
    tip = (screen-.12, y, AXIS+.54)
    s.path([tip, (tip[0], y, AXIS+.05)], SILVER, width=1.6)
    _marker(s, tip, "测光游标")
    _handle(s, "probe", tip, (0, -width/12, 0))
    return "拖动偏振片边缘的旋钮设定透振轴，拖动屏顶游标测强度。缝距已放大。"


def _prism(s, vertices, label, **shape):
    vertices = np.array(vertices)
    centre = vertices.mean(axis=0)
    s.part("prism", _point(centre), label, polygon=tuple(map(tuple, vertices-centre)), **shape)


def _virtual_marker(s, virtual, hit, name):
    _marker(s, _point(virtual), name, radius=.052)
    _dashed(s, virtual, hit)


def _mirrors(s, v, end):
    source = np.array([-1.90, -.80])
    s.part("source", _point(source), "点光源", yaw=18, radius=.13)
    for sign in (-1, 1):
        # Trace the reflection from each front surface via its virtual image.
        # The small angle has been enlarged on the table.
        angle = -sign * .014 * v["angle"]
        tangent = np.array([np.cos(angle), np.sin(angle)])
        normal = np.array([-tangent[1], tangent[0]])
        image = source - 2 * normal * np.dot(source, normal)
        hit = image - (end-image) * np.dot(image, normal) / np.dot(end-image, normal)
        # Two plane mirrors meet along their near rims.
        s.part("mirror", _point(sign*.60*tangent), "双面镜 " + ("A" if sign < 0 else "B"),
               yaw=np.degrees(angle)+90, radius=.60)
        s.beam(_point(source), _point(hit), .65, radius=.024)
        s.beam(_point(hit), _point(end), .65, radius=.024)
        _virtual_marker(s, image, hit, "虚源 " + ("A" if sign < 0 else "B"))


def _biprism(s, v, end):
    source = np.array([-2.50, 0.])
    s.part("source", _point(source), "点光源", radius=.13)
    thickness = .17 + .035 * v["angle"]
    _prism(s, [(-.25, -.86), (-.25+thickness, 0), (-.25, .86)], "菲涅耳双棱镜", height=.85)
    for sign in (-1, 1):
        image = source + [0, sign * .10 * v["angle"]]
        hit = image + (-.25-image[0]) / (end[0]-image[0]) * (end-image)
        s.beam(_point(source), _point(hit), .65, radius=.027)
        s.beam(_point(hit), _point(end), .65, radius=.027)
        _virtual_marker(s, image, hit, "虚源 " + ("A" if sign < 0 else "B"))


def _lloyd(s, v, end):
    height = .94 * v["height"]
    source, image = np.array([-2.68, -height]), np.array([-2.68, height])
    s.part("source", _point(source), "实际点源", radius=.12)
    _handle(s, "height", _point(source), (0, -.94, 0))
    # The rear side of the coated mirror lies in +y. Draw its cross section
    # through the reflecting face to show where the screen meets the mirror.
    _prism(s, [(-1.28, 0), (end[0], 0), (end[0], .077), (-1.28, .077)], "洛埃镜",
           height=.52, tone="#859da5")
    s.path([_point((-1.28, 0), AXIS+.26), _point((end[0], 0), AXIS+.26)], SILVER, width=1.6)
    # Two rays go to the same point a little above the mirror edge.
    spot = end + np.array([np.sin(np.radians(v["tilt"])), -np.cos(np.radians(v["tilt"]))]) * (.52*height)
    hit = image + (spot-image) * (-image[1]) / (spot[1]-image[1])
    s.beam(_point(source), _point(spot), .63, radius=.026)
    s.beam(_point(source), _point(hit), .63, radius=.026)
    s.beam(_point(hit), _point(spot), .63, radius=.026)
    _virtual_marker(s, image, hit, "镜像虚源")


def virtual(s, v, result):
    mode = int(v["device"])
    along = np.array([1.90, -.80]) / np.hypot(1.90, .80) if mode == 0 else np.array([1., 0])
    normal = np.array([-along[1], along[0]])
    scale = .0018
    end = along * (1.24 + scale * v["distance"])
    (_mirrors, _biprism, _lloyd)[mode](s, v, end)
    theta = np.radians(v["tilt"])
    screen_direction = np.sin(theta)*along - np.cos(theta)*normal
    screen_normal = np.cos(theta)*along + np.sin(theta)*normal
    width = 2.36
    s.screen(_point(end), result.panels[0], "可转动观察屏", width=width, height=1.18,
             yaw=np.degrees(np.arctan2(screen_normal[1], screen_normal[0])))
    _handle(s, "distance", _point(end), _point(scale*along, 0))
    corner = _point(end + screen_direction*width*.5, AXIS+.60)
    _marker(s, corner, "屏倾角")
    _handle(s, "tilt", corner, _point(width*.5*np.pi/180*screen_normal, 0))
    return "虚线沿出射线反向延长。拖动屏中心可沿导轨移动，拖动屏角旋钮可倾斜观察面。台面角度与横向距离经放大。"


def localization(s, v, result):
    lens_x, scale = -.30, .029
    sample_x, split_x = lens_x - 2*FOCAL*scale, -1.94
    s.part("source", (split_x, -1.40, AXIS), "扩展光源", yaw=90, radius=.10 + v["source"]*.0025)
    s.part("splitter", split_x, "分光片", yaw=-45, width=.73, height=.70)
    s.beam((split_x, -1.4, AXIS), split_x, radius=.04, spread=.18)
    s.beam(split_x, sample_x, .52, radius=.055, spread=.20)
    if v["mode"] == 0:
        _prism(s, [(sample_x-.17,-.63), (sample_x+.08,-.63), (sample_x+.08,.63)],
               "空气劈尖", height=.73)
    else:
        s.part("sample", sample_x, "平行玻璃板", depth=.20, width=1.28, height=.75)
    s.part("lens", lens_x, "观察透镜", radius=.58)
    target = FOCAL * (2 if v["mode"] == 0 else 1)
    best_x = lens_x + target * scale
    end_x = lens_x + v["focus"] * scale
    # For each field point/direction draw two rays crossing in its true image.
    # The conjugate of an object at 2f has magnification −1.
    field = .18 if v["mode"] == 0 else .0035*v["source"]
    for sign in (-1, 1):
        image_y = sign * field
        for pupil_y in (-.34, .34):
            if v["mode"] == 0:
                object_y = -image_y
            else:
                object_y = pupil_y - 2*image_y
            slope = (image_y-pupil_y) / (best_x-lens_x)
            end_y = pupil_y + (end_x-lens_x)*slope
            s.beam((sample_x, object_y, AXIS), (lens_x, pupil_y, AXIS), .31, radius=.017)
            s.beam((lens_x, pupil_y, AXIS), (end_x, end_y, AXIS), .42, radius=.020)
    s.screen(end_x, result.panels[0], "导轨相机", width=2.00, height=1.05)
    foot = (end_x, -.43, .20)
    _marker(s, foot, "调焦滑块", .072)
    for py in (-.44, .44):
        s.path([(lens_x+.8, py, .08), (lens_x+3.55, py, .08)], SILVER, width=2.2)
    for point in (foot, (end_x, 0, AXIS)):
        _handle(s, "focus", point, (scale, 0, 0))
    return "沿导轨拖动相机观察两束光线的交点。扩展光源的角宽由光源控件设定，屏面按实际角分布积分。"


SCENES = {fn.__name__: fn for fn in (youngpol, virtual, localization)}
