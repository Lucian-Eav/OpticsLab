"""First-order geometry shared by the wave bench and applied optics."""

from __future__ import annotations

import math
from dataclasses import dataclass

from .axis_model import Bench


@dataclass(frozen=True)
class ParaxialImage:
    """Ray (y in mm, θ in rad), reference plane just after the last thin lens."""

    object_z: float
    last_lens_z: float
    camera_z: float | None
    lens_count: int
    a: float
    b: float
    c: float
    d: float
    image_z: float | None
    magnification: float | None
    efl: float | None


class GeometryError(ValueError):
    """The selected path cannot supply an object-to-image conjugate."""


def paraxial_image(bench: Bench, camera_id: str | None = None) -> ParaxialImage:
    """Compute (-B/D, 1/D) after the last lens and EFL=-1/C in air.

    A specified camera terminates the optical train. By default the furthest
    downstream camera is used, or the end of the bench if there are no cameras.
    The last explicit upstream object defines the conjugate plane. Stops and
    polarization/diffraction elements have no first-order refracting power.
    """
    path = tuple(bench.ordered())
    cameras = [i for i, item in enumerate(path) if item.kind == "camera"]
    camera_z = None
    if camera_id is not None:
        cameras = [i for i in cameras if path[i].id == camera_id]
        if not cameras:
            raise GeometryError("所选相机不在光具座上。")
    if cameras:
        stop = cameras[-1]
        camera_z = path[stop].z_mm
        path = path[:stop]
    object_indices = [i for i, item in enumerate(path) if item.kind == "object"]
    if not object_indices:
        raise GeometryError("在待分析的透镜之前放置一个物体，可计算其共轭像面。")
    object_index = object_indices[-1]
    object_z = path[object_index].z_mm
    lenses = [item for item in path[object_index + 1:] if item.kind == "lens"]
    if not lenses:
        raise GeometryError("所选光路在物体之后没有透镜。")

    a, b, c, d = 1.0, 0.0, 0.0, 1.0
    previous_z = object_z
    # Cancellation scales retain a finite, very weak single lens as powered.
    power_scale = angle_scale = 0.0
    for lens in lenses:
        distance = lens.z_mm - previous_z
        f = float(lens.params["f_mm"])
        if not math.isfinite(f) or f == 0:
            raise GeometryError("透镜焦距必须是非零有限值。")
        a, b = a + distance * c, b + distance * d  # free space
        power_scale = abs(c) + abs(a / f)
        angle_scale = abs(d) + abs(b / f)
        c, d = c - a / f, d - b / f  # thin lens
        previous_z = lens.z_mm
    at_infinity = abs(d) <= 1e-13 * angle_scale
    afocal = abs(c) <= 1e-13 * power_scale
    return ParaxialImage(
        object_z, previous_z, camera_z, len(lenses), a, b, c, d,
        None if at_infinity else previous_z - b / d,
        None if at_infinity else 1.0 / d,
        None if afocal else -1.0 / c,
    )


def focus_image(bench: Bench, camera_id: str | None = None) -> tuple[float, float] | None:
    """Return (absolute conjugate z in mm, signed lateral M), including virtual images."""
    try:
        image = paraxial_image(bench, camera_id)
    except GeometryError:
        return None
    if image.image_z is None or image.magnification is None:
        return None
    return image.image_z, image.magnification
