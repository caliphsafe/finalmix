# Mixing and mastering upgrade, December 1, 2026

## Evidence and design decisions

Official engineering references reviewed:
- iZotope, Mixing vocals: 8 steps to a pro vocal sound: https://izotope.com/community/blog/mixing-vocals-what-makes-a-professional-vocal-sound
- FabFilter Pro-L 2 recommended workflow: https://www.fabfilter.com/help/pro-l/using/recommendedworkflow
- FabFilter input/output and loudness-bias guidance: https://www.fabfilter.com/help/pro-l/using/outputoptions
- FabFilter true peak guidance: https://www.fabfilter.com/help/pro-l/using/truepeaklimiting
- FabFilter spectral dynamics: https://www.fabfilter.com/help/pro-q/using/spectral-dynamics
- FFmpeg limiter implementation options: https://ffmpeg.org/ffmpeg-filters.html#alimiter

References inform workflow, not copied proprietary algorithms. A fixed loudness normalization target does not establish mastering quality. Improve component balance before final limiting; inspect dynamics, true peaks and timing; compare at matched loudness; listen for pumping, dullness and separation artifacts.

## Implemented in this revision

- Adaptive style goals: Clean -12, Balanced/Warm/Wide -11, Punchy -10, Loud -9 LUFS. High crest factor reduces the goal by 2 LU. Already-loud sources retain a goal up to -9 LUFS. These are adjustable design heuristics, not universal standards or promises of achieved loudness.
- Linked lookahead peak limiting at 4x sample rate, 5 ms attack, 80 ms release, automatic normalization disabled, latency compensated. Predicted peak reduction is bounded to at most 5 dB and less for low-crest material. Encoded-file verification remains independent; true-peak corrections may reduce the achieved loudness.
- Conditional DC removal above -60 dBFS.
- Stem vocal dynamics: up to 3 dB envelope compression when active level spread exceeds 10 dB; high-band bursts receive up to 3 dB attenuation. This is an energy heuristic, not reliable phoneme/sibilance recognition.
- Other-instrument stem: up to 1.5 dB presence-band reduction triggered by simultaneous vocal energy, bypassing negligible bands. Hybrid blends half the processing difference and preserves reconstruction residual. Does not claim perfect masking detection.
- Cloud-rendered level-matched original/master previews, with unchanged full-level master downloads. No browser audio engineering. Previews expire with the project.
- Diagnostic jobs isolated from owner job admission/history, plus expired-project recovery.

## Acceptance and limitations

Controlled tests cover timing, 44.1/48 kHz limiting, exported true peak, loudness improvement, silent-vocal bypass, negligible-band bypass, active-band reduction and finite bounded vocal dynamics. Full automated suite: 32 Python tests; deployment results tracked separately.

The authorized original and estimated stems were recovered through the private studio for full-song developer regression. Stereo test: source -9.72 LUFS / +1.24 dBTP; upgraded output -10.26 LUFS / -1.08 dBTP, zero clipping, unchanged 206.215-second duration. Listening validation remains required; these measurements do not establish perceptual quality. This release does not complete V3: reference matching, advanced DAW, section automation, perceptual separation-artifact detection, genre detection and natural-language engineering remain outstanding. Do not infer commercial/professional sonic quality from technical checks.

## Artist-supplied creative references
Drake: Tuscan Leather; Virginia Beach; Hold On, We're Going Home; Heat Of The Moment; 9; Chicago Freestyle. These are identification/creative references only. No reference audio has been obtained or acoustically analyzed, and no measured curves/LUFS values are attributed to them. They must not be used as a claim of automatic reference matching.
