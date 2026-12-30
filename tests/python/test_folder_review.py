import copy
import unittest
import tempfile
from pathlib import Path
import numpy as np
from audio_engine import dsp
from audio_engine.folder_review import Standard, classify, analyze_file


class FolderReviewTests(unittest.TestCase):
    def setUp(self):
        self.measurements = dict(integrated_lufs=-9., true_peak_db=-1., clipped_samples=0,
                                 phase_correlation=.7, crest_db=10., duration=180., silence_fraction=.02)
        self.spectral = dict(resonances=[], brightActiveFraction=.1, highBandEnergyShare=.1)

    def check(self, **changes):
        return classify({**self.measurements, **changes}, self.spectral)

    def test_technical_pass_does_not_certify_art(self):
        result = self.check()
        self.assertEqual(result['status'], 'meets_technical_targets')
        self.assertFalse(result['suggestProcessing'])
        self.assertTrue(result['limitations'])

    def test_loudness_boundaries_inclusive(self):
        for value in (-10., -8.):
            self.assertEqual(self.check(integrated_lufs=value)['status'], 'meets_technical_targets')
        for value in (-10.01, -7.99):
            self.assertFalse(self.check(integrated_lufs=value)['targetAlignment']['inLoudnessRange'])
            self.assertEqual(self.check(integrated_lufs=value)['assessment']['category'], 'finished_candidate')

    def test_peak_violation(self):
        result = self.check(true_peak_db=-.5)
        self.assertTrue(result['suggestProcessing'])
        self.assertEqual(result['problems'][0]['code'], 'true_peak_above_ceiling')

    def test_uncertain_flags_require_listening(self):
        self.assertEqual(self.check(phase_correlation=-.2)['status'], 'needs_listening_review')
        self.assertFalse(self.check(crest_db=3.)['suggestProcessing'])

    def test_missing_or_nonfinite_cannot_pass(self):
        for value in (None, float('nan'), float('inf'), True):
            result = self.check(integrated_lufs=value)
            self.assertEqual(result['status'], 'needs_listening_review')
            self.assertFalse(result['suggestProcessing'])

    def test_problem_with_missing_measurements_not_auto_selected(self):
        self.assertFalse(self.check(integrated_lufs=None, true_peak_db=0.)['suggestProcessing'])

    def test_spectral_flags_do_not_automatically_reject_music(self):
        result = classify(self.measurements, {**self.spectral, 'resonances': [{'hz': 3000}]})
        self.assertEqual(result['status'], 'needs_listening_review')
        self.assertFalse(result['suggestProcessing'])

    def test_no_mutation(self):
        before = copy.deepcopy(self.measurements)
        classify(self.measurements, self.spectral)
        self.assertEqual(before, self.measurements)

    def test_invalid_standards_rejected(self):
        for settings in ({'min_lufs': -7}, {'true_peak_ceiling': 0}, {'max_lufs': float('nan')}):
            with self.assertRaises(ValueError):
                Standard(**settings)

    def test_real_audio_analysis_preserves_source(self):
        sr = 44100
        t = np.arange(sr*2)/sr
        x = np.stack([.02*np.sin(2*np.pi*220*t)]*2, axis=1)
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)/'quiet.wav'
            dsp.write_float(source, x, sr)
            original = source.read_bytes()
            result = analyze_file(source)
            self.assertEqual(source.read_bytes(), original)
            self.assertEqual(result['measurements']['duration'], 2.)
            self.assertLess(result['measurements']['integrated_lufs'], -10.)
            self.assertEqual(result['assessment']['category'], 'mastering_only')
            self.assertNotIn('loudness_outside_target', [p['code'] for p in result['problems']])
