# Changelog

## Stem milestone / export reliability

- Verify actual encoded WAV peak, duration, channels, bit depth and sample rate; bounded attenuation/re-render for overshoot.
- Preserve useful stereo DSP and brand; add isolated Demucs L4 inference, estimated stem exports, hybrid residual-preserving and stem remix modes.
- Add editable bounded stem gains with explicit cloud-render latency.
- Stop dispatch acknowledgements overwriting newer worker progress; finalize acknowledged cancellations and reject late terminal callbacks.
- Gate compression using measured crest factor; retain conservative peak-headroom mastering.
- Keep commercial checkpoint licensing, listening evaluation and full V3 acceptance outstanding.

## 2026-11-27 — V3 cloud migration foundation

- Recovered the unpublished V1 implementation and published `archive/v1-browser-local`.
- Verified V1 browser tests, Python tests, TypeScript and production build.
- Replaced the active runtime with cloud-only V3 orchestration.
- Added private owner access, R2 projects/assets/jobs, direct uploads, signed downloads and Modal HMAC dispatch/callbacks.
- Added a scale-to-zero stereo worker and manual deployment workflow.
- Deferred Supabase and Stripe by product decision.
- Kept processing disabled until integration testing.
