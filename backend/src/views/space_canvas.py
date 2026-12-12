"""Orthographic, mouse-operated 3D optical table, painted with native Qt."""

import math
from functools import lru_cache

import numpy as np
from PyQt5.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen, QPolygonF
from PyQt5.QtWidgets import QSizePolicy, QWidget

from ..space_model import LABELS, frame
from ..space_instrument import CAMERA_DEPTH, CAMERA_RIM, holder_radius
from .style import ui_font


MIME = "application/x-opticslab-space-element"
UNIT = np.eye(3)
RING_ANGLE = np.arange(32) * (2 * math.pi / 32)
CIRCLE = np.column_stack((np.cos(RING_ANGLE), np.sin(RING_ANGLE)))
LIGHT = np.array((-0.35, -0.47, 0.81))


@lru_cache(maxsize=256)
def _pen(color, width):
    return QPen(QColor(color), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)


def _nice_step(minimum):
    decade = 10 ** math.floor(math.log10(max(minimum, 1e-9)))
    return next(n * decade for n in (1, 2, 5, 10) if n * decade >= minimum)


def _qpoints(rows):
    return QPolygonF([QPointF(float(x), float(y)) for x, y in rows])


def _shade(color, factor):
    c = QColor(color)
    c.setRgb(*[round(min(255, val * factor)) for val in (c.red(), c.green(), c.blue())],
             c.alpha())
    return c.name(QColor.HexArgb)


def _ring(c, u, v, radius):
    return c + radius * (CIRCLE[:, :1] * u + CIRCLE[:, 1:] * v)


class _Mesh:
    """Small planar faces, with their world coordinates retained between repaints."""

    def __init__(self):
        self.parts = []
        self.clouds = []

    def part(self, points, fill=None, edge=None, width=1, closed=True):
        self.parts.append((np.asarray(points), fill, edge, width, closed))

    def tube(self, c, u, v, n, r, start, end, color, edge=None, inner=0):
        a = _ring(c + n * start, u, v, r)
        b = _ring(c + n * end, u, v, r)
        for i in range(0, 32, 2):
            j = (i + 2) % 32
            radial = u * CIRCLE[i + 1, 0] + v * CIRCLE[i + 1, 1]
            tint = _shade(color, .72 + .35 * (1 + np.dot(radial, LIGHT)))
            self.part([a[i], a[j], b[j], b[i]], tint)
        for rim, offset in ((a, start), (b, end)):
            if inner:
                hole = _ring(c + n * offset, u, v, inner)
                # A single polygon with a doubled bridge leaves the clear aperture open.
                self.part(np.vstack((rim, rim[:1], hole[:1], hole[:0:-1], hole[:1])),
                          color)
                self.part(hole, None, edge or color, .8)
            else:
                self.part(rim, color)
            if edge:
                self.part(rim, None, edge, .9)

    def box(self, center, u, v, n, half_sizes, color, edge):
        h, k, d = half_sizes
        face = np.array([-u*h-v*k, u*h-v*k, u*h+v*k, -u*h+v*k])
        a, b = center - n*d + face, center + n*d + face
        for row, normal in ((a, -n), (b, n)):
            self.part(row, _shade(color, .94 + .32 * np.dot(normal, LIGHT)), edge, .8)
        for i, normal in enumerate((-v, u, v, -u)):
            j = (i + 1) % 4
            self.part([a[i], a[j], b[j], b[i]],
                      _shade(color, .94 + .32 * np.dot(normal, LIGHT)), edge, .8)

    def finish_group(self):
        end = len(self.parts)
        start = self.clouds[-1][1] if self.clouds else 0
        if end > start:
            self.clouds.append((start, end))

    def prepare(self):
        self.finish_group()
        self.xyz = np.vstack([part[0] for part in self.parts])
        self.means = np.array([p[0].mean(axis=0) for p in self.parts])
        ends = np.cumsum([len(part[0]) for part in self.parts]).tolist()
        self.slices = list(zip([0, *ends[:-1]], ends))
        self.styles = [part[1:] for part in self.parts]
        self.part_groups = [slice(self.slices[a][0], self.slices[b-1][1]) for a, b in self.clouds]
        del self.parts
        return self


def _instrument(element):
    mesh = _Mesh()
    c = np.array(element.position, dtype=float)
    u, v, n = np.asarray(frame(element), dtype=float)
    kind, params = element.kind, element.params
    radius = max(.05, float(params.get("diameter_mm", 25.4)) / 2)
    x, y, z = UNIT
    mount_radius = min(11, max(6, radius * .72))
    if kind == "source":
        joint = c - 14*n
    elif kind in ("camera", "probe"):
        half = params['width_mm']/2 + (CAMERA_RIM if kind == 'camera' else 0)
        down = -z + n[2]*n
        # Intersection of the downward radial line with the square chassis.
        radial = down/max(abs(down@u), abs(down@v)) if np.linalg.norm(down) > .15 else u
        joint = c + (CAMERA_DEPTH*n/2 if kind == 'camera' else 0) + half*radial
    else:
        down = -z + n[2]*n
        radial = down / np.linalg.norm(down) if np.linalg.norm(down) > .15 else u
        outer = holder_radius(element, radius)
        joint = c + radial*outer
    floor = joint - joint[2]*z
    if joint[2] > 4:
        mesh.tube(floor, x, y, z, mount_radius, 0, 2.8, "#364153", "#536174")
        mesh.tube(floor, x, y, z, 2, 2.8, joint[2], "#657688")
        if joint[2] > 13:
            mesh.tube(floor, x, y, z, 3, 3, joint[2]*.48, "#465464", "#687587")
        mesh.finish_group()

    if kind == "source":
        mesh.box(c - 14*n, u, v, n, (7.5, 6.8, 10), "#355360", "#647f89")
        for offset in (-21, -17, -13, -9):
            mesh.part([c+n*offset-u*5+v*6.9, c+n*offset+u*5+v*6.9],
                      None, "#132d37", 1.8, False)
        mesh.tube(c, u, v, n, 5.5, -4.5, -.25, "#496773", "#97b6bf")
        mesh.part(_ring(c, u, v, 3), "#61e4d0", "#d0fff3")
    elif kind == "probe":
        half = params["width_mm"]/2
        corners = [c+half*(a*u+b*v) for a,b in ((-1,-1),(1,-1),(1,1),(-1,1))]
        mesh.part(corners, "#283b7582", "#9fc8d7", 1.4)
    elif kind in ("ring_chip", "directional_coupler"):
        spacing = params["port_spacing_mm"]
        mesh.box(c+.5*spacing*u, u, v, n, (.5*spacing+2.5, 3, 6), "#444555", "#bcb0cc")
        for offset in (0, spacing):
            mesh.part([c+offset*u+3*v-5*n,c+offset*u+3*v+5*n],None,"#c3bdd1",1.3,False)
        if kind == "ring_chip":
            mesh.part(_ring(c+.5*spacing*u+3.1*v, u, n, min(4.,spacing*.4)),None,"#c3bdd1",1.,True)
    elif kind == "camera":
        width = max(.1, float(params.get("width_mm", 12)))
        height = max(.1, float(params.get("height_mm", width)))
        hw, hh = width / 2, height / 2
        # Front sensor is at c. Keep the housing just behind the coplanar
        # markings so depth sorting never draws a solid cover over the grid.
        mesh.box(c+(CAMERA_DEPTH+.10)*n/2, u, v, n,
                 (hw+CAMERA_RIM, hh+CAMERA_RIM, (CAMERA_DEPTH-.10)/2), "#585366", "#a69bb8")
        for line in (-.65, -.32, 0, .32, .65):
            rear = c + (CAMERA_DEPTH+.06)*n + line*hh*v
            mesh.part([rear-.74*hw*u, rear+.74*hw*u], None, "#282636", 1.2, False)
        mesh.part([c-u*hw-v*hh, c+u*hw-v*hh, c+u*hw+v*hh, c-u*hw+v*hh],
                  "#453d58", "#d6b1e4")
        for t in (-.5, 0, .5):
            mesh.part([c+u*hw*t-v*hh, c+u*hw*t+v*hh], None, "#9e86aa", .65, False)
            mesh.part([c+v*hh*t-u*hw, c+v*hh*t+u*hw], None, "#9e86aa", .65, False)
    elif kind in ("slit", "double_slit", "object"):
        side = holder_radius(element, radius)
        mesh.box(c, u, v, n, (side, side, .6), "#364052", "#98a4b8")
        for offset in (-.65, .65):
            face = c + offset*n
            if kind == "object":
                size, pattern = params["size_mm"], params["pattern"]
                if pattern == 0:
                    f = [(-.34,-.5), (-.34,.5), (.34,.5), (.34,.35), (-.19,.35),
                         (-.19,.13), (.17,.13), (.17,-.02), (-.19,-.02), (-.19,-.5)]
                    mesh.part([face+size*(p*u+q*v) for p,q in f], "#d7e8e5")
                elif pattern == 1:
                    for t in np.arange(-.4, .5, .2):
                        corners = [(t-.05,-.5),(t+.05,-.5),(t+.05,.5),(t-.05,.5)]
                        mesh.part([face+size*(p*u+q*v) for p,q in corners], "#d7e8e5")
                else:
                    mesh.part(_ring(face, u, v, size/2), "#d7e8e5")
            else:
                separation = params.get("spacing_mm", 0)/2
                for shift in ((0,) if kind == "slit" else (-separation, separation)):
                    half = params["width_mm"]/2
                    length = math.sqrt(max(0, radius**2-shift**2))
                    origin = face + shift*u
                    mesh.part([origin + i*half*u + j*length*v
                               for i,j in ((-1,-1),(1,-1),(1,1),(-1,1))],
                              "#d7e8e5", "#b2c5c2", .6)
    elif kind == "aperture":
        outer = holder_radius(element, radius)
        mesh.tube(c, u, v, n, outer, -.95, .95, "#384555", "#9aaabe", inner=radius)
    else:
        colors = {
            "lens": ("#975997af", "#ace6f8", "#407f99"),
            "mirror": ("#dd92aeb8", "#e7f4f5", "#607783"),
            "splitter": ("#806caaa0", "#abedda", "#53847b"),
            "phase_plate": ("#a08577ad", "#debbf1", "#806995"),
            "bandpass": ("#9063749e", "#c8b9e7", "#645f80"),
            "nd_filter": ("#bc393640", "#a49eae", "#514957"),
            "polarizer": ("#7c7a7481", "#d3c2de", "#655d71"),
            "waveplate": ("#7768849a", "#c6c7e2", "#645e85"),
            "film_stack": ("#8b899878", "#cfddbc", "#667e70"),
            "interface": ("#7d749caa", "#c9ecf1", "#527180"),
        }
        fill, rim, wall = colors.get(kind, colors["lens"])
        thick = max(.4, min(2, radius*.1))
        ring = _ring(c, u, v, radius)
        mesh.tube(c, u, v, n, holder_radius(element, radius), -thick, thick, wall, rim, inner=radius)
        mesh.part(ring, fill, rim, 1)
        if kind == "lens":
            # Two curved meridians show the bulging surfaces, including edge-on views.
            for sign in (-1, 1):
                t = np.linspace(0, math.pi, 20)
                arc = c + radius*(np.cos(t)[:, None]*v + .26*sign*np.sin(t)[:, None]*n)
                mesh.part(arc, None, "#a2d5e8", .95, False)
        elif kind in ("grating", "polarizer", "waveplate"):
            angle = math.radians(params.get("axis_deg", 0))
            axis = (u*math.cos(angle)+v*math.sin(angle)) if kind != "grating" else v
            lateral = np.cross(n, axis)
            offsets = np.linspace(-.8,.8,9) if kind == "grating" else (-.35, 0, .35) if kind=="polarizer" else (0,)
            for t in offsets:
                center = c + radius*t*lateral
                h = radius*math.sqrt(1-t*t)
                mesh.part([center-h*axis,center+h*axis], None, rim, .9, False)
        elif kind in ("disk_stop", "zone_plate", "air_gap"):
            if kind == "disk_stop":
                mesh.part(_ring(c, u, v, params["stop_diameter_mm"]/2), "#22232a", "#a8a4b5")
            else:
                for fraction in (.32,.54,.71,.85):
                    mesh.part(_ring(c, u, v, radius*fraction), None, "#b9b6c7", .8, True)
        elif kind in ("phase_plate", "rotator", "film_stack"):
            for shift in (-.38, 0, .38):
                t = np.linspace(-.66, .66, 12)
                wave = c + radius*((shift+.09*np.sin(t*6))[:, None]*u + t[:, None]*v)
                mesh.part(wave, None, "#c3a8d7", .85, False)
        else:
            for shift in (-.28, -.03):
                diag = np.array([-.55, .46])
                mesh.part(c + radius*(diag[:, None]*u + (.6*diag+shift)[:, None]*v),
                          None, "#c4e7e1", .95, False)
    return mesh.prepare()


def _convex_polygon(points):
    # Only for pointer picking. Drop duplicate projected vertices before the hull.
    points = sorted(set(map(tuple, np.round(points, 2))))
    if len(points) < 3:
        return _qpoints(points)

    def half(ordered):
        chain = []
        for p in ordered:
            while len(chain) > 1:
                a, b = chain[-2:]
                if (b[0]-a[0])*(p[1]-a[1]) > (b[1]-a[1])*(p[0]-a[0]):
                    break
                chain.pop()
            chain.append(p)
        return chain

    return _qpoints(half(points)[:-1] + half(reversed(points))[:-1])


class SpaceCanvas(QWidget):
    selected = pyqtSignal(str)
    moved = pyqtSignal(str, object)
    placed = pyqtSignal(str, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.scene = None
        self.trace = None
        self.selected_id = None
        self._meshes = {}
        self._bounds = np.array([[-50, -75, 0], [150, 75, 42.]])
        self._azimuth, self._elevation = -65., 32.
        self._target = np.array([50., 0., 22.])
        self._span = 240.   # physical width or height across the shorter viewport side
        self._auto_fit = True
        self._gesture = None
        self._last_moved = None
        self._press = None
        self._hits = []
        self._drop_point = None
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMinimumSize(220, 180)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setAccessibleName("三维光学平台")
        self.setToolTip("拖动器件移动 XY；Shift 拖动器件调高度。拖动空白或右键旋转，"
                        "中键或 Shift 拖动空白平移，滚轮缩放，双击空白适配视图。")
        self._update_basis()

    def _update_basis(self):
        az, el = np.deg2rad((self._azimuth, self._elevation))
        self._right = np.array([-math.sin(az), math.cos(az), 0.])
        self._toward = np.array([math.cos(az)*math.cos(el), math.sin(az)*math.cos(el),
                                 math.sin(el)])
        self._up = np.cross(self._toward, self._right)
        self._basis = np.stack((self._right, -self._up), axis=1)

    @property
    def _scale(self):
        return min(self.width(), self.height()) / self._span

    def _origin(self):
        return np.array([self.width() / 2, self.height() / 2])

    def _screen(self, xyz):
        return (np.asarray(xyz) - self._target) @ self._basis * self._scale + self._origin()

    def _on_plane(self, pos, z):
        delta = (np.array((pos.x(), pos.y())) - self._origin()) / self._scale
        world = self._target + self._right*delta[0] - self._up*delta[1]
        return world + self._toward * ((z - world[2]) / self._toward[2])

    def set_scene(self, scene, selected_id=None, trace_result=None):
        fresh = self.scene is None
        self.scene, self.selected_id, self.trace = scene, selected_id, trace_result
        cache = {}
        for e in scene.elements:
            key = (e.kind, tuple(e.position), e.yaw_deg, e.pitch_deg, e.roll_deg,
                   tuple(e.params.items()))
            old = self._meshes.get(e.id)
            cache[e.id] = old if old and old[0] == key else (key, _instrument(e))
        self._meshes = cache
        if cache:
            xyz = np.vstack([entry[1].xyz for entry in cache.values()])
            self._bounds = np.stack((xyz.min(axis=0), xyz.max(axis=0)))
        else:
            self._bounds = np.array([[-50, -60, 0], [100, 60, 42.]])
        if fresh:
            self.fit_scene()
        self.update()

    def fit_scene(self):
        self._auto_fit = True
        if self._meshes:
            cloud = np.vstack([entry[1].xyz for entry in self._meshes.values()])
        else:
            cloud = self._bounds
        # Escaped rays have arbitrary drawn lengths. Frame the apparatus, including posts.
        center = (self._bounds[0] + self._bounds[1]) / 2
        projected = (cloud - center) @ self._basis
        lo, hi = projected.min(axis=0), projected.max(axis=0)
        middle = (lo + hi)/2
        self._target = center + middle[0]*self._right - middle[1]*self._up
        size = np.array([max(1, self.width()-85), max(1, self.height()-80)])
        self._span = max(65, min(self.width(), self.height()) *
                         np.max((hi-lo + 24) / size))
        self.update()

    def top_view(self):
        self._azimuth, self._elevation = -90., 90.
        self._update_basis()
        self.fit_scene()

    def resizeEvent(self, event):
        if self._auto_fit and self.scene is not None:
            self.fit_scene()
        super().resizeEvent(event)

    def _grid(self, painter):
        pad = max(27, .14 * max(self._bounds[1, :2] - self._bounds[0, :2]))
        step = _nice_step(18 / self._scale)
        lo = np.floor((self._bounds[0, :2] - pad)/step) * step
        hi = np.ceil((self._bounds[1, :2] + pad)/step) * step
        corners = [[lo[0], lo[1], 0], [hi[0], lo[1], 0],
                   [hi[0], hi[1], 0], [lo[0], hi[1], 0]]
        painter.setPen(_pen("#39414e", 1))
        painter.setBrush(QColor("#171e27"))
        painter.drawPolygon(_qpoints(self._screen(corners)))
        # Bound grid work to the visible area when the scene is large or zoomed in.
        visible = np.array([self._on_plane(QPointF(x, y), 0)[:2]
                            for x in (0, self.width()) for y in (0, self.height())])
        vmin = np.maximum(lo, visible.min(axis=0)-step)
        vmax = np.minimum(hi, visible.max(axis=0)+step)
        for index in (0, 1):
            start, end = math.ceil(vmin[index]/step), math.floor(vmax[index]/step)
            for i in range(start, end+1):
                a, b = [*lo, 0.], [*hi, 0.]
                a[index] = b[index] = i*step
                color = ("#71565b" if index == 1 else "#48675f") if i == 0 else (
                    "#36414e" if i % 5 == 0 else "#27323e")
                painter.setPen(_pen(color, 1 if i % 5 == 0 else .65))
                painter.drawPolyline(_qpoints(self._screen([a,b])))
        return step

    def _draw_parts(self, painter):
        queue, hits, labels = [], [], []
        for element in self.scene.elements if self.scene is not None else ():
            mesh = self._meshes[element.id][1]
            xy = self._screen(mesh.xyz)
            if ((xy.max(axis=0) < (0,0)).any() or
                    (xy.min(axis=0) > (self.width(), self.height())).any()):
                continue
            depths = mesh.means @ self._toward
            for i, (start, end) in enumerate(mesh.slices):
                queue.append((depths[i], "part", xy[start:end], mesh.styles[i]))
            for span in mesh.part_groups:
                group = xy[span]
                bounds = QRectF(QPointF(*group.min(axis=0)), QPointF(*group.max(axis=0)))
                hits.append((float(np.mean(mesh.xyz[span], axis=0) @ self._toward), element.id,
                             bounds.adjusted(-5, -5, 5, 5), group))
            labels.append((element, hits[-1][2]))

        segments = getattr(self.trace, "segments", ())
        for segment in segments:
            a, b = np.asarray(segment.start), np.asarray(segment.end)
            xy = self._screen([a, b])
            if ((xy.max(axis=0) < (0,0)).any() or
                    (xy.min(axis=0) > (self.width(), self.height())).any()):
                continue
            distance = np.linalg.norm(xy[1]-xy[0])
            count = min(36, max(1, math.ceil(distance/24)))
            points = np.linspace(xy[0], xy[1], count+1)
            depth = np.linspace(a @ self._toward, b @ self._toward, count+1)
            intensity = math.sqrt(min(1, max(0, segment.power)))
            for i in range(count):
                queue.append(((depth[i]+depth[i+1])/2, "beam", points[i:i+2], intensity))
            if distance > 42:
                mid = xy[0]+.55*(xy[1]-xy[0])
                direction = (xy[1]-xy[0])/distance
                side = np.array([-direction[1], direction[0]])
                points = [mid-3.8*direction+2.5*side, mid, mid-3.8*direction-2.5*side]
                queue.append((depth[0]+.55*(depth[-1]-depth[0])+.001, "arrow", points, intensity))
        queue.sort(key=lambda row: row[0])
        for _, kind, points, style in queue:
            polygon = _qpoints(points)
            if kind == "part":
                fill, edge, width, closed = style
                painter.setPen(_pen(edge, width) if edge else Qt.NoPen)
                painter.setBrush(QColor(fill) if fill else Qt.NoBrush)
                if closed:
                    painter.drawPolygon(polygon)
                else:
                    painter.drawPolyline(polygon)
            else:
                painter.setBrush(Qt.NoBrush)
                if kind == "beam":
                    painter.setPen(_pen("#254fe9d0", 5))
                    painter.drawPolyline(polygon)
                color = QColor(133, 255, 220, round(60+190*style)).name(QColor.HexArgb)
                painter.setPen(_pen(color, 1.35 if kind == "beam" else 1.5))
                painter.drawPolyline(polygon)
        self._hits = sorted(hits, reverse=True, key=lambda h: h[0])
        return labels

    def _annotations(self, painter, labels):
        painter.setFont(ui_font(11))
        fm = painter.fontMetrics()
        occupied = [QRectF(self.width()-84, 0, 84, 85), QRectF(0, self.height()-35, 125, 35)]
        for element, bounds in sorted(labels, key=lambda pair: pair[0].id != self.selected_id):
            active = element.id == self.selected_id
            if active:
                painter.setBrush(Qt.NoBrush)
                painter.setPen(_pen("#d5adf8", 1.35))
                for x, sx in ((bounds.left(), 1), (bounds.right(), -1)):
                    for y, sy in ((bounds.top(), 1), (bounds.bottom(), -1)):
                        painter.drawPolyline(_qpoints([(x+sx*5,y), (x,y), (x,y+sy*5)]))
            text = LABELS[element.kind]
            text = fm.elidedText(text, Qt.ElideRight, 112)
            w = fm.horizontalAdvance(text)+12
            proposals = [QRectF(bounds.center().x()-w/2, bounds.top()-23, w, 19),
                         QRectF(bounds.right()+3, bounds.top()-5, w, 19),
                         QRectF(bounds.left()-w-3, bounds.top()-5, w, 19)]
            for rect in proposals:
                if (not QRectF(self.rect()).contains(rect) or
                        any(r.intersects(rect) for r in occupied)):
                    continue
                occupied.append(rect.adjusted(-2, -2, 2, 2))
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor("#e02c263a" if active else "#c4141921"))
                painter.drawRoundedRect(rect, 4, 4)
                painter.setPen(QColor("#e4cefa" if active else "#b8c5d2"))
                painter.drawText(rect, Qt.AlignCenter, text)
                break

    def _hud(self, painter, step):
        painter.setFont(ui_font(11, QFont.DemiBold))
        center = np.array([self.width()-46., 46.])
        painter.setPen(_pen("#39424e", 1))
        painter.setBrush(QColor("#e1182029"))
        painter.drawEllipse(QPointF(*center), 30, 30)
        for i in np.argsort(self._toward):
            delta = self._basis[i]*17
            c = ("#f3a9a7", "#87d9bf", "#95bdf6")[i]
            painter.setPen(_pen(c, 1.55))
            painter.drawLine(QPointF(*center), QPointF(*(center+delta)))
            if np.linalg.norm(delta) < 2:
                painter.setBrush(QColor(c))
                painter.drawEllipse(QPointF(*center), 2, 2)
                painter.drawText(QRectF(center[0]-14, center[1]+1, 10, 14),
                                 Qt.AlignCenter, "XYZ"[i])
                continue
            pos = center + delta*1.35
            painter.drawText(QRectF(pos[0]-5, pos[1]-7, 10, 14), Qt.AlignCenter, "XYZ"[i])
        painter.setFont(ui_font(11))
        length = step*self._scale
        y = self.height()-14
        painter.setPen(_pen("#a9b7c6", 1))
        painter.drawPolyline(_qpoints([(13,y-3), (13,y), (13+length,y), (13+length,y-3)]))
        painter.drawText(QPointF(19+length, y+3), f"{step:g} mm")
        if self.trace is not None and self.width() > 310:
            text = "几何引导光线"
            w = painter.fontMetrics().horizontalAdvance(text)
            painter.setPen(_pen("#8de9cf", 1.7))
            painter.drawLine(QPointF(self.width()-w-38,y), QPointF(self.width()-w-20,y))
            painter.setPen(QColor("#bfccd5"))
            painter.drawText(QPointF(self.width()-12-w, y+4), text)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        grad = QLinearGradient(0, 0, 0, self.height())
        grad.setColorAt(0, QColor("#11151d"))
        grad.setColorAt(1, QColor("#0c1118"))
        painter.fillRect(self.rect(), grad)
        step = self._grid(painter)
        labels = self._draw_parts(painter)
        self._annotations(painter, labels)
        if self._drop_point is not None:
            xy = self._screen(self._drop_point)
            foot = self._screen((*self._drop_point[:2], 0))
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor("#cba9ef"), 1, Qt.DashLine))
            painter.drawLine(QPointF(*xy), QPointF(*foot))
            painter.setPen(_pen("#dec2ff", 1.5))
            painter.drawEllipse(QPointF(*xy), 6, 6)
        self._hud(painter, step)
        painter.end()

    def _hit(self, pos):
        for _, eid, bounds, points in self._hits:
            if eid in self._meshes and bounds.contains(pos):
                if min(bounds.width(), bounds.height()) < 18:
                    return eid
                hull = _convex_polygon(points)
                if hull.containsPoint(pos, Qt.OddEvenFill):
                    return eid
                if (pos - hull.boundingRect().center()).manhattanLength() <= 7:
                    return eid
        return None

    def mousePressEvent(self, event):
        pos = event.localPos()
        button = event.button()
        if button not in (Qt.LeftButton, Qt.MiddleButton, Qt.RightButton):
            return super().mousePressEvent(event)
        self.setFocus(Qt.MouseFocusReason)
        self._press = pos
        target = self._hit(pos) if button == Qt.LeftButton else None
        shift = bool(event.modifiers() & Qt.ShiftModifier)
        if target:
            element = next(e for e in self.scene.elements if e.id == target)
            self._gesture = ("height" if shift else "move", target, np.array(element.position))
            self._last_moved = tuple(element.position)
            self.selected_id = target
            self.selected.emit(target)
            self.update()
        elif button == Qt.MiddleButton or (button == Qt.LeftButton and shift):
            self._gesture = ("pan", self._target.copy())
        else:
            self._gesture = ("orbit", self._azimuth, self._elevation)
        self.setCursor(Qt.ClosedHandCursor)
        event.accept()

    def _drag(self, pos):
        kind, *args = self._gesture
        dx, dy = pos.x()-self._press.x(), pos.y()-self._press.y()
        if abs(dx)+abs(dy) < 3:
            return
        self._auto_fit = False
        if kind == "orbit":
            self._azimuth = (args[0] - dx*.45) % 360
            self._elevation = float(np.clip(args[1] + dy*.35, 10, 90))
            self._update_basis()
        elif kind == "pan":
            self._target = args[0] + (-self._right*dx + self._up*dy)/self._scale
        else:
            eid, origin = args
            world = origin.astype(float)
            if kind == "height":
                # Almost overhead, retain a useful vertical drag even as Z foreshortens.
                world[2] -= dy / (self._scale * max(.45, self._up[2]))
            else:
                world += self._on_plane(pos, world[2]) - self._on_plane(self._press, world[2])
                world[2] = origin[2]
            world = np.clip(world, (-2000., -2000., 0.), (2000., 2000., 2000.))
            position = tuple(round(float(v), 3) for v in world)
            if position != self._last_moved:
                self._last_moved = position
                self.moved.emit(eid, position)
        self.update()

    def mouseMoveEvent(self, event):
        if self._gesture:
            self._drag(event.localPos())
        else:
            self.setCursor(Qt.OpenHandCursor if self._hit(event.localPos()) else Qt.ArrowCursor)
        event.accept()

    def mouseReleaseEvent(self, event):
        if self._gesture:
            self._drag(event.localPos())
            self._gesture = None
            self._press = None
            self.unsetCursor()
        event.accept()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton and self._hit(event.localPos()) is None:
            self._gesture = None
            self.unsetCursor()
            self.fit_scene()
        event.accept()

    def wheelEvent(self, event):
        delta = event.angleDelta().y() or event.pixelDelta().y()
        if delta:
            pos = event.posF()
            anchor = self._on_plane(pos, self._target[2])
            self._auto_fit = False
            self._span = float(np.clip(self._span * math.exp(-np.clip(delta/700, -4, 4)), 4, 1e6))
            self._target += anchor - self._on_plane(pos, self._target[2])
            self.update()
        event.accept()

    def _drop_kind(self, event):
        return bytes(event.mimeData().data(MIME)).decode("utf-8", errors="replace")

    def dragEnterEvent(self, event):
        if self._drop_kind(event) in LABELS:
            event.acceptProposedAction()

    def dragMoveEvent(self, event):
        if self._drop_kind(event) in LABELS:
            self._drop_point = self._on_plane(event.pos(), 42.)
            self.update()
            event.acceptProposedAction()

    def dragLeaveEvent(self, event):
        self._drop_point = None
        self.update()
        event.accept()

    def dropEvent(self, event):
        kind = self._drop_kind(event)
        self._drop_point = None
        if kind in LABELS:
            world = np.clip(self._on_plane(event.posF(), 42.), -2000., 2000.)
            self.placed.emit(kind, tuple(round(float(v), 3) for v in world))
            event.acceptProposedAction()
        self.update()
