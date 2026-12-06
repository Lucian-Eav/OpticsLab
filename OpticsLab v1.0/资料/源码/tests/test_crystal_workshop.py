"""Independent image-plane, phase, optical-port and physical-scene checks."""
import unittest

import numpy as np

from src.experiments import crystal_workshop as lab
from src.views.crystal_workbenches import SCENES
from src.views.bench_scenes import _Layout


def centroid(camera):
    weights = camera.data
    x = np.linspace(*camera.xlim, weights.shape[1])
    y = np.linspace(*camera.ylim, weights.shape[0])
    return np.array((np.average(x, weights=weights.sum(axis=0)),
                     np.average(y, weights=weights.sum(axis=1))))


class CrystalWorkshop(unittest.TestCase):
    def setUp(self):
        self.c, self.p = (e.defaults() for e in lab.EXPERIMENTS)

    def test_calcite_textbook_walkoff_phase_and_rotation_observed_on_detector(self):
        for rotation, expected in [(0,[-89.5653,0]),(90,[0,-89.5653]),(180,[89.5653,0])]:
            v = self.c | {'rotation':rotation,'target':2,'analyzer':1}
            o = lab.calcite(v|{'alpha':rotation+90}).panels[0]
            e = lab.calcite(v|{'alpha':rotation}).panels[0]
            np.testing.assert_allclose(centroid(o), [0.,0.], atol=1e-6)
            np.testing.assert_allclose(centroid(e)-centroid(o), expected, atol=.002)
            self.assertAlmostEqual(o.data.sum(),e.data.sum(),places=8)
        g = lab.slab_geometry(self.c)
        self.assertAlmostEqual(g.effective,1.5243469,places=6)
        self.assertAlmostEqual(g.cycles,227.47854,places=5)
        self.assertAlmostEqual(g.tilt,5.11806,places=5)

    def test_slab_axis_limits_and_indicatrix(self):
        along = lab.slab_geometry(self.c|{'cut':90})
        across = lab.slab_geometry(self.c|{'cut':0})
        self.assertAlmostEqual(along.cycles,0.,places=9)
        self.assertAlmostEqual(along.dx,0.)
        self.assertAlmostEqual(across.effective,lab.NE)
        self.assertAlmostEqual(across.dx,0.,places=8)
        q = lab.calcite(self.c|{'rotation':90}).panels[1]
        x,y,_ = q.paths[0]
        self.assertLess(abs(x[1]),1e-9)
        self.assertAlmostEqual(y[1],1.5243469,places=6)
        double_plate = lab.slab_geometry(self.c|{'thickness':1.5})
        self.assertAlmostEqual(double_plate.cycles,1.5*227.47853673,places=6)
        self.assertAlmostEqual(double_plate.dx,-1.5*89.565296,places=5)

    def test_measured_distance_independent_of_optical_prediction(self):
        v = self.c|{'ax':0.,'ay':0.,'bx':30.,'by':40.,'cursor':1}
        first = lab.calcite(v)
        second = lab.calcite(v|{'rotation':50.,'thickness':1.5,'cursor':0})
        self.assertEqual(first.readings[0][1],'50.00 μm')
        self.assertEqual(first.readings[0],second.readings[0])
        self.assertNotEqual(first.readings[-2],second.readings[-2])
        self.assertEqual((first.panels[0].pick_x,first.panels[0].pick_y),('bx','by'))
        self.assertEqual((second.panels[0].pick_x,second.panels[0].pick_y),('ax','ay'))
        self.assertEqual(first.panels[0].probes,[('A',0.,0.),('B',30.,40.)])
        self.assertEqual(lab.calcite(v|{'ax':30.}).readings[0][1],'40.00 μm')

    def test_prism_angle_from_separate_photos_at_two_distances(self):
        for kind, expected in [(1,(2.6317701,-2.6526170)),(2,(0.,-2.6526170))]:
            v = self.p|{'prism':kind}
            for polar,angle in zip((0,90),expected):
                x1 = centroid(lab.prisms(v|{'z':100,'input_angle':polar}).panels[0])[0]
                x2 = centroid(lab.prisms(v|{'z':300,'input_angle':polar}).panels[0])[0]
                self.assertAlmostEqual(np.rad2deg(np.arctan((x2-x1)/200)),angle,places=5)
            reading = lab.prisms(v)
            observed = lab.spot_centres(reading.panels[0].data,lab.PRISM_X)
            self.assertAlmostEqual(lab.angular_gap(*observed,160), abs(expected[1]-expected[0]),places=5)
            moved = lab.prisms(v|{'bx':0.,'ax':0.})
            self.assertEqual(reading.readings[1],moved.readings[1])
            self.assertNotEqual(reading.readings[2],moved.readings[2])
            self.assertIsNone(lab.spot_centres(lab.prisms(v|{'input_angle':90}).panels[0].data,lab.PRISM_X))

    def test_glan_tir_and_rossed_input_preserve_physical_ports(self):
        v = self.p|{'prism':0}
        rejected = lab.prisms(v|{'input_angle':0})
        self.assertLess(rejected.panels[0].data.max(),1e-16)
        passed = lab.prisms(v|{'input_angle':90}).panels[0]
        self.assertGreater(passed.data.max(),.9)
        self.assertLess(passed.data.max(),1.)
        self.assertAlmostEqual(lab.prism_geometry(v).critical,69.16938,places=5)
        below = lab.prisms(v|{'input_angle':0,'glan_angle':60}).panels[0]
        self.assertGreater(below.data.max(),.95)
        self.assertAlmostEqual(lab.prisms(v).panels[0].data.sum(),.5*passed.data.sum(),places=7)
        self.assertIsNone(lab.spot_centres(passed.data,lab.PRISM_X))

    def test_native_views_share_camera_and_ray_geometry(self):
        def draw(key, values):
            s = _Layout(lab.WAVELENGTH)
            r = getattr(lab,key)(values)
            SCENES[key](s,values,r)
            return s
        hidden = draw('calcite',self.c)
        crystal = draw('calcite',self.c|{'rotation':90,'paths':1})
        self.assertFalse(hidden.beams)
        self.assertGreater(len(crystal.beams),2)
        e_exit = [b for b in crystal.beams if b.get('color')=='#75dbe4'][-1]
        self.assertAlmostEqual(e_exit['a'][1],0.,places=9)
        self.assertLess(e_exit['a'][2],1.25)
        self.assertAlmostEqual(e_exit['a'][2],e_exit['b'][2])
        for kind in range(3):
            joined = draw('prisms',self.p|{'prism':kind})
            opened = draw('prisms',self.p|{'prism':kind,'dissect':1})
            faces = [p for p in joined.parts if p['kind']=='prism']
            self.assertEqual(len(faces),2)
            np.testing.assert_array_equal(faces[0]['polygon'][:2],faces[1]['polygon'][[0,2]])
            self.assertFalse(np.allclose(faces[0]['pos'],next(p for p in opened.parts if p['kind']=='prism')['pos']))
            for s in (joined,opened):
                detector = next(p for p in s.parts if p['kind']=='screen')
                self.assertGreater(np.ptp(detector['texture']),20)
            self.assertIn('z',[h[0] for h in joined.scene['handles']])


if __name__ == '__main__':
    unittest.main()
