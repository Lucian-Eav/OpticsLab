"""Steady-state complex field transfer of matched forward single-mode chip ports."""
import cmath
import math

import numpy as np


def chip_coefficients(element, wavelength_nm):
    """Return through and cross/drop amplitudes at the chip's port reference planes.

    The ideal matched coupler uses a real positive coupling constant and a +i
    cross amplitude. Its calibrated coupling length is the first complete
    transfer distance. The common propagation phase is the port phase reference.
    The ring has two lossless bus couplers and uniform internal propagation loss.
    """
    p = element.params
    if element.kind == "directional_coupler":
        phase = .5*math.pi*p["length_mm"]/p["coupling_length_mm"]
        return complex(math.cos(phase)), 1j*math.sin(phase)
    if element.kind != "ring_chip":
        raise ValueError(f"Unknown single-mode chip: {element.kind}")
    t1, t2 = p["t1"], p["t2"]
    if t1 == 1.:
        return 1.+0j, 0j
    optical_length_nm = 1000*p["roundtrip_um"]*p["n_eff"]
    # Retain the parity of the resonance order in the half-round-trip phase.
    cycles = math.remainder(optical_length_nm/wavelength_nm, 2.)
    half_trip = p["roundtrip_power"]**.25 * cmath.exp(1j*math.pi*cycles)
    full_trip = half_trip*half_trip
    denominator = 1.-t1*t2*full_trip
    through = (t1-t2*full_trip)/denominator
    coupling = math.sqrt((1.-t1*t1)*(1.-t2*t2))
    drop = -coupling*half_trip/denominator
    return through, drop


def chip_ports(element, wavelength_nm, incidence_direction, entry_point):
    """Two parallel output rays for an input already checked for mode alignment.

    Both keep incidence_direction. The cross/drop port is displaced towards the
    chip's local +u axis. The internal layout is represented by chip_coefficients.
    """
    from .space_model import frame

    through, cross = chip_coefficients(element, wavelength_nm)
    origin = np.asarray(entry_point, dtype=float)
    cross_origin = origin + frame(element)[0]*element.params["port_spacing_mm"]
    return (origin, through), (cross_origin, cross)


def _two_port_scene(kind, **params):
    from .space_model import Scene, _part

    spacing = 12.
    return Scene((_part("source", -65., 0., waist_mm=.7, wavelength_nm=532.),
                  _part(kind, 0., 0., port_spacing_mm=spacing, **params),
                  _part("camera", 70., 0., width_mm=6.),
                  _part("camera", 70., spacing, width_mm=6.)))


def directional_example():
    """Equal-power through and cross outputs after half a coupling length."""
    return _two_port_scene("directional_coupler", length_mm=5., coupling_length_mm=10.)


def ring_example():
    """Symmetric add/drop ring, resonant at 532 nm and antiresonant at 560 nm."""
    return _two_port_scene("ring_chip", roundtrip_um=13.3, n_eff=2., t1=.9, t2=.9,
                           roundtrip_power=1.)
