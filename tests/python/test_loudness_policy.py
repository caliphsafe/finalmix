import tempfile
import unittest
from pathlib import Path
import numpy as np
from audio_engine import intelligence as ai, dsp, render

class LoudnessPolicyTests(unittest.TestCase):
    def test_all_automatic_styles_and_modes(self):
        for style in ai.STYLES:
            for mode in ('auto','genre','pro','reference'):
                for crest in (8,22):
                    target=ai.target_lufs(style,{'crest_db':crest,'integrated_lufs':-18},{'mode':mode})
                    self.assertGreaterEqual(target,-10)
                    self.assertLessEqual(target,-8)
        self.assertEqual(ai.target_lufs('balanced',{},{}),-9)

    def test_reference_is_bounded(self):
        for level in (-30,-4):
            target=ai.target_lufs('reference',{}, {'mode':'reference','referenceIntensity':1}, {'integratedLufs':level})
            self.assertEqual(target,-10 if level==-30 else -8)

    def test_explicit_targets_and_director_locks_are_honored(self):
        self.assertEqual(ai.target_lufs('balanced',{}, {'targetLufs':-14}),-14)
        target=ai.target_lufs('balanced',{'integrated_lufs':-16},{'mode':'director','direction':'no louder'})
        self.assertEqual(target,-16)
        self.assertEqual(ai.loudness_result(target,{'integrated_lufs':-16})['status'],'explicit_override')

    def test_measured_outcomes_not_requested_targets(self):
        for level in (-10,-9,-8):
            self.assertEqual(ai.loudness_result(-9,{'integrated_lufs':level})['status'],'in_range')
        for level in (-10.01,-7.99):
            self.assertEqual(ai.loudness_result(-9,{'integrated_lufs':level})['status'],'safety_limited')
        for level in (None,float('nan')):
            self.assertEqual(ai.loudness_result(-9,{'integrated_lufs':level})['status'],'unmeasurable')

    def test_real_encoded_master_reaches_range_without_peak_violation(self):
        sr=48000;t=np.arange(sr*2)/sr
        x=np.stack([.1*np.sin(2*np.pi*440*t)]*2,axis=1)
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder)/'source.wav';dsp.write_float(source,x,sr)
            before=dsp.analyze(x,sr,source)
            y,_=dsp.master(x,sr,ai.target_lufs('balanced',before,{}),-1.15,before)
            after,_=render.verified_export(y,sr,Path(folder)/'master.wav',{'bit_depth':24},-1)
        self.assertTrue(ai.loudness_result(-9,after)['inRange'])
        self.assertLessEqual(after['true_peak_db'],-1)
        self.assertEqual(after['clipped_samples'],0)
        self.assertEqual(y.shape,x.shape)
