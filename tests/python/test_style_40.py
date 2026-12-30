import unittest
import numpy as np
from audio_engine import style_40

class Style40Tests(unittest.TestCase):
    def stems(self):
        sr=16000;t=np.arange(sr*2)/sr
        return sr,{k:np.repeat((.05*np.sin(2*np.pi*f*t))[:,None],2,axis=1) for k,f in [('vocals',800),('drums',1200),('bass',70),('other',2500)]}
    def test_shape_headroom_and_no_ambience(self):
        sr,stems=self.stems();y,logs,report,processed=style_40.process(sum(stems.values()),stems,sr,{'artifactCaution':True})
        self.assertEqual(y.shape,stems['vocals'].shape);self.assertTrue(np.isfinite(y).all());self.assertLessEqual(np.max(np.abs(y)),10**(-6/20)+1e-10)
        self.assertEqual(report['effectiveStrategy'],'stems');self.assertEqual(set(processed),set(stems))
        processors=[p['processor'] for d in report['stemEngineering'].values() for p in d['processors']]
        self.assertNotIn('upper_bass_harmonics',processors);self.assertNotIn('vocal_gated_sample_rate_texture',processors)
        self.assertFalse(any('reverb' in p or 'delay' in p or 'width' in p for p in processors))
        np.testing.assert_array_equal(processed['bass'],stems['bass'])
    def test_missing_role_rejected(self):
        sr,stems=self.stems();stems['vocals']*=0
        with self.assertRaisesRegex(ValueError,'audible'):style_40.process(sum(stems.values()),stems,sr,{})
    def test_activity_releases_in_gap(self):
        sr=16000;t=np.arange(sr*3)/sr;x=np.sin(2*np.pi*1000*t)[:,None]*.1;x[sr:]=0
        gate=style_40.activity(x,sr)
        self.assertGreater(gate[sr//2],.9);self.assertLess(gate[-1],.001)
