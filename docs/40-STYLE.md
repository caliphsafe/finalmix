# Custom · 40 Style

User-authored stem cleanup aesthetic, not an endorsement or recreation of any engineer's proprietary chain. Available as a mastering character in Auto or Genre mode. Select Full Stems, or supply distinct vocals, drums, bass and other/music tracks with clean track racks. Vocal + Beat alone is insufficient. New inference uses the existing GPU worker; cached and supplied stems retain CPU routing and existing quotas.

This is a dedicated pipeline, replacing generic automatic stem and premaster DSP. Manual stem gain offsets remain available. Director commands, manual DSP racks and non-neutral creative preferences are rejected rather than silently ignored. Genre remains context metadata for this fixed preset; no extra genre processing is stacked on it.

## Processing

- Music: measured vocal/music overlap gates up to 2 dB broad cuts at 300 Hz and 3 kHz, with 20 ms attack and 175 ms release. Where 2–8 kHz overlap persists, a 15% vocal-gated blend of 16 kHz down/up sampling adds restrained texture. Low-frequency content is protected by a 150 Hz high-pass on the difference signal; filter transitions mean this is not mathematically zero change below 150 Hz. Proper downsampling includes anti-alias filtering. No independent rumble cut is applied.
- Bass: original sub path is preserved. Elevated mud plus mid-bass energy can trigger a 1.5 dB cut at 200 Hz. A weak 200–4000 Hz to 40–150 Hz energy ratio can enable subtle oversampled harmonics derived from 60–120 Hz. This is a small-speaker proxy, not a speaker listening test.
- Drums: conditional low/mid transient shaping, no high shelf boost; optional 1 dB maximum glue reduction with no makeup.
- Vocals: 85 Hz, 12 dB/octave high-pass; conditional 1.5 dB boxiness cut at 400 Hz; conditional 6–8 kHz de-essing capped at 2.5 dB; conditional leveling and peak compression capped at 3 and 2 dB respectively. Actual reduction is reported, not forced. Level recovery is bounded at 2 dB. No vocal air boost is enabled.
- Sum: up to 6 dBFS sample headroom before conditional bus glue capped at 1.25 dB. Existing oversampled limiting and encoded-WAV verification enforce a -1 dBTP ceiling. Predicted limiting allowance is capped at 2 dB; this is not a guarantee of instantaneous limiter gain reduction. A quieter master is permitted when needed.
- No new reverb, delay, pitch correction or widening. Optional soft clipping stays bypassed.

## Artifact caution

The checkbox bypasses sample-rate texture and bass saturation and reduces predicted limiting allowance to 1 dB. It is saved in the job and restored when editing that version. There is no reliable perceptual watery-artifact detector. Vocal energy gates can include separation tails. These limitations remain listening decisions; the preset does not promise to restore information lost in MP3 encoding or separation.

## Release and user evaluation

No discretionary manual listening/browser tests or full-song renders are performed for this change. Existing CI and deployment safeguards remain. For user evaluation, render a short known rough mix, compare at matched volume, inspect the stem report, then make a second version with Artifact caution if the highs or tails sound smeared. Originals and earlier versions remain available within normal retention.
