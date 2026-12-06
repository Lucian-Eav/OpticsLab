"""Prism tables for reflection phase, evanescent coupling and beam centroids."""
import numpy as np

from ..experiments.nearfield_lab import beam_profile, gap_field, gap_solution, jones_reflection


HEIGHT = 1.25


def _world(xy, z=HEIGHT):
    return (float(xy[0]), float(xy[1]), float(z))


def _yaw(direction):
    return float(np.degrees(np.arctan2(direction[1], direction[0])))


def _handle(scene, key, point, scale):
    scene.scene.setdefault("handles", []).append((key, tuple(point), tuple(scale)))


def _glass(scene, vertices, label):
    vertices = np.asarray(vertices)
    centre = vertices.mean(axis=0)
    scene.part("prism", _world(centre), label, height=.64,
               polygon=tuple(tuple(point) for point in vertices - centre))
    return centre


def _triangle(scene, centre, angle, label, upper=False):
    # A triangular prism with entrance and exit faces normal to the rays.
    # Changing the angle selects the corresponding prism cut on the table.
    half_length = min(1.15, 1.55 / np.tan(angle))
    thickness = half_length * np.tan(angle)
    outline = np.array([[-half_length, 0], [half_length, 0], [0, thickness if upper else -thickness]])
    return _glass(scene, centre + outline, label)


def _source(scene, hit, direction, distance, name):
    position = hit - distance * direction
    scene.part("laser", _world(position), name, yaw=_yaw(direction))
    scene.beam(_world(position), _world(hit), radius=.042)
    return position


def _receiver(scene, start, direction, length, power, label):
    end = start + length * direction
    scene.beam(_world(start), _world(end), power, radius=.047)
    scene.detector(_world(end), power, label, yaw=_yaw(direction), width=.65, height=.65)
    return end


def _frame(angle):
    rad = np.deg2rad(angle)
    return rad, np.array([np.sin(rad), np.cos(rad)]), np.array([np.sin(rad), -np.cos(rad)])


def tirpolar(s, v, r):
    angle, incoming, returning = _frame(v["angle"])
    if v["bounces"]:
        # Parallel TIR faces and normal entrance/exit faces of a Fresnel rhomb.
        depth = min(1.15, 2.25 / np.tan(angle))
        run = depth * np.tan(angle)
        tilt = .5 * depth / np.tan(angle)
        first = np.array([-.5 * run, depth / 2])
        second = np.array([.5 * run, -depth / 2])
        _glass(s, [(-run - tilt, depth / 2), (run - tilt, depth / 2),
                   (run + tilt, -depth / 2), (-run + tilt, -depth / 2)], "菲涅耳菱体")
        s.beam(_world(first), _world(second), radius=.044)
        origin, outgoing = second, incoming
    else:
        first = np.array([0., .4])
        _triangle(s, first, angle, "全反射棱镜")
        origin, outgoing = first, returning
    source = _source(s, first, incoming, 2.15, "线偏振光源")
    polarizer = source + .84 * incoming
    s.part("polarizer", _world(polarizer), "起偏器", yaw=_yaw(incoming), angle=v["mix"], radius=.33)
    # A real rotary handle follows the projected polarizer rim tangent.
    normal = np.array([-incoming[1], incoming[0], 0])
    vertical = np.array([0., 0., 1.])
    alpha = np.deg2rad(v["mix"])
    pointer = np.array(_world(polarizer)) + .36 * (np.cos(alpha) * vertical + np.sin(alpha) * normal)
    s.part("marker", pointer, "", radius=.049, tone="#dedede")
    _handle(s, "mix", pointer, .36 * np.pi / 180 * (-np.sin(alpha) * vertical + np.cos(alpha) * normal))
    end = _receiver(s, origin, outgoing, 2.05, 1, "偏振测量头")
    # Horizontal p and vertical s components in the output cross section.
    jones, _, _ = jones_reflection(v["angle"], v["mix"], 1 + int(v["bounces"]))
    basis = np.array([-outgoing[1], outgoing[0], 0])
    middle = np.array(_world(end - .66 * outgoing))
    es, ep = (jones[:, None] * np.exp(-1j * np.linspace(0, 2 * np.pi, 121))).real
    contour = middle + .50 * (es[:, None] * vertical + ep[:, None] * basis)
    s.path(contour, "#ffffff", width=1.7)
    instantaneous = (jones * np.exp(-1j * np.deg2rad(v["time"]))).real
    s.path([middle, middle + .50 * (instantaneous[0] * vertical + instantaneous[1] * basis)],
           "#dedede", width=1.3)
    return "白色轨迹为偏振测量头重建的电场端点　·　拖动起偏器边缘旋钮可改变 s、p 配比"


def ftir(s, v, r):
    angle, incoming, returning = _frame(v["angle"])
    base = np.array([-.2, .06])
    _triangle(s, base, angle, "入射棱镜")
    _source(s, base, incoming, 2.06, "准直光源")
    coupled = bool(v["mode"])
    gap = v["gap"] if coupled else None
    args = v["w"], v["angle"], int(v["pol"])
    _, reflection, transmission = gap_solution(*args, gap)
    _receiver(s, base, returning, 2.12, abs(reflection)**2, "反射功率计")
    # The enlarged gap occupies 1.1 table units per 1000 nm of normal depth.
    scale = .0011
    if coupled:
        top = base + [0, gap * scale]
        centre = _triangle(s, top, angle, "可移第二棱镜", upper=True)
        _handle(s, "gap", _world(centre), (0, scale, 0))
        _receiver(s, top, incoming, 1.90, abs(transmission)**2, "透射功率计")
        depth = np.linspace(0, gap, 101)
    else:
        tip = base + [0, v["probe"] * scale]
        head = tip + [-.66, 0]
        amp = np.exp(-v["probe"] / gap_solution(*args)[0])
        s.detector(_world(head), amp**2, "近场探针", yaw=180, width=.44, height=.44)
        s.path([_world(head), _world(tip)], "#cecece", width=1.6)
        s.part("marker", _world(tip), "", radius=.047, tone="#e4e4e4")
        for point in (head, tip):
            _handle(s, "probe", _world(point), (0, scale, 0))
        depth = np.linspace(0, 1000, 151)
    values = abs(gap_field(depth, *args, gap))
    s.path(np.column_stack((np.full_like(depth, base[0]), base[1] + scale * depth,
                            HEIGHT + .25 * values)), "#eeeeee", width=1.4)
    return "白线高度为场振幅　·　法向距离放大显示　·　" + ("拖动第二棱镜改变空气隙" if coupled else "拖动近场探针测量振幅")


def ghshift(s, v, r):
    angle, incoming, returning = _frame(v["angle"])
    # Point the receiver's sensitive face toward the initial bench camera.
    incoming[1] *= -1
    returning[1] *= -1
    origin = np.array([-.25, -.56])
    _triangle(s, origin, angle, "反射棱镜", upper=True)
    _source(s, origin, incoming, 2.15, "高斯光束")
    x, _, _, centroid, power, _ = beam_profile(v["w"], v["angle"], v["waist"], int(v["pol"]))
    # Show the lateral displacement enlarged. Independent camera data always
    # uses the calibrated µm coordinates of the interface-conjugate image plane.
    shift = min(.55, .23 * centroid)
    start = origin + np.array([shift, 0])
    end = origin + 2.4 * returning
    camera_width = 1.48
    horizontal = np.array([-returning[1], returning[0]])
    pixel_scale = camera_width / (x[-1] - x[0])
    lens = start + 1.13 * returning
    s.beam(_world(start), _world(lens), power, radius=.065)
    s.part("lens", _world(lens), "界面成像物镜", yaw=_yaw(returning), radius=.33)
    # The physical screen's texture runs from +local y to −local y.
    s.beam(_world(lens), _world(end - horizontal * (centroid * pixel_scale)), power, radius=.052)
    s.screen(_world(end), r.panels[0], "界面共轭像面", width=camera_width, height=.83,
             yaw=_yaw(returning))
    for u in np.linspace(.02, .92, 9):
        s.path([_world(origin + u * (end - origin)), _world(origin + (u + .043) * (end - origin))],
               "#a5a5a5", width=1.05)
    for key, sign in (("a", 1), ("b", -1)):
        point = end - horizontal * pixel_scale * v[key] - .042 * returning
        tip = _world(point, HEIGHT + sign * .42)
        s.path([tip, _world(point, HEIGHT + sign * .17)], "#dedede", width=1.2)
        s.part("marker", tip, "游标 " + key.upper(), radius=.055, tone="#ededed")
        _handle(s, key, tip, (*(-horizontal * pixel_scale), 0))
    return "虚线为几何参考方向　·　界面处的位移已放大　·　像面双游标按定量图的微米坐标标定"


SCENES = {fn.__name__: fn for fn in (tirpolar, ftir, ghshift)}
