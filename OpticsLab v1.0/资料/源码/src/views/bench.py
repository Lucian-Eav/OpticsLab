"""A projected, depth-sorted optical tabletop drawn with Qt's raster backend.

Lengths here describe the apparatus model. Physical screen data and experimental
distances come from bench_scenes. Static lighting, meshes and the projected
image are cached; playing the light-path guide only moves small light markers.
"""

import math
import time
from functools import lru_cache

import numpy as np
from PyQt5.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import (
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
    QPen,
    QPolygonF,
    QTransform,
)
from PyQt5.QtWidgets import QWidget

from .bench_scenes import scene_for
from .bench_parts import part_surfaces, rgb_image
from .style import ui_font


def _color(value, alpha=255):
    c = QColor(value)
    c.setAlpha(max(0, min(255, int(alpha))))
    return c


@lru_cache(maxsize=256)
def _path_pens(hue, width, power):
    light = math.sqrt(max(0, min(1, power)))
    return tuple(QPen(_color(hue, alpha * light), width * weight, Qt.SolidLine, Qt.RoundCap)
                 for weight, alpha in ((1.9, 38), (1, 215)))


def _same_part(previous, current):
    """Compare all mesh inputs, including receiver pixels, without retaining past frames."""
    if previous.keys() != current.keys():
        return False
    return all(np.array_equal(value, previous[key]) if isinstance(value, np.ndarray)
               else value == previous[key] for key, value in current.items())


@lru_cache(maxsize=1)
def _table_texture():
    """Brushed anodised steel, countersunk holes and engraved edge markings."""
    w, h = 1100, 430
    rng = np.random.default_rng(747)
    y, x = np.mgrid[:h, :w]
    grain = rng.normal(0, 0.85, (h, w)) + rng.normal(0, 0.8, (h, 1))
    falloff = 14 * np.exp(-(((x / w - 0.42) / 0.6) ** 2) - ((y / h - 0.25) / 0.95) ** 2)
    base = np.clip(grain + falloff, -4, 18)
    texture = rgb_image(np.repeat((base + 40)[..., None], 3, axis=2))
    p = QPainter(texture)
    p.setRenderHint(QPainter.Antialiasing)
    for yy in range(21, h - 16, 29):
        for xx in range(20, w - 16, 29):
            p.setPen(Qt.NoPen)
            p.setBrush(_color("#898989", 135))
            p.drawEllipse(QRectF(xx - 3.8, yy - 3.1, 7.6, 7.1))
            p.setBrush(_color("#181818"))
            p.drawEllipse(QRectF(xx - 3.8, yy - 3.9, 7.5, 6.9))
            p.setBrush(_color("#090909"))
            p.drawEllipse(QRectF(xx - 2.35, yy - 2.4, 4.8, 4.55))
    p.setPen(QPen(_color("#b0b0b0", 115), 1))
    for xline in range(16, w - 16, 8):
        n = (xline - 16) // 8
        length = 9 if n % 10 == 0 else 5 if n % 5 == 0 else 2
        p.drawLine(xline, h - 4, xline, h - 4 - length)
    p.end()
    return texture


_COS = np.cos(np.arange(24) * 2 * math.pi / 24)
_SIN = np.sin(np.arange(24) * 2 * math.pi / 24)


def _polygon(coords):
    return QPolygonF([QPointF(float(x), float(y)) for x, y in coords])


def _paint_image(p, quad, image):
    w, h = image.width(), image.height()
    source = QPolygonF([QPointF(0, 0), QPointF(w, 0), QPointF(w, h), QPointF(0, h)])
    trans = QTransform()
    if QTransform.quadToQuad(source, quad, trans):
        p.save()
        p.setWorldTransform(trans, True)
        p.drawImage(QRectF(0, 0, w, h), image)
        p.restore()


class Camera:
    def __init__(self, azimuth, elevation, zoom, width, height):
        az, el = map(math.radians, (azimuth, elevation))
        self.eye = np.array(
            [math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el)]
        )
        self.right = np.array([-math.sin(az), math.cos(az), 0])
        self.up = np.cross(self.eye, self.right)
        self.center = np.array([0, 0, 0.67])
        self.scale = min(width / 9.8, height / 4.55) * zoom
        self.size = np.array([width / 2, height * 0.51])

    def project(self, vertices):
        points = np.asarray(vertices, float) - self.center
        depth = points @ self.eye
        factor = self.scale / (1 - depth / 19)
        pos = np.stack((points @ self.right, -(points @ self.up)), axis=-1)
        return self.size + pos * factor[..., None], depth


class BenchView(QWidget):
    """Native viewport. Drag to orbit, scroll to dolly, double-click to home."""

    parameterDragged = pyqtSignal(str, float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.scene = {}
        self.mesh = []
        self._parts = []
        self._projection = None
        self._table_frame = None
        self.key = None
        self._cache = None
        self._motion = []
        self._pressed = None
        self._drag = None
        self._params = {}
        self._phase = 0.0
        self._last_tick = time.monotonic()
        self.playing = True
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self._tick)
        self.setMinimumHeight(215)
        self.setCursor(Qt.OpenHandCursor)
        self.setAccessibleName("交互式三维光学实验台")
        self.reset_camera()

    def set_experiment(self, key, params, result):
        scene = scene_for(key, params, result)
        hue = scene.get("beam_color", "#ffffff")
        old_parts = self._parts if key == self.key and hue == self.scene.get("beam_color") else []
        parts = []
        for i, part in enumerate(scene["parts"]):
            if i < len(old_parts) and _same_part(old_parts[i][0], part):
                parts.append(old_parts[i])
            else:
                parts.append((part, part_surfaces(part, hue)))
        if len(parts) != len(self._parts) or any(a is not b for a, b in zip(parts, self._parts)):
            self._parts = parts
            self._pack_mesh()
            self._projection = None
        self.scene = scene
        self._params = params
        self.key = key
        self._cache = None
        self.update()
        self._sync_timer()

    def _pack_mesh(self):
        self.mesh = [surface for _, surfaces in self._parts for surface in surfaces]
        self._counts = np.fromiter((len(s.vertices) for s in self.mesh), int)
        self._offsets = np.r_[0, np.cumsum(self._counts)]
        self._vertices = np.concatenate([s.vertices for s in self.mesh])
        self._centers = (
            np.add.reduceat(self._vertices, self._offsets[:-1]) / self._counts[:, None]
        )
        self._normals = np.stack([s.normal for s in self.mesh])
        self._albedo = np.array([s.rgb for s in self.mesh])
        self._gloss = np.array([s.gloss for s in self.mesh])
        self._two_sided = np.array([s.double for s in self.mesh])

    def set_playing(self, playing):
        self.playing = bool(playing)
        self._sync_timer()
        self.update()

    def _sync_timer(self):
        if self.isVisible() and self.playing and self.scene:
            if not self.timer.isActive():
                self._last_tick = time.monotonic()
                self.timer.start()
        else:
            self.timer.stop()

    def _tick(self):
        now = time.monotonic()
        self._phase = (self._phase + min(0.15, now - self._last_tick) * 0.85) % 1000
        self._last_tick = now
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    def reset_camera(self):
        self.azimuth = -117.0
        self.elevation = 19.0
        self.zoom = 1.0
        self._cache = None
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._pressed = event.pos()
            self._drag = self.pick_handle(event.pos())
            self.setCursor(Qt.ClosedHandCursor)
            event.accept()
        else:
            super().mousePressEvent(event)

    def pick_handle(self, pos):
        """Use the local projected rail direction to move a part in physical units."""
        camera = Camera(self.azimuth, self.elevation, self.zoom, self.width(), self.height())
        point = np.array([pos.x(), pos.y()])
        nearest = 16.0
        selection = None
        for key, anchor, scale in self.scene.get("handles", []):
            anchor = np.asarray(anchor)
            axis = np.array([scale, 0, 0] if np.isscalar(scale) else scale, dtype=float)
            step = 0.05 / max(np.linalg.norm(axis), 1e-12)
            coords, _ = camera.project([anchor, anchor + axis * step])
            gap = np.linalg.norm(point - coords[0])
            direction = (coords[1] - coords[0]) / step
            if gap < nearest and np.linalg.norm(direction) > 1e-6:
                nearest = gap
                selection = key, self._params[key], direction
        return selection

    def mouseMoveEvent(self, event):
        if self._pressed is None:
            return
        delta = event.pos() - self._pressed
        if self._drag is not None:
            key, initial, direction = self._drag
            movement = np.dot([delta.x(), delta.y()], direction) / np.dot(direction, direction)
            self.parameterDragged.emit(key, initial + movement)
            event.accept()
            return
        self._pressed = event.pos()
        self.azimuth = (self.azimuth - delta.x() * 0.45) % 360
        self.elevation = float(np.clip(self.elevation + delta.y() * 0.32, 6, 76))
        self._cache = None
        self.update()

    def mouseReleaseEvent(self, event):
        self._pressed = None
        self._drag = None
        self.setCursor(Qt.OpenHandCursor)
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event):
        self.zoom = float(
            np.clip(self.zoom * 1.13 ** (event.angleDelta().y() / 120), 0.62, 2.6)
        )
        self._cache = None
        self.update()
        event.accept()

    def mouseDoubleClickEvent(self, event):
        self.reset_camera()
        super().mouseDoubleClickEvent(event)

    def resizeEvent(self, event):
        self._cache = None
        super().resizeEvent(event)

    def _table(self, p, camera):
        w, h = 5.1, 1.95
        corners = np.array([[-w, h, 0], [w, h, 0], [w, -h, 0], [-w, -h, 0]])
        top, _ = camera.project(corners)
        lower, _ = camera.project(corners - [0, 0, 0.21])
        # Draw the four edges, then cover inward-facing edges with the tabletop.
        for i in range(4):
            j = (i + 1) % 4
            poly = _polygon([top[i], top[j], lower[j], lower[i]])
            p.setPen(QPen(_color("#454545"), 0.7))
            p.setBrush(_color(["#242424", "#292929", "#393939", "#303030"][i]))
            p.drawPolygon(poly)
        _paint_image(p, _polygon(top), _table_texture())
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(_color("#909090", 130), 0.85))
        p.drawPolygon(_polygon(top))
        for part in self.scene.get("parts", []):
            x, y, _ = part["pos"]
            radius = 0.65 if part["kind"] == "laser" else 0.46
            for i in range(5):
                k = 1 - 0.12 * i
                pts = np.stack(
                    (
                        x - 0.1 + radius * k * _COS,
                        y + 0.13 + radius * k * 0.65 * _SIN,
                        np.full_like(_COS, 0.005),
                    ),
                    axis=1,
                )
                p.setPen(Qt.NoPen)
                p.setBrush(_color("#050505", 18))
                p.drawPolygon(_polygon(camera.project(pts)[0]))

    def _beam(self, p, coords, beam, camera):
        line = coords[1] - coords[0]
        length = float(np.linalg.norm(line))
        if length < 0.1:
            return
        power = float(np.clip(beam.get("power", 1), 0, 1))
        if power <= 0:
            return
        hue = beam.get("color", self.scene.get("beam_color", "#ffffff"))
        normal = np.array([-line[1], line[0]]) / length
        start = max(0.7, beam.get("radius", 0.022) * camera.scale)
        end = max(0.8, beam.get("spread", beam.get("radius", 0.022)) * camera.scale)
        # Layers give a smooth radial falloff without turning a laser into an opaque rod.
        p.setPen(Qt.NoPen)
        for width, alpha in [(1.35, 5), (1.02, 9), (0.73, 14), (0.44, 22), (0.18, 47)]:
            radius_a = start * width
            radius_b = end * width
            p.setBrush(_color(hue, alpha * math.sqrt(power)))
            p.drawPolygon(
                _polygon(
                    [
                        coords[0] + normal * radius_a,
                        coords[1] + normal * radius_b,
                        coords[1] - normal * radius_b,
                        coords[0] - normal * radius_a,
                    ]
                )
            )
        if end < 4 * start:
            p.setPen(
                QPen(_color(hue, 185 * math.sqrt(power)), 1, Qt.SolidLine, Qt.RoundCap)
            )
            p.drawLine(QPointF(*coords[0]), QPointF(*coords[1]))

    def _draw_static(self):
        w, h = self.width(), self.height()
        ratio = min(1.6, self.devicePixelRatioF())
        view = (self.azimuth, self.elevation, self.zoom, w, h, ratio)
        camera = Camera(*view[:5])
        shadows = tuple((part["pos"][:2], part["kind"] == "laser") for part, _ in self._parts)
        table_key = (view, shadows)
        hints = QPainter.Antialiasing | QPainter.SmoothPixmapTransform
        if self._table_frame is None or table_key != self._table_frame[0]:
            base = QImage(max(1, round(w * ratio)), max(1, round(h * ratio)), QImage.Format_RGB32)
            base.setDevicePixelRatio(ratio)
            base.fill(Qt.black)
            p = QPainter(base)
            p.setRenderHints(hints)
            self._table(p, camera)
            p.end()
            self._table_frame = (table_key, base)
        canvas = self._table_frame[1].copy()
        p = QPainter(canvas)
        p.setRenderHints(hints)
        if self._projection is None or self._projection[0] != view:
            faces, occluders = [], []
            if self.mesh:
                self._project_mesh(camera, faces, occluders)
            self._projection = (view, faces, occluders)
        _, faces, occluders = self._projection
        queue = faces.copy()  # moving curves share the same depth sort as stationary faces
        for beam in self.scene.get("beams", []):
            a, b = np.asarray(beam["a"], float), np.asarray(beam["b"], float)
            # Split the light into short elements so intervening optics correctly occlude it.
            divisions = max(1, int(np.linalg.norm(b - a) / 0.32))
            coords, depth = camera.project(np.linspace(a, b, divisions + 1))
            ra = beam.get("radius", 0.022)
            rb = beam.get("spread", ra)
            for i in range(divisions):
                seg = dict(
                    beam,
                    radius=ra + (rb - ra) * i / divisions,
                    spread=ra + (rb - ra) * (i + 1) / divisions,
                )
                queue.append(
                    ((depth[i] + depth[i + 1]) / 2, "beam", (coords[i : i + 2], seg))
                )
        for path in self.scene.get("paths", []):
            points = np.asarray(path["points"], float)
            if len(points) < 2 or path.get("power", 1) <= 0:
                continue
            coords, depth = camera.project(points)
            pens = _path_pens(path.get("color", "#ffffff"), path.get("width", 1.6),
                              path.get("power", 1))
            line = [QPointF(float(x), float(y)) for x, y in coords]
            # A track on a chip face must be painted after its substrate even
            # when its back half lies beyond the face's centroid in this view.
            substrate = next(
                (
                    part
                    for part in self.scene.get("parts", [])
                    if part["kind"] in ("chip", "ring")
                    and np.all(points[:, 2] >= part["pos"][2] - 0.002)
                ),
                None,
            )
            surface_order = None
            if substrate:
                cx, cy, cz = substrate["pos"]
                half_x = substrate.get("length", 3) * 0.5 + 0.08
                half_y = substrate.get("width", 1.7) * 0.5 + 0.08
                corners = [
                    (cx + sx * half_x, cy + sy * half_y, cz)
                    for sx in (-1, 1)
                    for sy in (-1, 1)
                ]
                surface_order = float(max(camera.project(corners)[1])) + 0.05
            for i in range(len(points) - 1):
                queue.append(
                    (
                        (
                            surface_order
                            if surface_order is not None
                            else (depth[i] + depth[i + 1]) / 2
                        ),
                        "path",
                        (line[i], line[i + 1], pens),
                    )
                )
        for _, mode, item in sorted(queue, key=lambda q: q[0]):
            if mode == "face":
                poly, col, image, reflective = item
                if image:
                    _paint_image(p, poly, image)
                else:
                    if poly.size() > 10:
                        brush = QLinearGradient(
                            poly.boundingRect().topLeft(),
                            poly.boundingRect().bottomRight(),
                        )
                        if reflective:
                            # Mirror faces reflect a broad light source against a dark room.
                            brush.setColorAt(0, col.darker(156))
                            brush.setColorAt(0.43, col.darker(110))
                            brush.setColorAt(0.51, col.lighter(148))
                            brush.setColorAt(0.63, col.lighter(114))
                            brush.setColorAt(1, col.darker(127))
                        else:
                            brush.setColorAt(0, col.lighter(113))
                            brush.setColorAt(1, col.darker(112))
                        p.setBrush(brush)
                    else:
                        p.setBrush(col)
                    p.setPen(Qt.NoPen if col.alpha() < 220 else QPen(col, 0.52))
                    p.drawPolygon(poly)
            elif mode == "beam":
                self._beam(p, *item, camera)
            else:
                start, end, pens = item
                for pen in pens:
                    p.setPen(pen)
                    p.drawLine(start, end)
        self._prepare_motion(camera, occluders)
        self._labels(p, camera)
        p.end()
        self._cache = canvas

    def _project_mesh(self, camera, queue, occluders):
        # Pack all vertices before an orbit, then project and light the complete
        # instrument set in one pass rather than once per machined face.
        light = np.array([-0.36, -0.63, 0.69])
        halfway = light + camera.eye
        halfway /= np.linalg.norm(halfway)
        facing = np.einsum(
            "ij,ij->i", self._normals, camera.eye * 19 + camera.center - self._centers
        )
        normals = self._normals * np.where(facing >= 0, 1, -1)[:, None]
        diffuse = np.maximum(0, normals @ light)
        specular = np.maximum(0, normals @ halfway) ** 20 * self._gloss
        # A second strip light picks out fine bevels on the far side of the holders.
        rim = np.maximum(0, normals @ np.array([0.62, 0.64, 0.45])) ** 6
        rgb = np.clip(
            self._albedo * (0.47 + 0.66 * diffuse[:, None])
            + (97 * specular + 28 * rim * self._gloss)[:, None],
            0,
            255,
        ).astype(int)
        coords, depth = camera.project(self._vertices)
        centers = np.add.reduceat(depth, self._offsets[:-1]) / self._counts
        for i in np.flatnonzero((facing >= 0) | self._two_sided):
            surf = self.mesh[i]
            poly = _polygon(coords[self._offsets[i] : self._offsets[i + 1]])
            col = QColor(*map(int, rgb[i]), surf.alpha)
            distance = centers[i]
            queue.append((distance, "face", (poly, col, surf.image, surf.reflective)))
            if surf.alpha >= 230:
                occluders.append((distance, poly.boundingRect(), poly))

    def _prepare_motion(self, camera, occluders):
        self._motion = []
        trajectories = []
        for beam in self.scene.get("beams", []):
            if beam.get("power", 1) > 0.025:
                trajectories.append(
                    (
                        [beam["a"], beam["b"]],
                        beam.get("color", self.scene.get("beam_color", "#ffffff")),
                    )
                )
        for path in self.scene.get("paths", []):
            if path.get("flow", False) and path.get("power", 1) > 0.025:
                trajectories.append((path["points"], path.get("color", "#ffffff")))
        for points, hue in trajectories:
            pts = np.asarray(points, float)
            lengths = np.r_[
                0.0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))
            ]
            if lengths[-1] < 1e-4:
                continue
            distances = np.linspace(
                0, lengths[-1], max(12, min(160, round(lengths[-1] * 20)))
            )
            sample = np.column_stack(
                [np.interp(distances, lengths, pts[:, axis]) for axis in range(3)]
            )
            coords, depth = camera.project(sample)
            visible = np.ones(len(coords), bool)
            # Clip propagation cues against equipment using precomputed projected faces.
            low, high = coords.min(axis=0), coords.max(axis=0)
            for d, rect, poly in occluders:
                if (
                    rect.right() < low[0]
                    or rect.left() > high[0]
                    or rect.bottom() < low[1]
                    or rect.top() > high[1]
                ):
                    continue
                candidates = np.nonzero(
                    visible
                    & (depth < d - 0.045)
                    & (coords[:, 0] >= rect.left())
                    & (coords[:, 0] <= rect.right())
                    & (coords[:, 1] >= rect.top())
                    & (coords[:, 1] <= rect.bottom())
                )[0]
                for i in candidates:
                    if poly.containsPoint(QPointF(*coords[i]), Qt.OddEvenFill):
                        visible[i] = False
            self._motion.append((distances, coords, visible, hue))

    def _labels(self, p, camera):
        f = ui_font(12)
        p.setFont(f)
        fm = p.fontMetrics()
        occupied = []
        labels = []
        for part in self.scene.get("parts", []):
            if not part.get("label"):
                continue
            pt = np.array(part["pos"], float)
            height = part.get("height", 0.8)
            pt[2] += (
                (0.5 * height + 0.12) if part["kind"] not in ("chip", "ring") else 0.10
            )
            xy, _ = camera.project(pt)
            labels.append((xy[0], xy[1], part["label"]))
        for x, y, text in sorted(labels):
            width = fm.horizontalAdvance(text) + 16
            if width > self.width() - 4:
                continue
            box = QRectF(
                min(max(5, x - width / 2), self.width() - width - 5),
                max(7, y - 24),
                width,
                20,
            )
            for _ in range(6):
                if not any(
                    box.adjusted(-3, -2, 3, 2).intersects(other) for other in occupied
                ):
                    break
                if box.top() >= 28:
                    box.translate(0, -22)
                else:
                    box.translate(0, 25)
                    box.translate(width * 0.3, 0)
            if any(box.intersects(other) for other in occupied):
                continue
            if box.right() > self.width() or box.bottom() > self.height() - 2:
                continue
            occupied.append(box)
            p.setPen(QPen(_color("#aaaaaa", 125), 0.8))
            p.drawLine(QPointF(x, y), QPointF(box.center().x(), box.bottom()))
            p.setBrush(_color("#080808", 215))
            p.setPen(QPen(_color("#787878", 125), 0.7))
            p.drawRoundedRect(box, 3, 3)
            p.setPen(_color("#ffffff"))
            p.drawText(box, Qt.AlignCenter, text)

    def paintEvent(self, event):
        if self._cache is None:
            self._draw_static()
        p = QPainter(self)
        p.drawImage(QPointF(0, 0), self._cache)
        p.setRenderHint(QPainter.Antialiasing)
        for distances, coords, visible, hue in self._motion:
            # Travel distance is illustrative. It does not represent optical phase or speed.
            spacing = 2.4
            for travel in np.arange(self._phase % spacing, distances[-1], spacing):
                i = int(np.searchsorted(distances, travel))
                if i <= 0 or i >= len(distances) or not (visible[i - 1] and visible[i]):
                    continue
                f = (travel - distances[i - 1]) / (distances[i] - distances[i - 1])
                x, y = coords[i - 1] + f * (coords[i] - coords[i - 1])
                p.setPen(Qt.NoPen)
                p.setBrush(_color(hue, 65))
                p.drawEllipse(QPointF(x, y), 3.1, 3.1)
                p.setBrush(_color(hue, 235))
                p.drawEllipse(QPointF(x, y), 1.45, 1.45)
        p.end()
