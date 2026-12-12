from dataclasses import replace
import unittest

import numpy as np

from src.space_interface import scatter
from src.space_model import Element, Scene
from src.space_polar import camera_jones
from src.space_trace import trace


def part(kind, name, xyz, yaw=0., **params):
    return Element(name, kind, tuple(xyz), yaw, 0., 0., params)


def heading(angle):
    theta = np.deg2rad(angle)
    return np.array([np.cos(theta), np.sin(theta), 0.])


def port(name, angle, distance=40.):
    return part("camera", name, distance*heading(angle), angle, width_mm=8.)


def boundary(n1, n2, incidence, pol, distance=40.):
    source = part("source", "S", (-10., 0., 0.), medium_n=n1, wavelength_nm=532.,
                  waist_mm=.4, polarization_deg=pol)
    surface = part("interface", "I", (0., 0., 0.), incidence, diameter_mm=25.,
                   n_front=n1, n_back=n2)
    reflected = port("R", 2*incidence-180., distance)
    sine = np.sin(np.deg2rad(incidence))*n1/n2
    if sine < 1.:
        t = port("T", incidence - np.rad2deg(np.arcsin(sine)), distance)
        return Scene((source, surface, reflected, t))
    return Scene((source, surface, reflected))


class SpaceInterfaceTests(unittest.TestCase):
    def test_brewster_reflection_snell_direction_and_transmission_sum(self):
        brewster = np.rad2deg(np.arctan(1.5))
        for pol, power in ((0., 0.), (90., (5/13)**2)):
            scene = boundary(1., 1.5, brewster, pol)
            reflected, transmitted = trace(scene, "R"), trace(scene, "T")
            self.assertEqual(reflected.arrivals, 1)
            self.assertAlmostEqual(reflected.power, power, places=8)
            self.assertAlmostEqual(transmitted.power, 1.-power, places=8)
            self.assertAlmostEqual(transmitted.optical_paths_mm[0], 70., places=10)
            self.assertAlmostEqual(transmitted.paths_mm[0], 50., places=10)
            np.testing.assert_allclose(transmitted.routes[0][-1].end, scene.elements[-1].position)
            self.assertEqual([s.medium_index for s in transmitted.routes[0]], [1., 1.5])

    def test_tir_phase_and_projection_analyzer(self):
        scene = boundary(1.5, 1., 45., 45.)
        result = trace(scene, "R")
        self.assertAlmostEqual(result.power, 1., places=8)
        parts = {e.id: e for e in scene.elements}
        v = camera_jones(result.routes[0], parts)
        # At -Y output, world +X is p, +Z is s.
        np.testing.assert_allclose(v, [(.28-.96j)/np.sqrt(2), 0., (.8-.6j)/np.sqrt(2)],
                                   atol=1e-12)
        analyzer = part("polarizer", "A", (0., -20., 0.), -90., axis_deg=45., diameter_mm=15.)
        measured = trace(Scene(scene.elements + (analyzer,)), "R")
        self.assertAlmostEqual(measured.power, .9, places=8)
        self.assertEqual(len(scatter(scene.elements[1], heading(0.))[1]), 1)

    def test_reversing_surface_normal_and_sides_preserves_solution(self):
        scene = boundary(1., 1.5, 30., 29.)
        original = trace(scene, "T")
        s, i, *cameras = scene.elements
        reversed_surface = replace(i, yaw_deg=i.yaw_deg - 180.,
                                   params=dict(i.params, n_front=1.5, n_back=1.))
        reverse = trace(Scene((s, reversed_surface, *cameras)), "T")
        np.testing.assert_allclose(reverse.intensity, original.intensity, atol=1e-12)
        mismatch = replace(s, params=dict(s.params, medium_n=2.))
        failed = trace(Scene((mismatch, i, *cameras)), "T")
        self.assertEqual(failed.arrivals, 0)
        self.assertTrue(any("不一致" in note for note in failed.diagnostics))

    def test_refracted_tangential_width_obeys_footprint_projection(self):
        scene = boundary(1., 1.5, 60., 90., distance=5.)
        result = trace(scene, "T")
        z = result.intensity
        pos = (np.arange(z.shape[0]) - (z.shape[0]-1)/2)*result.width_mm/z.shape[0]
        width_ratio = np.sqrt((z.sum(axis=0) @ pos**2)/(z.sum(axis=1) @ pos**2))
        theta_t = np.arcsin(np.sin(np.deg2rad(60.))/1.5)
        self.assertAlmostEqual(width_ratio, np.cos(theta_t)/np.cos(np.deg2rad(60.)), places=4)

    def test_parallel_etalon_at_half_wave_and_quarter_wave(self):
        scene = boundary(1., 1.5, 0., 0.)
        s, front, _, _ = scene.elements
        detector = port("T", 0., 12.)
        wavelength = s.params["wavelength_nm"]*1e-6
        for fraction, power in ((.5, 1.), (.25, (1-.04)**2/(1+.04)**2)):
            thickness = wavelength*fraction/1.5
            back = replace(front, id="I2", position=(thickness, 0., 0.),
                           params=dict(front.params, n_front=1.5, n_back=1.))
            result = trace(Scene((s, front, back, detector)), "T")
            self.assertGreater(result.arrivals, 2)
            self.assertAlmostEqual(result.power, power, delta=1e-5)
            self.assertAlmostEqual(result.optical_paths_mm[0], 22.+.5*thickness, places=11)
            self.assertAlmostEqual(result.optical_paths_mm[1]-result.optical_paths_mm[0],
                                   3*thickness, places=11)
