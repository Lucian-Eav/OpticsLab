from dataclasses import replace
import unittest

import numpy as np

from src.space_model import Element, Scene, interferometer
from src.space_polar import camera_jones
from src.space_solver import trace as solve
from src.space_trace import trace


def optic(kind, x, *, roll=0., **params):
    return Element(f"{kind}-{x}", kind, (x, 0., 42.), 0., 0., roll, params)


def experiment(*optics, source_angle=0., source_roll=0.):
    source = optic("source", 0., roll=source_roll, wavelength_nm=532., waist_mm=.5,
                   polarization_deg=source_angle)
    return Scene((source, *optics, optic("camera", 60., width_mm=6.)))


class SpacePolarTests(unittest.TestCase):
    def test_malus_law_uses_source_and_plate_roll_and_keeps_extinguished_route(self):
        for axis, roll, angle, sroll, expected in (
                (0, 0, 0, 0, 1.), (60, 0, 0, 0, .25), (0, 30, 15, 15, 1.),
                (45, 45, 0, 0, 0.)):
            with self.subTest(axis=axis, roll=roll):
                pol = optic("polarizer", 10., roll=roll, axis_deg=axis, diameter_mm=12.)
                result = trace(experiment(pol, source_angle=angle, source_roll=sroll))
                self.assertEqual(result.arrivals, 1)
                self.assertAlmostEqual(result.power, expected, places=8)
                self.assertAlmostEqual(result.routes[0][-1].power, expected, places=10)
                if expected == 0.:
                    self.assertFalse(result.intensity.any())

    def test_quarter_wave_generates_circular_light_and_half_wave_rotates(self):
        plate = optic("waveplate", 10., diameter_mm=12., axis_deg=0., retardance_deg=90.)
        scene = experiment(plate, source_angle=45.)
        result = trace(scene)
        vector = camera_jones(result.routes[0], {e.id: e for e in scene.elements})
        np.testing.assert_allclose(vector, np.array([0., 1., 1j])/np.sqrt(2), atol=1e-13)
        analyzer = optic("polarizer", 20., diameter_mm=12., axis_deg=0.)
        for angle in (0., 23., 90., 157.):
            a = replace(analyzer, roll_deg=angle)
            self.assertAlmostEqual(trace(experiment(plate, a, source_angle=45.)).power, .5, places=8)
        half = replace(plate, params=dict(plate.params, axis_deg=22.5, retardance_deg=180.))
        self.assertAlmostEqual(trace(experiment(half, replace(analyzer, roll_deg=45.))).power,
                               1., places=8)

    def test_orthogonal_interferometer_arms_do_not_interfere(self):
        baseline = interferometer()
        phase_id = next(e.id for e in baseline.elements if e.kind == "phase_plate")
        for axis, expected in ((0., [1., 0.]), (45., [.5, .5])):
            elements = tuple(replace(e, kind="waveplate",
                                     params=dict(axis_deg=axis, retardance_deg=180.,
                                                 diameter_mm=25.4))
                             if e.id == phase_id else e for e in baseline.elements)
            outputs = [trace(Scene(elements), e.id).power for e in elements if e.kind == "camera"]
            np.testing.assert_allclose(outputs, expected, atol=1e-7)

    def test_rotator_preserves_power_and_rotates_the_linear_state(self):
        rotator = optic("rotator", 10., diameter_mm=12., rot_deg=35.)
        analyzer = optic("polarizer", 20., diameter_mm=12., axis_deg=50.)
        result = trace(experiment(rotator, analyzer, source_angle=15.))
        self.assertAlmostEqual(result.power, 1., places=8)
        crossed = replace(analyzer, params=dict(analyzer.params, axis_deg=140.))
        self.assertEqual(trace(experiment(rotator, crossed, source_angle=15.)).power, 0.)

    def test_oblique_film_stack_reports_model_limit(self):
        film = replace(optic("film_stack", 20., diameter_mm=12.), yaw_deg=20.)
        result = trace(experiment(film))
        self.assertEqual(result.arrivals, 0)
        self.assertIn("近法向", result.message)

    def test_half_wave_film_phase_swaps_interferometer_outputs(self):
        baseline = interferometer()
        # The high-index layer delays by π and the low-index layer by 2π.
        # Each has unit intensity transmission at its integer half-wave thickness.
        film = dict(diameter_mm=25.4, n_high=2., n_low=1.5, high_nm=133.,
                    low_nm=532./1.5, defect_nm=0., n_substrate=1., pairs=1)
        elements = tuple(replace(e, kind="film_stack", params=film) if e.kind == "phase_plate"
                         else e for e in baseline.elements)
        outputs = [trace(Scene(elements), e.id).power for e in elements if e.kind == "camera"]
        np.testing.assert_allclose(outputs, [0., 1.], atol=1e-7)

    def test_diffracted_orthogonal_arms_and_coincident_probe(self):
        baseline = interferometer()
        elements = tuple(replace(e, kind="waveplate", params=dict(axis_deg=45.,
                                 retardance_deg=180., diameter_mm=25.4))
                         if e.kind == "phase_plate" else e for e in baseline.elements)
        # Diffract both arms from a shared, finite slit. Orthogonal arms deliver
        # equal energies to the two outputs of the recombining splitter.
        slit = optic("slit", -55., width_mm=.25, diameter_mm=8.)
        cameras = [e for e in elements if e.kind == "camera"]
        probe = replace(cameras[0], id="test-probe", kind="probe")
        scene = Scene(elements + (slit, probe))
        first, second, tap = [solve(scene, e.id) for e in (*cameras, probe)]
        self.assertEqual(first.arrivals, 2)
        self.assertGreater(first.power, .01)
        self.assertAlmostEqual(first.power, second.power, delta=.001*first.power)
        np.testing.assert_array_equal(first.intensity, tap.intensity)

    def test_three_dimensional_fold_preserves_norm_and_transversality(self):
        mirror = replace(optic("mirror", 10., diameter_mm=12.), pitch_deg=-45.)
        camera = replace(optic("camera", 10., width_mm=6.),
                         position=(10., 0., 62.), pitch_deg=90.)
        source = experiment(source_angle=90.).elements[0]
        scene = Scene((source, mirror, camera))
        result = trace(scene)
        self.assertAlmostEqual(result.power, 1., places=8)
        vector = camera_jones(result.routes[0], {e.id: e for e in scene.elements})
        np.testing.assert_allclose(vector, [1., 0., 0.], atol=1e-12)

    def test_filter_power_and_zero_peak_keep_geometry(self):
        for transmission in (0., .35, 1.):
            band = optic("bandpass", 10., center_nm=532., fwhm_nm=10.,
                         peak_transmission=transmission, diameter_mm=12.)
            nd = optic("nd_filter", 20., od=1.5, diameter_mm=12.)
            result = trace(experiment(band, nd))
            self.assertEqual(result.arrivals, 1)
            self.assertAlmostEqual(result.power, transmission * 10**-1.5, places=9)

    def test_transparent_probe_can_share_a_plane_and_never_stops_other_rays(self):
        near = optic("probe", 15., width_mm=6.)
        far = optic("probe", 60., width_mm=6.)
        scene = experiment(near, far)
        camera = scene.elements[-1]
        for detector, path in ((near, 15.), (far, 60.), (camera, 60.)):
            with self.subTest(kind=detector.kind, distance=path):
                result = trace(scene, detector.id)
                self.assertEqual(result.arrivals, 1)
                self.assertEqual(result.paths_mm, (path,))
                self.assertEqual([s.hit_id for s in result.routes[0]], [detector.id])
                self.assertAlmostEqual(result.power, 1., places=8)
        alone = Scene((scene.elements[0], replace(far, position=(250., 0., 42.))))
        result = trace(alone)
        self.assertEqual(result.camera_id, far.id)
        self.assertEqual(result.paths_mm, (250.,))
        self.assertGreater(result.segments[-1].end[0], 250.)
        self.assertIsNone(result.segments[-1].hit_id)
