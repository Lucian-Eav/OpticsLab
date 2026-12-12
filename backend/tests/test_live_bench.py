from dataclasses import replace
import unittest

import numpy as np

from src.space_model import Scene, new_element, placed_element
from src.space_solver import trace


class LiveBenchTests(unittest.TestCase):
    def test_dropped_camera_after_turn_faces_reflected_beam_and_retains_drop_point(self):
        src = new_element('source', (-80, 0, 42))
        mirror = new_element('mirror', (0, 0, 42))
        point = (2, 115, 48)
        camera = placed_element([src, mirror], mirror, 'camera', point)
        self.assertEqual(camera.position, point)
        self.assertAlmostEqual(camera.yaw_deg, 90)
        self.assertAlmostEqual(camera.pitch_deg, 0)

    def test_off_axis_aperture_under_gaussian_beam_transmits_some_light(self):
        src = new_element('source', (-75, 0, 42))
        aperture = new_element('aperture', (0, 0, 42))
        aperture = replace(aperture, params={**aperture.params, 'diameter_mm': .35})
        camera = new_element('camera', (150, 0, 42))
        peak = trace(Scene((src, aperture, camera))).power
        partial = trace(Scene((src, replace(aperture, position=(0, 1, 42)), camera))).power
        self.assertGreater(partial, .05 * peak)
        self.assertLess(partial, .3 * peak)

    def test_camera_back_rim_and_side_are_opaque_but_probe_is_two_sided(self):
        src = new_element('source', (-80, 0, 42))
        front = new_element('camera', (0, 0, 42))
        rear = new_element('camera', (80, 0, 42))
        # Default camera width is read from its public parameter; shoot at the frame.
        rim_y = front.params['width_mm']/2 + 1
        for near in (replace(front, yaw_deg=180), replace(front, position=(0, rim_y, 42)),
                     replace(front, position=(0, -4, 42), yaw_deg=90)):
            with self.subTest(near=near):
                scene = Scene((src, near, rear))
                received = trace(scene, near.id).power
                if near.position[1] == rim_y:
                    # Only the tail of the Gaussian falls inside the active area.
                    self.assertTrue(.005 < received < .05, received)
                else:
                    self.assertEqual(received, 0)
                self.assertEqual(trace(scene, rear.id).power, 0)
        probe = replace(new_element('probe', (0, 0, 42)), yaw_deg=180)
        scene = Scene((src, probe, rear))
        self.assertGreater(trace(scene, probe.id).power, .95)
        self.assertGreater(trace(scene, rear.id).power, .95)

    def test_projection_uses_rotated_source_not_world_x_and_rejects_fold(self):
        from src.assistant_optics import align_horizontal
        src = replace(new_element('source', (20, 10, 51)), yaw_deg=90, pitch_deg=4)
        a = replace(new_element('waveplate', (18, 75, 56)), roll_deg=27)
        c = replace(new_element('camera', (28, 145, 40)), yaw_deg=-90, roll_deg=19)
        candidate, _ = align_horizontal(Scene((c, src, a)))
        cam, laser, plate = candidate.elements
        np.testing.assert_allclose(cam.position, (20, 145, 51))
        np.testing.assert_allclose(plate.position, (20, 75, 51))
        self.assertEqual((laser.pitch_deg, plate.roll_deg, cam.roll_deg, cam.yaw_deg), (0, 27, 0, 90))
        self.assertEqual((cam.id, plate.params), (c.id, a.params))
        with self.assertRaises(ValueError):
            align_horizontal(Scene((src, new_element('mirror', (20, 60, 51)), c)))

    def test_miss_clear_optic_but_hit_mount_does_not_pass_unmodified(self):
        # Narrow beam hits the outer retaining ring of a filter, or the square
        # corner of a slit plate. Neither is empty space.
        src = new_element('source', (-40, 0, 42))
        src = replace(src, params={**src.params, 'waist_mm': .15})
        cam = new_element('camera', (100, 0, 42))
        for kind, center in [('nd_filter', (0, 13.2, 42)), ('slit', (0, 11, 53))]:
            with self.subTest(kind=kind):
                part = new_element(kind, center)
                self.assertLess(trace(Scene((src, part, cam))).power, 1e-9)

    def test_drop_camera_on_reflected_splitter_port_uses_that_port(self):
        src = new_element('source', (-70, 0, 42))
        bs = new_element('splitter', (0, 0, 42))
        for target, yaw in [((100, 2, 42), 0), ((1, 100, 42), 90)]:
            cam = placed_element([src,bs], bs, 'camera', target)
            self.assertAlmostEqual(cam.yaw_deg, yaw)
