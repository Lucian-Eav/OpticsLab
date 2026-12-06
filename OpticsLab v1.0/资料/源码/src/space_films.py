"""Power-normalized forward field of a lossless stack at normal incidence."""
import numpy as np


def stack_transmission(element, wavelength_nm):
    p = element.params
    periods = int(p["pairs"])
    def layer(index, thickness):
        delta = 2*np.pi*index*thickness/wavelength_nm
        c, s = np.cos(delta), -1j*np.sin(delta)
        return np.array([[c, s/index], [s*index, c]])
    high = layer(p["n_high"], p["high_nm"])
    low = layer(p["n_low"], p["low_nm"])
    if p["defect_nm"] == 0:
        matrix = np.linalg.matrix_power(high @ low, periods)
    else:
        # A symmetric pair of Bragg mirrors around an L-material spacer.
        matrix = (np.linalg.matrix_power(high @ low, periods)
                  @ layer(p["n_low"], p["defect_nm"])
                  @ np.linalg.matrix_power(low @ high, periods))
    substrate = p["n_substrate"]
    a, b, c, d = matrix.ravel()
    return 2*np.sqrt(substrate)/(a + b*substrate + c + d*substrate)
