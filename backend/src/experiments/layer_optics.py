"""Coherent, lossless dielectric layers, lengths in nm, exp(-iωt) convention."""

import numpy as np


def stack_solution(wavelength, layers, incident=1.0, substrate=1.0, angle=0.0,
                   internal=False, polarization="s"):
    """Return tangential electric amplitudes r,t and powers R,T for s or p.

    Recursion starts from the outgoing substrate. The optional internal tuple
    stores the forward and backward electric amplitudes at each layer's left
    face. Array wavelengths and thicknesses can be broadcast over one another.
    """
    wavelength = np.asarray(wavelength, dtype=float)
    transverse = incident * np.sin(np.deg2rad(angle))
    indices = [incident, *(index for index, _ in layers), substrate]
    longitudinal = [np.sqrt(index**2 - transverse**2) for index in indices]
    # TE: n cos(theta); TM: n/cos(theta). Both use the tangential E convention.
    admittance = (longitudinal if polarization == "s" else
                  [n**2/kz for n, kz in zip(indices, longitudinal)])
    refl = [(left - right) / (left + right) for left, right in
            zip(admittance, admittance[1:])]
    r = np.full_like(wavelength, refl[-1], dtype=complex)
    t = np.full_like(wavelength, 1 + refl[-1], dtype=complex)
    propagation = []
    for j in reversed(range(len(layers))):
        phase = np.exp(2j * np.pi * longitudinal[j + 1] * layers[j][1] / wavelength)
        echo = r * phase**2
        coupling = (1 + refl[j]) / (1 + refl[j] * echo)
        if internal:
            propagation.append((phase, echo, coupling))
        t = t * phase * coupling
        r = (refl[j] + echo) / (1 + refl[j] * echo)
    result = (r, t, abs(r)**2, admittance[-1] / admittance[0] * abs(t)**2)
    if not internal:
        return result
    forward_at_interface = 1.0
    amplitudes = []
    for phase, echo, coupling in reversed(propagation):
        forward = forward_at_interface * coupling
        amplitudes.append((forward, forward * echo))
        forward_at_interface = forward * phase
    return (*result, amplitudes)


def stack_field(wavelength, layers, percent, substrate=1.0):
    """Sample |E/Einc|² at physical depths measured from the entrance."""
    _, _, _, _, amplitudes = stack_solution(wavelength, layers, substrate=substrate,
                                             internal=True)
    edges = np.r_[0., np.cumsum([d for _, d in layers])]
    depth = np.asarray(percent) * edges[-1] / 100
    owner = np.clip(np.searchsorted(edges, depth, side="right") - 1, 0, len(layers) - 1)
    n = np.asarray([index for index, _ in layers])
    forward, backward = np.asarray(amplitudes).T
    phase = np.exp(2j * np.pi * n[owner] * (depth - edges[owner]) / wavelength)
    electric = forward[owner] * phase + backward[owner] / phase
    return abs(electric)**2, owner


def cie_approx(w):
    """Wyman, Sloan & Shirley (JCGT 2013), piecewise Gaussian CIE 1931 2° fit."""
    def gaussian(centre, left_scale, right_scale):
        scaled = (w - centre) * np.where(w < centre, left_scale, right_scale)
        return np.exp(-0.5 * scaled**2)

    return np.column_stack((
        1.056 * gaussian(599.8, .0264, .0323) + .362 * gaussian(442, .0624, .0374)
        - .065 * gaussian(501.1, .0490, .0382),
        .821 * gaussian(568.8, .0213, .0247) + .286 * gaussian(530.9, .0613, .0322),
        1.217 * gaussian(437, .0845, .0278) + .681 * gaussian(459, .0385, .0725),
    ))


def illuminant(wavelength, source):
    if source == 2:
        return np.ones_like(wavelength)
    temperature = (6500, 2856)[int(source)]
    power = (550 / wavelength)**5 / np.expm1(1.438776877e7 / (wavelength * temperature))
    return power / np.max(power)


def reflected_rgb(wavelength, reflectance, source):
    """Trapezoidal XYZ integral and linear sRGB; one fixed exposure per lamp."""
    width = np.gradient(wavelength)
    width[[0, -1]] *= 0.5
    weights = cie_approx(wavelength) * (illuminant(wavelength, source) * width)[:, None]
    xyz_to_rgb = np.array(((3.2404542, -1.5371385, -.4985314),
                           (-.9692660, 1.8760108, .0415560),
                           (.0556434, -.2040259, 1.0572252)))
    rgb_weights = weights @ xyz_to_rgb.T
    # A perfect white reflector just fits the brightest display channel.
    return np.clip(reflectance @ rgb_weights / rgb_weights.sum(axis=0).max(), 0, 1)
