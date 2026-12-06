"""Thin scalar elements in the plane of a free-space component (lengths in mm)."""
import math

import numpy as np


def field_transmission(element, wavelength_nm):
    """Field gain of an ideal uniform filter. Peak transmission and OD refer to power."""
    p = element.params
    if element.kind == "nd_filter":
        return 10.**(-.5*p["od"])
    if element.kind == "bandpass":
        detuning = (wavelength_nm-p["center_nm"])/p["fwhm_nm"]
        return math.sqrt(p["peak_transmission"]) * math.exp(-2*math.log(2)*detuning**2)
    return 1.


def gap_reflection(element, x_mm, y_mm, wavelength_nm):
    """Complex reflected field of an air layer between matching glass pieces.

    The reflected port is unfolded along the solver's forward propagation axis.
    Local interfaces use normal-incidence Fresnel amplitudes. The lens surface
    uses its paraxial sag, while negative nominal thickness indicates contact.
    """
    p = element.params
    thickness = .001*(p["gap_um"] + x_mm*p["wedge_mrad"])
    if p["radius_mm"] > 0.:
        thickness = thickness + (x_mm*x_mm + y_mm*y_mm)/(2*p["radius_mm"])
    round_trips = 2*np.maximum(thickness, 0.)/(wavelength_nm*1e-6)
    phase = (2j*np.pi)*np.remainder(round_trips, 1.)
    r = (p["glass_n"]-1.)/(p["glass_n"]+1.)
    # The rear interface reflects with -r. Sum all internal round trips.
    exp_minus_one = np.expm1(phase)
    return -r*exp_minus_one / (1.-r*r*(1.+exp_minus_one))


def grating_mask(x_mm, period_mm, duty, pitch_mm):
    """Open fraction of each pixel of an infinite binary amplitude grating.

    x_mm is the local coordinate perpendicular to the grooves. The centre of
    a clear stripe is at zero. Pass the projected lengths of the two pixel
    edges in this coordinate for a rotated or tilted grating. A scalar pitch
    is the aligned case. Area integration suppresses artificial grid beats.
    Only orders below the sampling grid's Nyquist frequency can propagate.
    """
    widths = np.abs(np.atleast_1d(pitch_mm)) / period_mm
    major, minor = widths.max(), widths.min() if len(widths) == 2 else 0.
    # Reduce to one period before differencing to avoid cancellation far off axis.
    t = np.remainder(np.asarray(x_mm, dtype=float)/period_mm + duty/2, 1.)
    if major < 1e-10:
        return (t < duty).astype(np.float32)
    if minor < max(1e-10, major*1e-7):
        def open_length(s):
            periods = np.floor(s)
            return duty*periods + np.minimum(s-periods, duty)
        fraction = (open_length(t+major/2) - open_length(t-major/2)) / major
    else:
        # A rectangular pixel gives two successive box integrals of the
        # periodic slit function. Their four corners sample its second primitive.
        def integrated_length(s):
            periods = np.floor(s)
            remainder = s-periods
            ramp = .5*(remainder**2 - np.maximum(remainder-duty, 0.)**2)
            return duty*periods*((periods+1-duty)/2 + remainder) + ramp
        total = (major+minor)/2
        diff = (major-minor)/2
        fraction = (integrated_length(t+total) + integrated_length(t-total)
                    - integrated_length(t+diff) - integrated_length(t-diff)) / (major*minor)
    return np.clip(fraction, 0., 1.).astype(np.float32)


def other_mask(element, x_mm, y_mm, pitch_mm):
    """Sample the opaque disk or a positive amplitude Fresnel zone plate.

    Both return zero outside the finite pupil. Disk edges use the solver's
    circular aperture convention so hole and stop are exact complements.
    The solver checks the outer zone against the grid pitch before sampling.
    """
    p = element.params
    r2 = x_mm*x_mm + y_mm*y_mm
    pupil = r2 <= (.5*p["diameter_mm"])**2
    if element.kind == "disk_stop":
        return pupil & (r2 > (.5*p["stop_diameter_mm"])**2)
    if element.kind == "zone_plate":
        focal_length = p["design_f_mm"]
        design_wave = p["design_wavelength_nm"]*1e-6
        # Rationalized sqrt(f²+r²)-f. Each half-wave path difference starts
        # a new zone, with the central disk and alternate annuli transmitting.
        path_difference = r2/(np.sqrt(focal_length**2+r2)+focal_length)
        return pupil & (np.remainder(path_difference, design_wave) < design_wave/2)
    raise ValueError(f"Unknown radial mask: {element.kind}")
