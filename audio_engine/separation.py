"""Cloud Demucs adapter and conservative, residual-preserving stem remixing."""
import math
import time
import numpy as np
from scipy.signal import resample_poly
from . import dsp, vocal_mix

NAMES = ('vocals', 'drums', 'bass', 'other')
MODEL = 'htdemucs'

def separate(samples, sample_rate):
    # Imported only in the GPU image. No user audio is sent to a model API.
    import torch
    # CPU post-processing shares two reserved cores with GPU inference.
    torch.set_num_threads(2)
    from demucs.pretrained import get_model
    from demucs.apply import apply_model
    if len(samples) / sample_rate > 300:
        raise ValueError('Stem processing currently supports recordings up to five minutes.')
    if not torch.cuda.is_available():
        raise RuntimeError('CUDA GPU unavailable; separation was not performed.')
    started = time.monotonic()
    model = get_model(MODEL).eval().to('cuda')
    divisor = math.gcd(sample_rate, model.samplerate)
    converted = resample_poly(samples, model.samplerate // divisor, sample_rate // divisor, axis=0)
    if converted.shape[1] == 1:
        converted = np.repeat(converted, 2, axis=1)
    wave = torch.from_numpy(converted.T.copy()).float()
    reference = wave.mean(0)
    mean, std = reference.mean(), reference.std()
    if std < 1e-8:
        raise ValueError('Recording has insufficient signal for reliable separation.')
    normalized = (wave - mean) / std
    with torch.inference_mode():
        prediction = apply_model(model, normalized[None], device='cuda', shifts=0,
                                 split=True, segment=7, overlap=0.25, progress=False)[0]
    prediction = prediction.cpu() * std + mean
    stems = {}
    for name, tensor in zip(model.sources, prediction):
        result = resample_poly(tensor.numpy().T, sample_rate // divisor, model.samplerate // divisor, axis=0)
        if samples.shape[1] == 1:
            result = result.mean(axis=1, keepdims=True)
        stems[name] = result[:len(samples)].astype(np.float64)
    review = assess(samples, stems)
    review.update(model=MODEL, inferenceSeconds=round(time.monotonic()-started, 3),
                  gpu=torch.cuda.get_device_name(), peakGpuMemoryBytes=torch.cuda.max_memory_allocated())
    return stems, review

def assess(original, stems):
    if set(stems) != set(NAMES):
        raise ValueError('Separation did not produce the four required stems.')
    if any(x.shape != original.shape or not np.isfinite(x).all() for x in stems.values()):
        raise ValueError('Stem timing, channels or sample integrity failed.')
    rms = float(np.sqrt(np.mean(original**2)))
    residual = original - sum(stems.values())
    relative = float(np.sqrt(np.mean(residual**2)) / max(rms, 1e-12))
    return {'reconstructionErrorDb': dsp.db(relative), 'remixEligible': relative < 0.25,
            'notes': ['Reconstruction error is a technical guard, not a perceptual artifact detector.',
                      'Estimated stems can contain bleed and missing or distorted musical details.']}

def remix(original, stems, sample_rate, strategy, requested=None):
    review = assess(original, stems)
    requested = requested or {}
    if strategy not in ('hybrid', 'stems'):
        raise ValueError('Unknown stem strategy')
    if any(name not in NAMES or not math.isfinite(float(g)) or abs(float(g)) > 6 for name,g in requested.items()):
        raise ValueError('Stem gains must be finite and between -6 and +6 dB.')
    decisions = []
    if not review['remixEligible']:
        return original.copy(), ['Stem reconstruction error exceeded the conservative threshold; stereo fallback used.'], review
    # Residual-preserving hybrid: unity controls reproduce the original exactly.
    result = original.copy() if strategy == 'hybrid' else sum(stems.values()).copy()
    measurements = {}
    for name, stem in stems.items():
        analysis = dsp.analyze(stem, sample_rate)
        measurements[name] = analysis
        gain = float(requested.get(name, 0))
        # Avoid asserting an ideal vocal/instrument ratio. Default balance is preserved.
        processed, reasons = stem.copy(), []
        if analysis['bands']['low_mid'] > .30:
            cut = -min(2,(analysis['bands']['low_mid']-.30)*10)
            processed = dsp.equalize(processed, sample_rate, 350, cut)
            reasons.append(f'Low-mid energy {analysis["bands"]["low_mid"]:.1%}; 350 Hz cut {cut:.2f} dB (heuristic).')
        if analysis['bands']['presence'] > .45:
            processed = dsp.equalize(processed, sample_rate, 4500, -1.5, kind='high')
            reasons.append('Presence energy exceeds 45%; high shelf -1.5 dB (heuristic).')
        if name == 'vocals':
            processed, vocal_reasons = vocal_mix.process_vocal(processed, sample_rate)
            reasons.extend(vocal_reasons)
        elif name == 'other':
            processed, unmask_reasons = vocal_mix.unmask(processed, stems['vocals'], sample_rate)
            reasons.extend(unmask_reasons)
        delta = processed * 10**(gain/20) - stem
        result += delta * (0.5 if strategy == 'hybrid' else 1)
        decisions.extend(f'{name}: {reason}' for reason in reasons)
        if gain:
            decisions.append(f'{name}: requested {gain:+.1f} dB; hybrid applies half the processing difference.' if strategy == 'hybrid' else f'{name}: gain {gain:+.1f} dB.')
    review['stemMeasurements'] = measurements
    if strategy == 'hybrid':
        decisions.append('Hybrid preserves original reconstruction residual and blends 50% of stem processing changes.')
    return result, decisions, review
