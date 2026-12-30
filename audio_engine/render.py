"""Verify the actual encoded file; correct measured peak overshoot before delivery."""
import numpy as np
from . import dsp

def verified_export(samples, rate, destination, settings, ceiling):
    working = samples.copy()
    corrections = []
    expected_rate = int(settings.get('sample_rate') or rate)
    expected_depth = int(settings.get('bit_depth', 24))
    expected_codec = {16:'pcm_s16le',24:'pcm_s24le',32:'pcm_f32le'}[expected_depth]
    for attempt in range(3):
        info = dsp.export_audio(working, rate, destination, settings)
        decoded, actual_rate = dsp.decode(destination)
        report = dsp.analyze(decoded, actual_rate, destination)
        difference = abs(len(decoded)/actual_rate - len(samples)/rate)
        if difference > max(.05, 2/actual_rate):
            raise RuntimeError(f'Export duration mismatch: source {len(samples)/rate:.6f}s, output {len(decoded)/actual_rate:.6f}s.')
        if actual_rate != expected_rate or decoded.shape[1] != samples.shape[1] or info['codec'] != expected_codec or info['bits'] != expected_depth:
            raise RuntimeError(f'Export format mismatch: {info}.')
        peak = report.get('true_peak_db')
        if peak is None:
            if np.max(np.abs(decoded)) < 1e-7:
                return report, corrections
            raise RuntimeError('True-peak measurement unavailable for non-silent output.')
        if peak <= ceiling and not report['clipped_samples']:
            return report, corrections
        attenuation = max(peak - ceiling, report['sample_peak_db'] - ceiling, 0) + .2
        corrections.append(f'Export pass {attempt+1}: measured {peak:.2f} dBTP; reduce {attenuation:.2f} dB and re-render to meet {ceiling:.2f} dBTP ceiling.')
        working *= 10**(-attenuation/20)
    raise RuntimeError(f'Export peak verification failed after 3 passes: {peak:.2f} dBTP (ceiling {ceiling:.2f}), clipped samples {report["clipped_samples"]}.')
