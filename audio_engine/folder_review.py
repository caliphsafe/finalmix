"""Analysis-only technical screening. Never certifies artistic mix quality.

This module does not modify audio, submit rendering jobs, or authorize Drive access.
Folder orchestration must enforce the existing ownership, quota and retention rules.
"""
from dataclasses import dataclass, asdict
import math
from . import dsp, mix_guard


@dataclass(frozen=True)
class Standard:
    min_lufs: float = -10.
    max_lufs: float = -8.
    true_peak_ceiling: float = -1.

    def __post_init__(self):
        if not all(math.isfinite(v) for v in asdict(self).values()):
            raise ValueError('Targets must be finite')
        if not -24 <= self.min_lufs <= self.max_lufs <= -8:
            raise ValueError('Invalid loudness range')
        if not -6 <= self.true_peak_ceiling <= -.3:
            raise ValueError('Invalid true-peak ceiling')


def number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def classify(measurements, spectral=None, standard=None):
    """Return explicit facts separately from uncertain listening-review indicators."""
    standard = standard or Standard()
    problems, review, missing = [], [], []
    required = ('integrated_lufs', 'true_peak_db', 'clipped_samples',
                'phase_correlation', 'crest_db', 'duration', 'silence_fraction')
    for key in required:
        if not number(measurements.get(key)):
            missing.append(key)
    lufs, peak = measurements.get('integrated_lufs'), measurements.get('true_peak_db')
    if number(lufs) and not standard.min_lufs <= lufs <= standard.max_lufs:
        problems.append({'code': 'loudness_outside_target', 'measured': lufs,
                         'message': 'Outside the selected loudness range. This alone does not mean the song is poorly mixed.'})
    if number(peak) and peak > standard.true_peak_ceiling:
        problems.append({'code': 'true_peak_above_ceiling', 'measured': peak,
                         'message': 'True peak exceeds the selected output ceiling.'})
    clipped = measurements.get('clipped_samples')
    if number(clipped) and clipped > 0:
        problems.append({'code': 'samples_at_full_scale', 'measured': clipped,
                         'message': 'Decoded samples reach or exceed full scale. Lowering gain cannot restore previously clipped information.'})
    for key, threshold, code, message in (
        ('phase_correlation', 0., 'negative_correlation', 'Possible mono cancellation. Review by ear.'),
        ('crest_db', 5., 'low_crest_factor', 'Low crest factor may indicate dense material or limited dynamics. Review by ear.'),
    ):
        value = measurements.get(key)
        if number(value) and value < threshold:
            review.append({'code': code, 'measured': value, 'message': message})
    silence = measurements.get('silence_fraction')
    if number(silence) and silence > .5:
        review.append({'code': 'mostly_quiet', 'measured': silence,
                       'message': 'More than half of the measured windows are very quiet. Review silence and arrangement before processing.'})
    if spectral is None:
        missing.append('spectral_review')
    elif spectral.get('resonances'):
        review.append({'code': 'spectral_prominence', 'message': 'Narrow high-frequency prominence detected. This may be an instrument harmonic, not an unwanted resonance.'})
    if spectral and spectral.get('brightActiveFraction', 0) > .2 and spectral.get('highBandEnergyShare', 0) > .25:
        review.append({'code': 'high_band_dominance', 'message': 'High-frequency energy is prominent in active passages. Listen for harshness; this does not identify the vocal alone.'})
    status = 'needs_work' if problems else 'needs_listening_review' if review or missing else 'meets_technical_targets'
    # Missing core measurements must never produce an automatic processing recommendation.
    return {'schemaVersion': 1, 'status': status, 'standard': asdict(standard),
            'problems': problems, 'listeningFlags': review, 'missingMeasurements': missing,
            'suggestProcessing': bool(problems) and not missing,
            'measurements': measurements, 'spectralReview': spectral,
            'limitations': ['Technical screening cannot determine whether a recording was previously mixed or mastered.',
                           'Vocal and instrument balance cannot be certified from stereo measurements.',
                           'A technical pass is not proof of professional sound quality.',
                           'Reaching a loudness target remains subject to the existing distortion and peak safeguards.']}


def analyze_file(path, standard=None, cancel=None):
    """Full-recording CPU analysis using the existing decoder and measurement engine."""
    x, sr = dsp.decode(path, cancel)
    measurements = dsp.analyze(x, sr, path, cancel)
    if cancel and cancel.is_set():
        raise RuntimeError('Processing cancelled')
    return classify(measurements, mix_guard.inspect(x, sr), standard)
