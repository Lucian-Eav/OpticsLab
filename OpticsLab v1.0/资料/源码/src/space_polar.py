"""Ideal Jones optics in world xyz coordinates, with angles in the optic's u,v frame."""
import numpy as np

from .space_model import frame
from .space_interface import scatter


def uses_polarization(elements):
    """Legacy scalar scenes stay scalar until a polarization control is used."""
    return any(e.kind in ("polarizer", "waveplate", "rotator", "interface")
               or (e.kind == "source" and e.params.get("polarization_deg", 0.) != 0.)
               for e in elements)


def _axis(element, angle):
    u, v, _ = frame(element)
    theta = np.deg2rad(angle)
    return np.cos(theta)*u + np.sin(theta)*v


def source_jones(source):
    return _axis(source, source.params.get("polarization_deg", 0.)).astype(complex)


def transport(vector, optic, incoming, outgoing):
    """Transport one transverse field without carrier, pupil, or splitter amplitudes."""
    if vector is None:
        return None
    if optic.kind == "interface":
        _, branches = scatter(optic, incoming)
        branch = max(branches, key=lambda item: item.direction @ outgoing)
        return branch.field(vector)
    if optic.kind == "rotator":
        angle = np.deg2rad(optic.params["rot_deg"])
        return np.cos(angle)*vector + np.sin(angle)*np.cross(incoming, vector)
    if optic.kind in ("polarizer", "waveplate"):
        fast = _axis(optic, optic.params["axis_deg"])
        fast -= np.dot(fast, incoming)*incoming
        fast /= np.linalg.norm(fast)
        coefficient = np.dot(fast, vector)
        if abs(coefficient) <= 8*np.finfo(float).eps*np.linalg.norm(vector):
            coefficient = 0.j
        parallel = coefficient*fast
        if optic.kind == "polarizer":
            return parallel
        # The perpendicular component acquires the specified slow-axis delay.
        delay = np.deg2rad(optic.params["retardance_deg"])
        return parallel + np.exp(1j*delay)*(vector - parallel)
    if optic.kind in ("mirror", "splitter"):
        normal = frame(optic)[2]
        if np.dot(incoming, normal)*np.dot(outgoing, normal) < 0:
            # Ideal specular reflection. The common mirror/splitter phase is
            # supplied by the scalar solver. At normal incidence E stays transverse.
            return vector - 2*np.dot(normal, vector)*normal
    if optic.kind == "lens":
        # Shortest rotation between the two directions for a transverse vector.
        return vector - (incoming + outgoing)*(np.dot(vector, outgoing) /
                                                (1. + np.dot(incoming, outgoing)))
    return vector


def camera_jones(route, parts):
    """Return the dimensionless complex field vector carried by a camera route.

    Its squared norm includes only polarization transmission. The scalar Gaussian
    or sampled field supplies filter losses, carrier phase, pupils and scattering.
    """
    vector = source_jones(parts[route[0].start_id])
    directions = []
    for segment in route:
        delta = np.subtract(segment.end, segment.start)
        directions.append(delta/np.linalg.norm(delta))
    for seg, incoming, outgoing in zip(route, directions, directions[1:]):
        vector = transport(vector, parts[seg.hit_id], incoming, outgoing)
    return vector
