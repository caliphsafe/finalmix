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


def classify(measurements, spectral=None, standard=None, details=None):
    """Return explicit facts separately from uncertain listening-review indicators."""
    standard = standard or Standard()
    problems, review, missing = [], [], []
    required = ('integrated_lufs', 'true_peak_db', 'clipped_samples',
                'phase_correlation', 'crest_db', 'duration', 'silence_fraction')
    for key in required:
        if not number(measurements.get(key)):
            missing.append(key)
    lufs, peak = measurements.get('integrated_lufs'), measurements.get('true_peak_db')
    if number(peak) and peak > standard.true_peak_ceiling:
        problems.append({'code': 'true_peak_above_ceiling', 'measured': peak,
                         'message': 'True peak exceeds the selected output ceiling.'})
    clipped = measurements.get('clipped_samples')
    if number(clipped) and clipped > 0:
        problems.append({'code': 'samples_at_full_scale', 'measured': clipped,
                         'message': 'Decoded samples reach or exceed full scale. Lossy decoding can create overshoots; this alone does not prove permanent source clipping.'})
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
    assessment,findings=assess(measurements,spectral,details,missing)
    status = 'needs_work' if problems else 'needs_listening_review' if review or missing else 'meets_technical_targets'
    # Missing core measurements must never produce an automatic processing recommendation.
    return {'schemaVersion': 2, 'assessment':assessment,'findings':findings,'details':details,'targetAlignment':{'inLoudnessRange':number(lufs) and standard.min_lufs<=lufs<=standard.max_lufs,'note':'Delivery preference only. Loudness outside this range is not evidence that a song needs mixing.'}, 'status': status, 'standard': asdict(standard),
            'problems': problems, 'listeningFlags': review, 'missingMeasurements': missing,
            'suggestProcessing': assessment['category']=='mastering_only' and not missing,
            'measurements': measurements, 'spectralReview': spectral,
            'limitations': ['Technical screening cannot determine whether a recording was previously mixed or mastered.',
                           'Vocal and instrument balance cannot be certified from stereo measurements.',
                           'A technical pass is not proof of professional sound quality.',
                           'Reaching a loudness target remains subject to the existing distortion and peak safeguards.']}


def assess(m,spectral,details,missing):
    findings=[];d=details or {};bands=m.get('bands') or {}
    def add(domain,severity,evidence,meaning,action):
        findings.append({'domain':domain,'severity':severity,'evidence':evidence,'meaning':meaning,'action':action})
    loud=m.get('integrated_lufs');peak=m.get('true_peak_db');crest=m.get('crest_db');corr=m.get('phase_correlation')
    add('Loudness','information',f"Integrated loudness: {loud} LUFS; true peak: {peak} dBTP.",'A finished master can be quieter or louder than the project delivery target.','Preserve an approved master unless album consistency or peak headroom requires a change.')
    add('Dynamics','review' if number(crest) and crest<5 else 'information',f"Crest factor: {crest} dB; loudness range: {m.get('loudness_range_lu')} LU; window dynamic range: {m.get('window_dynamic_range_db')} dB.",'These describe density and variation, not whether compression is artistically correct.','Avoid adding compression to already dense material; preserve deliberate verse/chorus contrasts.')
    add('Tonal balance','information',', '.join(f"{k}: {v*100:.1f}%" for k,v in bands.items() if number(v)) or 'Band distribution unavailable.','Band proportions depend on instruments, key and genre.','Compare with a confirmed reference before making broad EQ changes.')
    add('Stereo / mono','review' if number(corr) and corr<0 else 'information',f"Correlation: {corr}; side/mid ratio: {m.get('side_mid_ratio')}; mono RMS: {m.get('mono_rms_db')} dBFS.",'Negative correlation can indicate cancellation, but brief negative passages may be intentional.','Review flagged passages in mono before widening or remixing.')
    mix=[]
    if d.get('brightFraction',0)>.35 and bands.get('presence',0)+bands.get('air',0)>.45:
        mix.append('Persistent upper-frequency concentration')
        add('Clarity','review',f"High-band dominance in {d['brightFraction']*100:.1f}% of active time.",'Possible harshness or bright instrumentation; stereo analysis cannot assign this to vocals.','Audition the marked passages. If confirmed, use conservative dynamic EQ or edit the relevant stem.')
    if d.get('mudFraction',0)>.35 and bands.get('low_mid',0)>.32:
        mix.append('Persistent low-mid concentration')
        add('Clarity','review',f"250–500 Hz concentration in {d['mudFraction']*100:.1f}% of active time.",'Possible muddiness or an intentionally warm arrangement, not proof of masking.','Compare against the album reference; begin with a small, broad cut rather than rebalancing every stem.')
    repair=d.get('negativePhaseFraction',0)>.35 or (d.get('denseFraction',0)>.6 and d.get('longestFullScaleRunSamples',0)>=8)
    if d.get('fullScaleRuns',0):add('Peak structure','review',f"{d['fullScaleRuns']} runs of 3+ samples near full scale; longest {d['longestFullScaleRunSamples']} samples.",'Repeated full-scale runs may indicate limiting or clipping. Decode overshoots and intended distortion remain possible.','Listen for damage and use the original mix/stems when available. A limiter cannot restore lost information.')
    if spectral and spectral.get('resonances'):
        add('Resonances','review',', '.join(f"{p['hz']:.0f} Hz ({p.get('prominenceDb',0):.1f} dB local prominence)" for p in spectral['resonances']),'A narrow peak may be a musical harmonic; it is not automatically a defect.','Inspect and listen before notching. Do not remove harmonics merely to satisfy a curve.')
    add('Silence / recording','information',f"Quiet-window RMS: {m.get('quiet_window_rms_db')} dBFS; quiet-window fraction: {m.get('silence_fraction')}; DC offset: {d.get('dcOffsetDb')} dBFS.",'Quiet passages include intentional fades and breaks; this is not an isolated noise-floor or noise-reduction diagnosis.','Check intros, outros and pauses before trimming or denoising. Do not remove ambience purely because it measures above silence.')
    add('Vocal / instrument balance','unavailable','No isolated stem measurements were collected during this CPU review.','Vocal level, sibilance attribution and inter-instrument masking cannot be confirmed from stereo energy alone.','Choose Full Stems or PRO with supplied stems when you hear an element-level issue. The render then performs actual stem analysis.')
    if missing or (number(m.get('silence_fraction')) and m['silence_fraction']>.8):category='insufficient_evidence';summary='Insufficient active audio or measurements for a reliable recommendation.'
    elif repair:category='repair_review';summary='Potential phase or peak-structure problems deserve an engineer’s review before louder mastering.'
    elif mix:category='mix_review';summary='Multiple time-local measurements suggest a possible balance issue. Confirm by listening before remixing.'
    elif number(peak) and peak>-.95:category='mastering_only';summary='The mix may already be finished. Peak headroom could be adjusted without separating or remixing it.'
    elif number(loud) and (loud<-18 or (number(crest) and crest>18)):category='mastering_only';summary='A dynamic or quiet mix may benefit from mastering, but these levels can also be intentional. No confirmed reason to remix.'
    else:category='finished_candidate';summary='No strong measured reason to remix. This could be an existing master or a well-balanced premaster; preserve it unless you want album alignment.'
    return {'category':category,'summary':summary,'certainty':'Heuristic screening, not a calibrated probability or knowledge of production history.','mixReasons':mix},findings


def analyze_file(path, standard=None, cancel=None):
    """Full-recording CPU analysis using the existing decoder and measurement engine."""
    x, sr = dsp.decode(path, cancel)
    measurements = dsp.analyze(x, sr, path, cancel)
    if cancel and cancel.is_set():
        raise RuntimeError('Processing cancelled')
    from .review_details import detail
    return classify(measurements, mix_guard.inspect(x, sr), standard, detail(x,sr))
