import unittest

import numpy as np
from analog_optimizer.flow import rank, verify
from analog_optimizer.spice import POLICY, bandwidth, deck, harmonics


class EngineTests(unittest.TestCase):
    def test_half_power(self):
        f=np.geomspace(1,1e6,1000)
        self.assertAlmostEqual(bandwidth(f,100/np.sqrt(1+(f/1000)**2)),1000,delta=0.1)
        self.assertIsNone(bandwidth(f,np.ones_like(f)))

    def test_harmonics(self):
        a=np.arange(4096)*2*np.pi*4/4096
        h,dbc,thd=harmonics(2.5+2*np.sin(a)+0.02*np.sin(2*a))
        self.assertAlmostEqual(h,2)
        self.assertAlmostEqual(dbc[0],-40)
        self.assertAlmostEqual(thd,1)

    def test_boundaries(self):
        m=dict(gain_vv=25,rin_ohm=200000,bandwidth_hz=200000,harmonic_dbc=[-30],swing_v=2,internal_w=1)
        checks=verify(m,POLICY["baseline"])
        self.assertEqual([checks[k] for k in ("gain","rin","swing","harmonics","bandwidth")],
            ["pass","pass","pass","fail","fail"])
        contender=dict(metrics=dict(m,bandwidth_hz=201000),checks=dict(checks,bandwidth="pass"))
        self.assertLess(rank(contender),rank(dict(metrics=m,checks=checks)))

    def test_reject_new_parameter(self):
        with self.assertRaises(ValueError):
            deck(dict(POLICY["baseline"],load_ohm=1000))
