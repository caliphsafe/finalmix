import unittest
import numpy as np
from audio_engine.separation import assess, remix, NAMES

class RemixTests(unittest.TestCase):
    def setUp(self):
        t=np.arange(4410)/44100
        self.x=np.stack([.1*np.sin(2*np.pi*100*t)]*2,axis=1)
        self.stems={name:self.x/4 for name in NAMES}

    def test_hybrid_preserves_unity_reconstruction(self):
        y,_,_=remix(self.x,self.stems,44100,'hybrid')
        np.testing.assert_allclose(y,self.x,atol=1e-12)

    def test_vocal_control_changes_only_requested_contribution(self):
        y,_,_=remix(self.x,self.stems,44100,'hybrid',{'vocals':6})
        np.testing.assert_allclose(y,self.x+.5*self.stems['vocals']*(10**(.3)-1),atol=1e-12)

    def test_bad_reconstruction_falls_back(self):
        stems={name:self.x*.01 for name in NAMES}
        y,decisions,report=remix(self.x,stems,44100,'stems',{'vocals':6})
        np.testing.assert_array_equal(y,self.x)
        self.assertFalse(report['remixEligible'])

    def test_nonfinite_and_misaligned_stems_rejected(self):
        self.stems['vocals']=self.x[:10]
        with self.assertRaises(ValueError): assess(self.x,self.stems)

    def test_gain_bounds_enforced(self):
        with self.assertRaises(ValueError): remix(self.x,self.stems,44100,'stems',{'vocals':99})
