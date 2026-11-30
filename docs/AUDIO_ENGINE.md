# 43DOU Audio Engine

## Stem milestone

An isolated L4 worker runs official htdemucs inference with seven-second segments, 25% overlap and zero random shifts. Original sample rate, channel count and duration are restored after model inference. Stem exports are float32 WAV to preserve reconstruction levels. Final masters default to PCM24.

Hybrid processing retains the original signal and adds 50% of the difference between processed and raw estimated stems. Stem mode sums processed estimates. Both preserve balance at zero gain except measured corrective EQ; neither claims an ideal vocal/instrument ratio. Reconstruction residual above 25% RMS triggers stereo fallback. This is a gross numerical guard, not perceptual artifact detection.

Compression is bypassed when measured source crest factor is at most 12 dB. This remains a simple heuristic, not a complete dynamics classifier.

Export verification decodes the actual file, checks format and timing, and measures true peak. Peak overshoot causes gain attenuation and re-rendering, up to three total passes. Failure reports the measured condition. It never relaxes the requested peak ceiling to force a pass.

Milestone 1 decodes with FFmpeg, measures the complete source, applies bounded spectral corrections, linked dynamics where selected, phase-aware mid/side width, gain staging, loudness gain constrained by oversampled peak headroom, PCM WAV rendering and post-export remeasurement.

The worker stores mix, master and JSON engineering report objects. A job completes only after duration, clipping and true-peak checks pass.

Integrated loudness and true peak use FFmpeg's BS.1770-family implementation. RMS, crest factor, phase correlation, side/mid ratio, band energy, centroid, silence and window dynamics come from decoded samples. Band energy is not labeled as vocal prominence, masking, sibilance or distortion.

Milestone 1 has no source separation, restoration, BPM/key detection, section automation, dynamic EQ, multiband compression, saturation model, reverb or delay. Related controls remain disabled.
