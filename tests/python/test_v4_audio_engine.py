import unittest, tempfile, json, os
from pathlib import Path
from unittest.mock import patch
import numpy as np
from audio_engine import engine_v4 as e, dsp, separation, render

class AudioEngineerTests(unittest.TestCase):
    sr=48000
    def setUp(self):
        self.t=np.arange(self.sr*2)/self.sr
    def tone(self,f,a=.1):
        return np.repeat((a*np.sin(2*np.pi*f*self.t))[:,None],2,axis=1)
    def test_eq_gain(self):
        x=self.tone(1000); y=e.eq(x,self.sr,1000,-6,1)
        self.assertAlmostEqual(e.db(e.rms(y[4800:])/e.rms(x[4800:])), -6,delta=.05)
    def test_filter(self):
        x=self.tone(20); y=e.filt(x,self.sr,100)
        self.assertLess(e.rms(y[4800:])/e.rms(x[4800:]),.05)
    def test_compressor(self):
        x=self.tone(1000,.5); y,gr=e.compress(x,self.sr,-24,2,10,100,6)
        self.assertGreater(gr,5); self.assertLessEqual(gr,6.0001); self.assertLess(e.rms(y),e.rms(x))
    def test_sidechain_silence(self):
        x=self.tone(80); y,gr=e.dynamic_band(x,self.sr,35,125,-20,2,3,np.zeros_like(x))
        np.testing.assert_array_equal(x,y); self.assertEqual(gr,0)
    def test_sidechain_active_reduces_band(self):
        x=self.tone(80,.2); key=self.tone(80,.4); key[self.sr:]=0
        y,gr=e.dynamic_band(x,self.sr,35,125,-30,3,2.5,key,5,90)
        self.assertGreater(gr,2); self.assertLessEqual(gr,2.5001)
        self.assertLess(e.rms(y[self.sr//4:self.sr//2]),e.rms(x[self.sr//4:self.sr//2]))
        np.testing.assert_allclose(y[-4800:],x[-4800:],atol=1e-5)
    def test_vocal_ride_does_not_raise_silence(self):
        x=self.tone(440,.04); x[self.sr:]=0
        y=e.ride(x,self.sr,-20,1.5); np.testing.assert_array_equal(y[self.sr:],x[self.sr:]); self.assertGreater(e.rms(y[:self.sr//2]),e.rms(x[:self.sr//2]))
    def test_stereo_imaging_preserves_mid(self):
        x=self.tone(60,.1); x[:,1]*=.5
        y=e.image(x,self.sr,1,100)
        np.testing.assert_allclose(y.mean(axis=1),x.mean(axis=1),atol=1e-12)
        self.assertLess(e.rms(y[:,0]-y[:,1]),e.rms(x[:,0]-x[:,1]))
    def test_distinct_stem_processing_and_json(self):
        voice=self.tone(2100,.025)+self.tone(7000,.02)
        drums=self.tone(80,.12)*(np.mod(self.t,.25)<.035)[:,None]
        bass=self.tone(55,.17)*np.where(self.t<1,.2,1)[:,None]
        other=self.tone(2100,.12)+self.tone(350,.04)
        stems=dict(vocals=voice,drums=drums,bass=bass,other=other)
        orig=sum(stems.values()); y,decisions,report=separation.remix(orig,stems,self.sr,'stems')
        self.assertTrue(report['remixEligible']); self.assertTrue(np.isfinite(y).all()); self.assertEqual(y.shape,orig.shape)
        details=report['stemEngineering']; json.dumps(report,allow_nan=False)
        self.assertGreater(details['vocals']['automaticGainDb'],0)
        self.assertIn('kick_sidechain',[p['processor'] for p in details['bass']['processors']]); self.assertIn('vocal_unmask',[p['processor'] for p in details['other']['processors']])
        self.assertFalse(np.array_equal(y,orig))
    def test_hybrid_identity_and_manual(self):
        x=self.tone(100); stems={n:x/4 for n in separation.NAMES}
        y,_,_=separation.remix(x,stems,self.sr,'hybrid'); np.testing.assert_array_equal(y,x)
        y,_,_=separation.remix(x,stems,self.sr,'hybrid',{'vocals':6}); np.testing.assert_allclose(y,x+.5*x/4*(10**.3-1),atol=1e-12)
    def test_bad_reconstruction(self):
        x=self.tone(100); y,_,r=separation.remix(x,{n:x*.01 for n in separation.NAMES},self.sr,'stems'); np.testing.assert_array_equal(y,x); self.assertFalse(r['remixEligible'])
    def test_multiband_bypass(self):
        x=self.tone(100)+self.tone(1000); y,_=e.multiband(x,self.sr,ratio=1); np.testing.assert_allclose(x,y,atol=1e-12)
    def test_warm_master_export(self):
        x=self.tone(440,.12)+self.tone(70,.05)
        y,decisions=dsp.mix(x,self.sr,{'low_db':.8,'high_db':-.5},dsp.analyze(x,self.sr)); self.assertTrue(any('master_saturation' in d for d in decisions))
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'mix.wav'; dsp.write_float(p,y,self.sr); a=dsp.analyze(y,self.sr,p)
            z,_=dsp.master(y,self.sr,-11,-1.15,a); after,_=render.verified_export(z,self.sr,Path(folder)/'out.wav',{'bit_depth':24},-1)
            self.assertLessEqual(after['true_peak_db'],-1); self.assertEqual(after['clipped_samples'],0); self.assertEqual(z.shape,x.shape)
    def test_legacy_switch(self):
        x=self.tone(440); a=dsp.analyze(x,self.sr)
        with patch.dict(os.environ,{'FINALMIX_ENGINE':'v3'}):
            _,decisions=dsp.mix(x,self.sr,{},a)
        self.assertFalse(any('adaptive premaster' in d for d in decisions))
    def test_mono_and_low_rate(self):
        for sr in (8000,44100,96000):
            x=np.sin(2*np.pi*500*np.arange(sr)/sr)[:,None]*.1
            y,logs,_,_=e.process_stem('vocals',x,sr,{'vocals':x}); self.assertEqual(x.shape,y.shape); self.assertTrue(np.isfinite(y).all())
    def test_saturation_and_delay(self):
        x=self.tone(1000,.5); y=e.saturate(x,self.sr,3,.3); self.assertEqual(x.shape,y.shape); self.assertFalse(np.array_equal(x,y)); self.assertEqual(e.delay(x,self.sr).shape,x.shape)

    def test_additional_processor_primitives(self):
        x=self.tone(60,.4)+self.tone(1000,.2)
        h=e.restore_hum(x,self.sr,60); self.assertLess(e.rms(h[self.sr:]),e.rms(x[self.sr:]))
        clipped=e.soft_clip(x,self.sr,-6); self.assertEqual(clipped.shape,x.shape); self.assertLess(np.max(np.abs(clipped)),np.max(np.abs(x)))
        wet=e.reverb(x,self.sr,.15,.08); self.assertEqual(wet.shape,x.shape); self.assertTrue(np.isfinite(wet).all())
        self.assertGreater(e.phase_metrics(x,self.sr)['correlation'],.99)
        m,logs=e.tonal_match(x,self.tone(60,.2)+self.tone(1000,.4),self.sr); self.assertEqual(m.shape,x.shape)
