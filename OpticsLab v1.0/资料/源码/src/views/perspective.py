"""Perspective projection shared by the tabletop and the polarization field."""
import math

import numpy as np


class Camera:
    def __init__(self, azimuth, elevation, zoom, width, height, *,
                 center=(0, 0, .67), span=(9.8, 4.55)):
        az, el = map(math.radians, (azimuth, elevation))
        self.eye = np.array(
            [math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el)]
        )
        self.right = np.array([-math.sin(az), math.cos(az), 0])
        self.up = np.cross(self.eye, self.right)
        self.center = np.asarray(center)
        self.scale = min(width / span[0], height / span[1]) * zoom
        self.size = np.array([width / 2, height * .51])

    def project(self, vertices):
        points = np.asarray(vertices, float) - self.center
        depth = points @ self.eye
        factor = self.scale / (1 - depth / 19)
        pos = np.stack((points @ self.right, -(points @ self.up)), axis=-1)
        return self.size + pos * factor[..., None], depth
