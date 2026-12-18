# Testing

## Active-job recovery

Cloud workflow [46577117380](https://github.com/caliphsafe/finalmix/actions/runs/46577117380) found exactly one active reservation, stuck in evaluating for 184.5 minutes against a 20-minute deadline. Cancellation and conditional storage update succeeded: recovered 1, still active 0, errors 0. The recovery operation did not read audio or delete projects. Fourteen web tests, TypeScript and production build pass, including deadline boundaries, fresh/terminal preservation, cancellation failure, cancellation-before-release ordering, and late completion preservation through conditional writes. Audio DSP is unchanged in this fix. Browser interaction acceptance remains outstanding.

## Stem milestone tests

Fifteen Python tests pass, including real FFmpeg export correction of an over-level stereo signal resampled from 44.1 to 48 kHz, duration mismatch rejection, gain bounds, hybrid unity reconstruction, isolated gain contribution and bad reconstruction fallback. Four web contracts, TypeScript and production build pass. GPU test status is recorded after actual deployment, not inferred from these unit tests.

## Deployed cloud verification, November 28 (reviewed November 30)

GitHub run: https://github.com/caliphsafe/finalmix/actions/runs/46162297351

A generated six-second stereo signal was encoded to MP3, uploaded by signed URL, dispatched to Modal through the authenticated HTTP endpoint, processed, reported to Vercel, and downloaded through a signed URL. Temporary test assets were deleted.

- WAV: pcm_s24le, 24 bit, 44,100 Hz, two channels, 6.0 seconds.
- Actual output: -14.0 integrated LUFS, -10.22 dBTP, no clipping; samples changed.
- Worker processing time: 5.412 seconds for this synthetic input only, not a song benchmark.
- CORS and all nine output checks passed. Unsigned dispatch was rejected.
- Still outstanding: browser login/upload acceptance on the owner's device, real-music listening evaluation, loudness-matched playback, source separation and advanced engineering modes.

The web CI command was corrected to `pnpm run ci`: `pnpm ci` invokes package installation with the current package manager and does not run the project's test/build script.

November 30: TypeScript, four contract tests, production build and eight Python tests passed. The Python rerun initially lacked Modal in the development environment; installing the pinned dependencies resolved this. Automated browser testing was blocked by a missing Chromium executable. Owner-device interaction and listening acceptance remain required; build success is not UI acceptance.

## Verified before migration

- Browser DSP: 11 tests passed, including MP3-to-24-bit-WAV and independent FFmpeg measurements.
- Python DSP/API: 10 tests passed, including formats, rates, cancellation, anti-phase handling and verified output.
- Frontend: TypeScript and production build passed.

These tests establish behavior, not professional sound quality.

## V3 required verification

1. Typecheck, cloud API tests and production build.
2. R2 direct upload, CORS, object verification and signed download.
3. HMAC rejection/replay tests in both worker directions.
4. Modal execution on an authorized MP3.
5. ffprobe verification of WAV codec, depth, sample rate, channels and duration.
6. Independent loudness and true-peak measurement.
7. Loudness-matched owner listening review.
8. Failure, cancellation, timeout and cleanup tests.
9. Measured compute time, memory, storage and provider usage.
# Browser recovery regression tests (2026-12-01)

24 TypeScript tests pass, including ten new cases for Safari-style network rejection, lost render responses without mutation retries, HTML gateway failures, active-job recovery metadata, session expiry, timeouts, cancellation, empty mobile MIME types, overlapping polls and late results after changing jobs. Typechecking and production build pass. Local Python tests initially lack Modal after runtime restart; GitHub's pinned Python test environment remains the deployment gate.

Production network audit uses one disposable eight-byte marker, signed PUT/GET, origin-specific CORS preflight, byte-range retrieval, unsigned access rejection and unauthenticated API rejection. It never downloads customer audio or logs credentials/signed URLs. Its first run flagged preflight because the test accepted only HTTP 200; the follow-up accepts valid 200/204 and records the returned allow headers. Do not interpret that first flag alone as a confirmed bucket configuration fault.

Authenticated production browser testing is in progress, and must verify actual upload, render, history, playback and downloaded WAV integrity before being marked passed.

# Project retention verification

## Hybrid recovery verification

Workflow [46572102342](https://github.com/caliphsafe/finalmix/actions/runs/46572102342) passed after execution bounds were applied. A 6-second stereo MP3 completed in 11.564 seconds; the same input through genuine htdemucs/L4 hybrid processing completed in 24.443 seconds (model inference 3.450 seconds). Both produced 24-bit, 44.1 kHz stereo WAVs with matching duration, changed samples, no clipping and passing true-peak checks. The hybrid output measured -14 LUFS and -10.23 dBTP. These are controlled-signal measurements, not song-length performance promises or listening-quality assessments.

The earlier intermittent stall was last observed in the broad mixing stage. Passing after bounded threading/noninteractive subprocess changes supports the mitigation, but does not isolate which execution default caused that earlier stall. No peak or duration acceptance threshold was relaxed.

Repeat workflow [46572540510](https://github.com/caliphsafe/finalmix/actions/runs/46572540510) also passed all deployed checks on worker commit `98f6c939ca36889a2c14c25ac32282eebd021b7b`:

| Fixture / strategy | Worker seconds | Output | LUFS | True peak |
| --- | ---: | --- | ---: | ---: |
| 6-second tone / stereo | 11.971 | 24-bit stereo WAV, 44.1 kHz | -14.0 | -10.32 dBTP |
| 6-second tone / hybrid | 31.262 | 24-bit stereo WAV, 44.1 kHz | -14.0 | -10.23 dBTP |
| 30-second generated bass, melody and percussion / stems | 49.198 | 24-bit stereo WAV, 48 kHz | -14.0 | -1.69 dBTP |

All nine export/transfer checks passed in each run. The longer fixture verified four actual htdemucs stems at matching timing/sample rate, eligible reconstruction, and nonzero stem gain decisions. Its L4 inference took 4.900 seconds with 578,181,632 peak allocated GPU bytes. The observer recorded 202.127 seconds from dispatch to completion, with the first analysis checkpoint at 147.991 seconds; worker processing time alone must not be presented as end-to-end latency. Scheduling/startup can still add a substantial wait. Retention verification also passed. Generated fixtures are original test signals; real-song listening acceptance and browser interaction testing remain outstanding.

Deployment results (2026-11-30): production UI commit `3367e47133c2b2c78c675245beb344abafb81c9f` is READY on finalmix.vercel.app. Independent CPU retention workflow [46555017799](https://github.com/caliphsafe/finalmix/actions/runs/46555017799) passed against private R2: expired object deleted, unexpired object preserved. The cleanup function is deployed with a 15-minute schedule. Stereo MP3-to-24-bit-WAV cloud checks also passed.

Historical failure: workflow [46554131670](https://github.com/caliphsafe/finalmix/actions/runs/46554131670) deployed successfully but its GPU hybrid smoke test reached the 360-second observer deadline at `mixing` / `Applying measured corrective mixing decisions`. The smoke test canceled its worker and cleaned its diagnostic objects. Execution bounds and finer checkpoints were subsequently implemented; see Hybrid recovery verification above. The precise original blocking operation was not captured, so the evidence supports the mitigation without isolating a single root cause.

21 Python tests and 7 TypeScript contract/lifecycle tests pass, alongside typechecking and production build. Retention tests exercise the exact 24-hour boundary, first-completion timing, pagination, deletion of failed outputs, preservation of retryable source files, and cancel-before-delete ordering. Modal deployment also runs a private R2 marker test to verify that an expired object is deleted and an unexpired object is preserved. This does not replace interactive mobile/browser testing.


## Adaptive master verification, December 2, 2026

- Developer regression: 32 Python tests pass, including limiter timing, silence, 96 kHz mono waveform preservation, bounded vocal processing, masking-detector bypass, and storage-error redaction. Web: 26 tests, typecheck and build passed for the upgrade.
- Private real-song stereo regression: -9.72 to -10.26 LUFS, +1.24 to -1.08 dBTP, unchanged 206.215 seconds and zero clipping. Hybrid using recovered estimated stems: -10.31 LUFS / -1.08 dBTP, same timing and zero clipping. These developer tests do not measure cloud latency.
- Actual completed cloud hybrid render inspected December 2: engine v3-adaptive-master-3, 253.780 seconds; -13.89 to -10.08 LUFS, -0.14 to -1.08 dBTP, zero clipped samples. Worker reports total 133.143 seconds and HTDemucs inference 13.09 seconds. These are one-song observations, not generalized benchmarks.
- Browser matched-master and matched-original playback both reached readyState 4, no media error, and advancing playback. Switching retained position (23.93 seconds before switch; 26.95 seconds afterward).
- Native browser master download succeeded. Independent ffprobe: PCM signed 24-bit, 44,100 Hz, stereo, 253.779592 seconds. Independent FFmpeg measurement of downloaded file confirmed -10.08 LUFS / -1.08 dBTP.
- A subsequent optional browser media-download inspection timed out and reset the browser session. This was after successful standard master download and both preview playback checks; independent measurement of both matched-preview files remains covered by the automated cloud check, not claimed from this browser attempt.
- Subjective listening approval remains outstanding. No customer recording or identifying filename is committed.

### Final deployed verification

Workflow [46859608822](https://github.com/caliphsafe/finalmix/actions/runs/46859608822) completed successfully on commit `380a83223c1764ce212edfe235c54f450a869688`. The exact-commit web/audio CI gate, Modal deployment, private storage and callback connectivity, CPU MP3-to-24-bit WAV render, L4 hybrid separation, 30-second 48 kHz stem remix with gain adjustments, loudness-matched preview checks, and retention cleanup all passed. Production Vercel deployment `dpl_J3mYnpYTuqo6RVm22uFktWvCumkD` is READY. The owner daily render limit is restored to three. This verifies the adaptive upgrade, not completion of all V3 features or subjective listening approval.

## Listening workspace UI verification, December 2

Commit `9c74055af5bb9b7c00dc80a593215a0a4c9d42ee`: 28 web tests and production build passed. On deployed finalmix.vercel.app, authenticated browser testing verified Projects → completed version → dedicated listening view, both actual waveform envelopes, play/pause, and original/master switching with playback continuing at the same position (4.29 seconds before switch, 7.67 seconds afterward, readyState 4, no media error). Make another version restored original-source setup with prior Hybrid/Loud settings. New recording reset setup; Projects still reopened the retained master. Centered download links and expiry message were visually checked. No new audio render was submitted for this UI-only verification. Mobile CSS is implemented; device-level mobile interaction and switching between multiple completed versions were not exercised in this run.
