"""Fresnel scattering and paraxial Gaussian refraction at lossless planar boundaries."""
from dataclasses import dataclass

import numpy as np

from .space_model import frame


@dataclass(frozen=True)
class FresnelBranch:
    direction: np.ndarray
    medium: float
    s_axis: np.ndarray
    initial_p: np.ndarray
    final_p: np.ndarray
    s_gain: complex
    p_gain: complex
    reflected: bool
    stretch: float  # tangential width after/before, in planes normal to each ray

    def field(self, vector):
        return (self.s_axis * (self.s_gain * np.dot(self.s_axis, vector))
                + self.final_p * (self.p_gain * np.dot(self.initial_p, vector)))


def scatter(optic, direction):
    """Return incident index and propagating branches. Field gains are flux normalized."""
    u, _, normal = frame(optic)
    n1, n2 = optic.params["n_front"], optic.params["n_back"]
    cosine = float(np.clip(direction @ normal, -1., 1.))
    if cosine < 0:
        n1, n2, normal, cosine = n2, n1, -normal, -cosine
    tangent = direction - cosine*normal
    sine = np.linalg.norm(tangent)
    s = np.cross(normal, direction)/sine if sine > 1e-12 else u
    p = np.cross(s, direction)
    if n1 == n2:
        return n1, (FresnelBranch(direction, n2, s, p, p, 1., 1., False, 1.),)
    sin_t = (n1/n2)*sine
    cos_t = np.sqrt(complex(1.-sin_t**2))
    if abs(1.-sin_t) <= 16*np.finfo(float).eps:
        cos_t = 0.j  # the exactly grazing transmitted wave carries zero normal flux
    den_s = n1*cosine + n2*cos_t
    den_p = n2*cosine + n1*cos_t
    rs = (n1*cosine - n2*cos_t)/den_s
    rp = (n2*cosine - n1*cos_t)/den_p
    if abs(rp) < 8*np.finfo(float).eps:
        rp = 0.j
    reflected = direction - 2*cosine*normal
    r = FresnelBranch(reflected, n1, s, p, np.cross(s, reflected), rs, rp, True, 1.)
    if cos_t.real <= 0:
        return n1, (r,)
    transmitted = (n1/n2)*tangent + cos_t.real*normal
    norm = 2*np.sqrt(n1*cosine*n2*cos_t.real)
    t = FresnelBranch(transmitted, n2, s, p, np.cross(s, transmitted),
                      norm/den_s, norm/den_p, False, cos_t.real/cosine)
    return n1, (r, t)


@dataclass(frozen=True)
class BeamMatrix:
    """Complex symmetric q in an orthonormal moving transverse basis (mm)."""
    axes: np.ndarray  # two 3-D column vectors
    q: np.ndarray

    def advance(self, distance):
        eigenvalues = np.linalg.eigvals(self.q)
        phase = .5*np.sum(np.angle(eigenvalues + distance) - np.angle(eigenvalues))
        return BeamMatrix(self.axes, self.q + distance*np.eye(2)), phase

    def radii(self, wavelength):
        curvature = -np.linalg.inv(self.q).imag
        return np.sqrt(wavelength/(np.pi*np.linalg.eigvalsh(curvature)))

    def reflect(self, normal):
        return BeamMatrix(self.axes - 2*np.outer(normal, normal @ self.axes), self.q)

    def lens(self, incoming, outgoing, focal_length):
        axes = self.axes - np.outer(incoming + outgoing, outgoing @ self.axes)/(1 + incoming @ outgoing)
        q = np.linalg.inv(np.linalg.inv(self.q) - np.eye(2)/focal_length)
        return BeamMatrix(axes, q)


def refract_beam(beam, circular_q, branch, n1):
    """Project the beam footprint and apply the paraxial Snell law in both planes."""
    axes_in = np.column_stack((branch.s_axis, branch.initial_p))
    axes_out = np.column_stack((branch.s_axis, branch.final_p))
    if beam is None:
        q = circular_q*np.eye(2)
    else:
        rotate = axes_in.T @ beam.axes
        q = rotate @ beam.q @ rotate.T
    stretch = np.array((1., branch.stretch))
    return BeamMatrix(axes_out, (branch.medium/n1)*stretch[:, None]*q*stretch)
