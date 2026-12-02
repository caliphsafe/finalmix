import tempfile, unittest
from pathlib import Path
import numpy as np
from audio_engine import dsp, render, vocal_mix

class UpgradeTests(unittest.TestCase):
    def test_adaptive_targets_do_not_normalize_loud_input_to_minus14(self):
        self.assertEqual(dsp.mastering_target('balanced',{'integrated_lufs':-10,'crest_db':12}),-10)
        self.assertLess(dsp.mastering_target('balanced',{'crest_db':20}),dsp.mastering_target('balanced',{'crest_db':12}))

    def test_limiter_lifts_body_preserves_timing_and_verified_peaks(self):
        for sr in (44100,48000):
            t=np.arange(sr*2)/sr
            x=np.stack([.08*np.sin(2*np.pi*440*t)]*2,axis=1)
            x[sr//2]=.9; x[-100]=.8
            with tempfile.TemporaryDirectory() as folder:
                path=Path(folder)/'in.wav';dsp.write_float(path,x,sr)
                a=dsp.analyze(x,sr,path)
                y,reasons=dsp.master(x,sr,-10,-1.15,a)
                after,_=render.verified_export(y,sr,Path(folder)/'out.wav',{'bit_depth':24},-1)
            self.assertEqual(x.shape,y.shape)
            self.assertGreater(after['integrated_lufs'],a['integrated_lufs']+2)
            self.assertLessEqual(after['true_peak_db'],-1)
            self.assertEqual(after['clipped_samples'],0)
            self.assertGreater(np.sqrt(np.mean(y[:sr//4]**2)),np.sqrt(np.mean(x[:sr//4]**2)))
            self.assertLessEqual(abs(np.argmax(y[sr//2-20:sr//2+20,0])-20),1)

    def test_silent_vocal_does_not_duck_music(self):
        rng=np.random.default_rng(43); x=rng.normal(0,.1,(48000,2))
        y,reasons=vocal_mix.unmask(x,np.zeros_like(x),48000)
        np.testing.assert_array_equal(y,x); self.assertFalse(reasons)

    def test_concurrent_presence_is_reduced_but_bass_is_preserved(self):
        sr=48000;t=np.arange(sr*2)/sr
        music=np.stack([.1*np.sin(2*np.pi*2000*t)+.1*np.sin(2*np.pi*80*t)]*2,axis=1)
        voice=np.stack([.04*np.sin(2*np.pi*2100*t)]*2,axis=1);voice[sr:]=0
        y,reasons=vocal_mix.unmask(music,voice,sr)
        self.assertTrue(reasons)
        self.assertLess(np.std(y[:sr//2]),np.std(music[:sr//2]))
        np.testing.assert_allclose(y[sr+sr//2:],music[sr+sr//2:],atol=1e-7)

    def test_vocal_burst_control_is_finite_and_bounded(self):
        sr=44100;t=np.arange(sr)/sr
        x=np.stack([.15*np.sin(2*np.pi*7000*t)]*2,axis=1)
        y,reasons=vocal_mix.process_vocal(x,sr)
        self.assertTrue(reasons);self.assertTrue(np.isfinite(y).all())
        self.assertGreater(np.std(y)/np.std(x),.65)
        self.assertLess(np.std(y),np.std(x))

    def test_unlimited_mono_preserves_waveform_at_96k(self):
        sr=96000;t=np.arange(sr)/sr
        x=(.2*np.sin(2*np.pi*997*t))[:,None]
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'source.wav';dsp.write_float(path,x,sr)
            a=dsp.analyze(x,sr,path)
            y,_=dsp.master(x,sr,a['integrated_lufs'],-1.15,a)
        self.assertEqual(x.shape,y.shape)
        self.assertLess(np.sqrt(np.mean((y[100:-100]-x[100:-100])**2)),1e-5)

    def test_silence_master_is_exact_bypass(self):
        x=np.zeros((48000,2))
        y,_=dsp.master(x,48000,-9,-1.15,{'integrated_lufs':None})
        np.testing.assert_array_equal(x,y)
