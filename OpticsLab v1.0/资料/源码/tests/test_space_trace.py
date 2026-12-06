import unittest
from types import SimpleNamespace

import numpy as np

from src.space_trace import trace


def optic(kind, id, xyz, yaw=0., pitch=0., roll=0., **params):
    return SimpleNamespace(kind=kind, id=id, position=xyz, yaw_deg=yaw,
                           pitch_deg=pitch, roll_deg=roll, params=params)


def bench(*elements):
    return SimpleNamespace(elements=elements)


def source(xyz=(0., 0., 0.), waist=.5, yaw=0., id="S"):
    return optic("source", id, xyz, yaw, wavelength_nm=500., waist_mm=waist)


def screen(id, xyz, yaw=0., pitch=0., width=6., roll=0.):
    return optic("camera", id, xyz, yaw, pitch, roll, width_mm=width)


class SpaceTraceTests(unittest.TestCase):
    def test_empty_and_missing_camera_and_free_ray(self):
        self.assertIsNone(trace(bench()).intensity)
        self.assertTrue(trace(bench(source())).segments)
        sensor = screen("C", (40., 6., 0.))
        missed = trace(bench(source(), sensor))
        self.assertEqual(missed.arrivals, 0)
        self.assertEqual(missed.power, 0.)
        self.assertTrue(missed.message)
        self.assertIsNone(trace(bench(source(), sensor), "unknown").intensity)

    def test_mirror_sends_horizontal_beam_vertically_upward(self):
        mirror = optic("mirror", "M", (30., 0., 0.), pitch=-45., diameter_mm=12.)
        detector = screen("C", (30., 0., 50.), pitch=90.)
        result = trace(bench(detector, source(), mirror))
        self.assertEqual(result.arrivals, 1)
        np.testing.assert_allclose(result.paths_mm, [80.])
        self.assertEqual([s.hit_id for s in result.routes[0]], ["M", "C"])
        np.testing.assert_allclose(result.routes[0][-1].end, detector.position, atol=1e-10)
        self.assertAlmostEqual(result.power, 1., places=4)

    def test_splitter_power_and_finite_mirror(self):
        splitter = optic("splitter", "BS", (25., 0., 0.), -45., reflectance=.3, diameter_mm=12.)
        missed_mirror = optic("mirror", "M", (40., 0., 8.), diameter_mm=2.)
        scene = bench(source(), splitter, missed_mirror, screen("R", (25., 20., 0.), yaw=90.),
                      screen("T", (50., 0., 0.)))
        for key, expected in (("R", .3), ("T", .7)):
            with self.subTest(camera=key):
                result = trace(scene, key)
                self.assertEqual(result.arrivals, 1)
                self.assertAlmostEqual(result.power, expected, places=4)
                self.assertAlmostEqual(result.routes[0][-1].power, expected, places=5)

    def test_michelson_recombination_tracks_quarter_wave_mirror_displacement(self):
        # At this output both paths contain one BS reflection and one transmission.
        def output(displacement):
            return trace(bench(source((-20., 0., 0.)),
                               optic("splitter", "BS", (0., 0., 0.), -45.,
                                     reflectance=.5, diameter_mm=10.),
                               optic("mirror", "MX", (25. + displacement, 0., 0.), diameter_mm=10.),
                               optic("mirror", "MY", (0., 25., 0.), 90., diameter_mm=10.),
                               screen("C", (0., -20., 0.), -90.)))
        bright, dark = output(0.), output(.0005 / 4)
        self.assertEqual(bright.arrivals, 2)
        self.assertAlmostEqual(bright.power, 1., places=5)
        self.assertLess(dark.power, 1e-8)
        self.assertAlmostEqual(max(dark.paths_mm) - min(dark.paths_mm), .00025, places=9)

    def test_mach_zehnder_phase_plate_transfers_energy_between_ports(self):
        def outputs(phase):
            scene = bench(source((-20., 0., 0.)),
                          optic("splitter", "B1", (0., 0., 0.), -45., reflectance=.5, diameter_mm=8.),
                          optic("mirror", "MX", (20., 0., 0.), -45., diameter_mm=8.),
                          optic("mirror", "MY", (0., 20., 0.), -45., diameter_mm=8.),
                          optic("phase_plate", "P", (10., 0., 0.), phase_deg=phase, diameter_mm=8.),
                          optic("splitter", "B2", (20., 20., 0.), -45., reflectance=.5, diameter_mm=8.),
                          screen("A", (40., 20., 0.)), screen("B", (20., 40., 0.), 90.))
            return np.array([trace(scene, cam).power for cam in ("A", "B")])
        # Both routes to A have one BS reflection; at B there are zero or two.
        np.testing.assert_allclose(outputs(0.), [1., 0.], atol=1e-6)
        np.testing.assert_allclose(outputs(90.), [.5, .5], atol=1e-6)
        np.testing.assert_allclose(outputs(180.), [0., 1.], atol=1e-6)

    def test_thin_lens_focus_and_decentered_ray(self):
        laser = source(waist=.2)
        lens = optic("lens", "L", (15., 0., 0.), diameter_mm=8., f_mm=100.)
        result = trace(bench(laser, lens, screen("C", (115., 0., 0.), width=.6)))
        row = result.intensity.sum(axis=0)
        x = ((np.arange(len(row)) + .5) / len(row) - .5) * result.width_mm
        radius = 2 * np.sqrt(row @ (x*x) / row.sum())
        self.assertAlmostEqual(radius, .0005 * 100 / (np.pi * .2), delta=.0004)
        offset = trace(bench(source((0., .5, .2)), lens, screen("C", (115., 0., 0.))))
        np.testing.assert_allclose(offset.routes[0][-1].end, (115., 0., 0.), atol=1e-10)

    def test_camera_tilt_preserves_power_and_projects_gaussian_footprint(self):
        # Camera yaw rotates its local u away from the beam's transverse plane.
        result = trace(bench(source(waist=.4), screen("C", (25., 0., 0.), 60., width=8.)))
        image = result.intensity
        coord = (np.arange(len(image)) + .5 - len(image)/2) * result.width_mm / len(image)
        sigma_u = np.sqrt(image.sum(axis=0) @ coord**2 / image.sum())
        sigma_v = np.sqrt(image.sum(axis=1) @ coord**2 / image.sum())
        self.assertAlmostEqual(sigma_u / sigma_v, 2., places=3)
        self.assertAlmostEqual(result.power, 1., places=4)

    def test_tilt_fringes_follow_camera_roll_and_wavelength(self):
        # Two equal-frequency sources directed to the same point. A roll of 90°
        # should turn horizontal modulation into vertical modulation.
        angle_deg, baseline = .11, 15.
        offset = baseline * np.tan(np.deg2rad(angle_deg))
        result = trace(bench(source((0., -offset, 0.), 1., angle_deg),
                             source((0., offset, 0.), 1., -angle_deg, "S2"),
                             screen("C", (baseline, 0., 0.), width=3., roll=90.)))
        center = len(result.intensity) // 2
        profile = result.intensity[:, center]
        peaks = np.flatnonzero((profile[1:-1] > profile[2:]) & (profile[1:-1] > profile[:-2])) + 1
        pitch = np.median(np.diff(peaks)) * result.width_mm / len(profile)
        self.assertAlmostEqual(pitch, .0005/(2 * np.sin(np.deg2rad(angle_deg))), delta=.012)
        self.assertEqual(result.arrivals, 2)

    def test_aperture_power_and_bounded_reflecting_cavity(self):
        laser = source(waist=.5)
        stop = optic("aperture", "A", (1., 0., 0.), diameter_mm=.5)
        result = trace(bench(laser, stop, screen("C", (20., 0., 0.))))
        self.assertAlmostEqual(result.power, 1-np.exp(-.5), places=5)
        blocked = trace(bench(source((0., 1., 0.)), stop, screen("C", (20., 1., 0.))))
        self.assertEqual(blocked.arrivals, 0)
        cavity = trace(bench(laser, optic("mirror", "M1", (2., 0., 0.), diameter_mm=10.),
                             optic("mirror", "M2", (-2., 0., 0.), diameter_mm=10.)))
        self.assertGreater(len(cavity.segments), 2)
        self.assertLess(len(cavity.segments), 300)
        self.assertIn("截断", cavity.message)
