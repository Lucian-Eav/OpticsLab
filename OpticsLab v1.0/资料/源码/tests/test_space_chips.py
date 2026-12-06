from dataclasses import replace
import unittest

import numpy as np

from src.space_chips import chip_coefficients, directional_example, ring_example
from src.space_model import Scene, validate
from src.space_solver import trace


def tune(scene, kind, **parameters):
    return Scene(tuple(replace(e, params={**e.params, **parameters}) if e.kind == kind else e
                       for e in scene.elements))


def outputs(scene):
    validate(scene)
    return np.array([trace(scene, camera.id).power for camera in scene.elements
                     if camera.kind == "camera"])


class SpaceChipTests(unittest.TestCase):
    def test_coupler_transfers_power_between_two_separate_detectors(self):
        scene = directional_example()
        for length, expected in [(0., (1., 0.)), (5., (.5, .5)), (10., (0., 1.)),
                                 (15., (.5, .5)), (20., (1., 0.))]:
            with self.subTest(length=length):
                result = outputs(tune(scene, "directional_coupler", length_mm=length,
                                      coupling_length_mm=10.))
                np.testing.assert_allclose(result, expected, atol=1e-5)
        through, cross = chip_coefficients(scene.elements[1], 532.)
        self.assertAlmostEqual((cross/through).real, 0., places=12)
        self.assertAlmostEqual((cross/through).imag, 1., places=12)

    def test_ring_routes_resonant_and_antiresonant_wavelengths(self):
        scene = ring_example()
        np.testing.assert_allclose(outputs(scene), [0., 1.], atol=1e-5)
        # For this chip the optical round trip is 50 cycles at 532 nm
        # and 47.5 cycles at 560 nm, routing the second channel straight through.
        off = outputs(tune(scene, "source", wavelength_nm=560.))
        expected_drop = ((1.-.9**2)/(1.+.9**2))**2
        np.testing.assert_allclose(off, [1.-expected_drop, expected_drop], atol=1e-5)
        for wave_nm in (495., 521., 533., 610., 699.):
            with self.subTest(wave_nm=wave_nm):
                self.assertAlmostEqual(outputs(tune(scene, "source", wavelength_nm=wave_nm)).sum(),
                                       1., places=5)
        # Adjacent resonances have opposite drop phase due to the trip between buses.
        chip = scene.elements[1]
        previous = chip_coefficients(chip, 26600./49.)[1]
        current = chip_coefficients(chip, 26600./50.)[1]
        self.assertAlmostEqual(abs(previous+current), 0., places=10)

    def test_lossy_ring_critical_coupling_and_disconnected_bus(self):
        scene = ring_example()
        # Internal field survival a=.8 and t2=.9 require t1=a*t2=.72.
        critical = tune(scene, "ring_chip", t1=.72, t2=.9, roundtrip_power=.64)
        resonant = outputs(critical)
        expected_drop = .8*(1.-.9**2)/(1.-.72**2)
        np.testing.assert_allclose(resonant, [0., expected_drop], atol=1e-5)
        self.assertLess(resonant.sum(), .4)
        detuned = outputs(tune(critical, "ring_chip", t1=.9))
        self.assertGreater(detuned[0], .20)
        isolated = tune(scene, "ring_chip", t1=1., t2=1., roundtrip_power=1.)
        np.testing.assert_allclose(outputs(isolated), [1., 0.], atol=1e-5)
