"""Time and space probes must be different samples of the same plane wave."""
import unittest

import numpy as np

from src.experiments import vector_light as lab


class VectorLight(unittest.TestCase):
    def setUp(self):
        self.v = lab.EXPERIMENTS[0].defaults()

    def test_quarter_period_handedness_and_forward_travel(self):
        for delta, sign in ((90,1),(-90,-1)):
            v = self.v | {"delta":delta}
            t = np.array([0,.25,.50,.75])
            ex,ey,hx,hy,flux = lab.fields(v,0,t)
            np.testing.assert_allclose(ex,[1,0,-1,0],atol=1e-14)
            np.testing.assert_allclose(ey,[0,sign,0,-sign],atol=1e-14)
            np.testing.assert_allclose(lab.fields(v,.25,t+.25),lab.fields(v,0,t),atol=1e-14)
            np.testing.assert_allclose(ex*hx+ey*hy,0,atol=1e-15)
            np.testing.assert_allclose(flux,1/lab.Z0)

    def test_incoherent_integration_matches_both_equal_brightness_states(self):
        t = np.arange(1024)/1024
        for delta in (0,37,90,180):
            v = self.v | {"delta":delta, "index":1.4}
            sz = lab.fields(v,.37,t)[-1]
            camera = lab.solve(v).panels[0].data
            np.testing.assert_allclose(camera,sz.mean()/lab.SENSOR_REFERENCE)
            self.assertAlmostEqual(sz.mean(),1.4/lab.Z0,places=14)
            if delta in (0,180):
                self.assertLess(sz.min(),1e-7)
            if delta==90:
                self.assertLess(np.ptp(sz),1e-15)
