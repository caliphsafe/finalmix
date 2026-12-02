# Development status

## Current milestone: stems and verified rendering

Stereo cloud processing was verified November 28 and enabled privately November 30. The owner subsequently confirmed additional Modal funds and requested continued V3 work.

- Implemented: bounded export re-rendering based on actual measured peak violations, with explicit duration and format errors.
- Implemented, cloud validation pending: isolated L4 worker; Demucs 4.0.1 htdemucs; four estimated stems; five-minute source limit; ten-minute worker timeout; one GPU container; no automatic retries.
- Tested: hybrid residual preservation, stem gain changes, reconstruction fallback, malformed stem rejection and gain bounds.
- Implemented, deployment pending: actual stem audition/download, cloud-rendered gains, dispatch/status race correction and cancellation finalization.
- Commercial blocker: Demucs weight rights remain unclear per author. Adapter is private experimental evaluation, not commercially cleared.
- Incomplete: perceptual artifact detection, automatic vocal balancing, reference mode, conversational revisions, full DAW, albums, profiles, transactional budgets and real-music listening evaluation.

The original audit matrix below is historical.

## Audit baseline

- GitHub `main` initially contained only README.
- Recovered V1 had 48 unpublished files.
- Archive commit: `8e057488599417927dd408643fb9d5e47f78e374` on `archive/v1-browser-local`.
- V1 browser DSP: 11 controlled tests passed.
- V1 Python engine: 10 tests passed.
- V1 frontend typecheck and production build passed after correcting its package build policy and JSX defect.
- Demucs inference was never run and model weights were not commercially cleared.

## V3 feature matrix

| Capability | Status | Evidence or boundary |
|---|---|---|
| Cloud-only interface | Implemented / local build pending | Active page has no browser/local DSP calls |
| Private single-owner access | Implemented / deployment unverified | Signed HttpOnly cookie; Vercel secrets required |
| Direct private upload | Implemented / integration unverified | R2 PUT URL, content type and size signed and rechecked |
| Project persistence | Implemented / integration unverified | Private R2 JSON manifests |
| Async job state | Implemented / integration unverified | Real worker stages, monotonic callbacks, cancellation |
| Stereo Discovery/Mix/Master/Review | Implemented / cloud unverified | Reused measured DSP; Modal deployment required |
| Source separation | Blocked | Commercial model-weight rights and cloud benchmark required |
| Reference upload/matching | In development | Previous bounded algorithm preserved; V3 UI intentionally inactive |
| Conversational revision | Planned | Rule parser preserved in archive; cloud re-render path pending |
| Professional mixer | Planned | Must use cloud preview renders; no fake real-time controls |
| Albums/batch | Planned | Requires expanded persistence and benchmarks |
| Multi-user accounts | Deferred by product decision | Supabase removed from milestone 1 |
| Stripe | Deferred by product decision | No payment code or live billing |

Next: connect R2, connect Modal, process an authorized MP3, independently verify the output, then conduct a loudness-matched listening review.
# Temporary project lifecycle

Hybrid timeout follow-up: cloud worker `98f6c939ca36889a2c14c25ac32282eebd021b7b` is deployed. Two consecutive hybrid verifications passed after bounded subprocess/thread changes, followed by a 30-second 48 kHz stem remix with real gain adjustments and verified 24-bit WAV output. See TESTING.md for measured timings, unchanged acceptance checks, and the remaining scheduling/startup latency. Saved-project, removal and 24-hour retention behavior is preserved.

Uploads are staging sessions, not saved projects. Only successful renders appear in the project selector. The first completion establishes a fixed 24-hour window; expired sessions cannot issue new jobs or signed downloads. Existing failed attempts no longer appear as saved projects. Attempt metadata is temporarily retained to preserve error visibility and daily processing limits.

Physical deletion is scheduled every 15 minutes on Modal CPU, not GPU. During healthy operation deletion follows expiry by up to one sweep interval plus execution time. Outages can delay deletion; access remains expiry-gated. Cleanup errors surface in Modal logs. Deployment workflow runs an immediate sweep. Downloads already on a user's device cannot be revoked.

This task consumes a small amount of existing Modal CPU credit and R2 operations, with no new paid service or plan. It is bounded to one container, 300 seconds, no retries. No recurring cost estimate is asserted without measurement.


## December 2, 2026: adaptive mixing/mastering verification
Preserved the existing private upload, stem separation, 24-hour project lifecycle, original downloads and successful processing history. Published bounded lookahead mastering, adaptive goals, vocal dynamics, vocal-triggered instrument presence reduction, measured level-matched cloud previews, and isolated diagnostic jobs. Real deployed output and browser playback/download were verified; see TESTING.md and MIXING_RESEARCH.md. The six artist-provided Drake tracks are creative references only, without acoustic analysis. Full V3, advanced reference matching, DAW editing and listening validation remain incomplete. Existing funded Modal resources are used; no new paid service or subscription activated. Daily owner limit restored to three; diagnostic tests are excluded from that owner allowance.
