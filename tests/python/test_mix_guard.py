import unittest
import numpy as np
from audio_engine import mix_guard as g, intelligence as ai, studio, engine_v4 as e

class MixGuardTests(unittest.TestCase):
    def setUp(self):
        self.sr=24000;self.t=np.arange(self.sr*2)/self.sr
    def tone(self,hz,amp=.1):
        return np.stack([amp*np.sin(2*np.pi*hz*self.t)]*2,axis=1)
    def test_silence_bypasses(self):
        x=self.tone(440,0);y,logs,report=g.correct('vocals',x,self.sr)
        np.testing.assert_array_equal(x,y);self.assertFalse(logs)
        self.assertEqual(report['brightActiveFraction'],0)
    def test_narrow_ring_is_measured_and_reduced(self):
        x=self.tone(3600)+self.tone(220,.07)
        y,logs,report=g.correct('vocals',x,self.sr)
        self.assertTrue(report['resonances']);self.assertLess(e.rms(y),e.rms(x))
        self.assertEqual(x.shape,y.shape);self.assertTrue(np.isfinite(y).all())
        self.assertTrue(any(v['processor']=='resonance_trim' for v in logs))
    def test_dark_vocal_is_not_deessed(self):
        x=self.tone(220);y,logs,report=g.correct('vocals',x,self.sr)
        self.assertFalse(logs);np.testing.assert_array_equal(y,x)
    def test_concurrent_dominance_and_solo_preservation(self):
        x=self.tone(440);quiet=x*.08;zero=x*0
        r=g.dominance({'vocals':x,'drums':quiet,'bass':quiet,'other':quiet},self.sr)
        self.assertTrue(r['vocals']['flagged']);self.assertGreaterEqual(r['vocals']['suggestedTrimDb'],-2)
        solo=g.dominance({'vocals':x,'drums':zero,'bass':zero,'other':zero},self.sr)
        self.assertFalse(solo['vocals']['flagged'])
    def test_director_and_genre_overlay_reference(self):
        p,locks,notes=ai.objectives({'mode':'reference','genre':'Hip-Hop','direction':'reduce harshness'})
        self.assertGreater(p['vocals'],0);self.assertTrue(locks['harshness'])
        controls=studio.manual_settings({'mode':'reference','channels':{'vocals':{'gainDb':-1}},'direction':'reduce vocals by 2 dB'})
        self.assertEqual(controls['vocals']['gainDb'],-3)
    def test_repeated_revision_settings_do_not_accumulate_gain(self):
        settings={'mode':'auto','channels':{'vocals':{'gainDb':1}},'direction':'reduce vocals by 2 dB'}
        self.assertEqual(studio.manual_settings(settings),studio.manual_settings(settings))
        self.assertEqual(settings['channels']['vocals']['gainDb'],1)
