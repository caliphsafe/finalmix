import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from audio_engine import render

class RenderTests(unittest.TestCase):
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
