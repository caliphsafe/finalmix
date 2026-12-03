import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from audio_engine import render

class RenderTests(unittest.TestCase):
    def test_export_rejects_invalid_samples_before_encoding(self):
        from audio_engine import dsp
        for invalid in (np.nan,np.inf,-np.inf):
            x=np.zeros((44100,2)); x[50,0]=invalid
            with tempfile.TemporaryDirectory() as folder, patch.object(dsp,'run') as encoder:
                with self.assertRaisesRegex(ValueError,'non-finite'):
                    render.verified_export(x,44100,Path(folder)/'master.wav',{'bit_depth':24},-1)
                encoder.assert_not_called()

    def test_compressed_signal_followed_by_silence_stays_finite(self):
        from audio_engine import dsp
        rate=44100
        rng=np.random.default_rng(43)
        x=np.zeros((rate*12,2)); x[:rate*5]=rng.normal(0,.12,(rate*5,2))
        analysis=dsp.analyze(x,rate)
        mixed,_=dsp.mix(x,rate,{'auto_correct':False,'compression':.12},analysis)
        self.assertTrue(np.isfinite(mixed).all())
        self.assertEqual(float(np.max(np.abs(mixed[rate*6:]))),0)
        with tempfile.TemporaryDirectory() as folder:
            report,_=render.verified_export(mixed,rate,Path(folder)/'master.wav',{'bit_depth':24},-1)
        self.assertLessEqual(report['true_peak_db'],-1)
        self.assertEqual(report['clipped_samples'],0)

    def test_negative_roundoff_in_energy_does_not_propagate_nan(self):
        from audio_engine import dsp
        original=dsp.ndimage.uniform_filter1d
        calls=0
        def roundoff(*args,**kwargs):
            nonlocal calls
            value=original(*args,**kwargs);calls+=1
            if calls==1:value[-100:]=-1e-16
            return value
        x=np.zeros((44100,2));x[:1000]=.1
        with patch.object(dsp.ndimage,'uniform_filter1d',side_effect=roundoff):
            result,_=dsp.mix(x,44100,{'auto_correct':False,'compression':.12},dsp.analyze(x,44100))
        self.assertTrue(np.isfinite(result).all())

    def test_real_hot_high_frequency_audio_is_attenuated_and_verified(self):
        rate=44100
        t=np.arange(rate)/rate
        x=np.stack([1.15*np.sin(2*np.pi*997*t), .95*np.sin(2*np.pi*16001*t+.7)],axis=1)
        with tempfile.TemporaryDirectory() as folder:
            report, changes=render.verified_export(x,rate,Path(folder)/'master.wav',{'bit_depth':24,'sample_rate':48000},-1)
        self.assertTrue(changes)
        self.assertLessEqual(report['true_peak_db'],-1)
        self.assertEqual(report['clipped_samples'],0)
        self.assertAlmostEqual(report['duration'],1,places=4)

    def test_duration_failure_is_not_hidden(self):
        x=np.zeros((44100,2))
        with tempfile.TemporaryDirectory() as folder, patch.object(render.dsp,'decode',return_value=(x[:100],44100)):
            with self.assertRaisesRegex(RuntimeError,'duration mismatch'):
                render.verified_export(x,44100,Path(folder)/'master.wav',{'bit_depth':24},-1)
