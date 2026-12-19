# Changelog

## Mix refinement / studio preview 2

- Added measured vocal brightness, narrow spectral prominence and simultaneous stem-dominance checks with conservative corrections and before/after reports.
- Added explicit selected-version edit and Director remix controls; genre and Director guidance can complement every mode.
- Added mode explanations and optional YouTube identification/listening references with no audio extraction or invented measurements.
- Preserved the uploaded UX update, separate Albums tab, original-source revision rendering, cache behavior, retention and quotas.
- Development verification: 73 Python tests, 41 web tests, type checking and production build passed. Listening acceptance remains separate.


## 2026-12-03: Bounded loudness policy

- Automatic modes now target −10 to −8 integrated LUFS: default −9, Dynamic −10, Loud/Aggressive −8.5. Reference loudness matching is bounded to this range.
- Explicit manual targets and preserve-loudness instructions remain supported. Existing masters are unchanged.
- Encoded-WAV measurements determine range attainment; reports and completion messages distinguish safety-limited, explicit-override and unmeasurable exceptions. Peak protection and bounded limiting remain unchanged.
- Added policy tests and actual 24-bit export regression, plus a deployment smoke assertion that the report matches independently measured output.


## Compressor silence repair

- Reproduced the owner's 206.193-second recording failing all three export corrections at +1.12 dBTP.
- Found negative roundoff in the RMS moving energy near silence. Its square root created NaNs; encoding those values caused invalid peak behavior. Clamp mathematical energy to zero before square root and reject non-finite mix, master and encoder input.
- The same recording now passes engine regression at -14.0 LUFS / -2.37 dBTP, zero clipped samples and preserved duration. Three new silence/non-finite tests pass. Deployment and browser re-verification follow separately; no acceptance threshold was relaxed.

## 2026-12-01: Browser connection recovery

- Added bounded, safe-read retries and explicit errors for interrupted connections, timeouts, expired sessions and non-JSON gateway responses. Render requests are never automatically retried.
- Retained render idempotency across lost responses and recovered accepted jobs before allowing another attempt.
- Made polling serial and abortable, added incomplete-upload retry, normalized mobile file MIME labels, and restored saved rendering settings when reopening an attempt.
- Added native authenticated download links, fresh playback-link recovery and visible media errors. Audio still transfers directly from R2.
- Removed repeated full job scans from history loading. Added ten transport/lifecycle regression tests and a bounded production storage network audit.
- Full authenticated browser upload/render/playback/download verification is in progress. These repairs do not establish the exact cause of the user's original generic Load failed message.

## Abandoned job reservations

- Recovered one real job stuck in evaluating for 184.5 minutes. Provider cancellation and a conditional R2 update succeeded; no active reservations remained.
- Reconcile old active jobs on listing, polling and admission. Deadlines allow the provider execution limit plus ten minutes of queue/startup grace (40 minutes CPU, 20 minutes GPU).
- Cancel known worker calls before releasing reservations. Preserve the reservation if cancellation cannot be confirmed. Conditional writes protect completion callbacks arriving during recovery.
- Resume genuine running jobs when the studio reopens and show the existing job when a competing request is rejected, with progress/cancel access.
- Preserve daily attempt limits, completed masters, source files, and 24-hour storage retention.

## Hybrid render timeout recovery

- Bound FFmpeg filter threads, disable interactive stdin, and constrain PyTorch CPU threads to the GPU worker's two reserved cores.
- Give loudness measurements explicit duration-dependent deadlines and terminate stalled subprocesses with a specific error. Export integrity, clipping and true-peak checks remain enforced.
- Split the mixing checkpoint into blend measurement, EQ/dynamics, mix rendering and loudness verification so failures identify the affected operation.
- Add subprocess shutdown/input tests, calibrated loudness/peak validation, and a longer generated 48 kHz stem-remix fixture with nonzero gain commands.
- Worker changes now trigger deployment; retention verification runs even if an audio smoke test fails.

## 24-hour projects and removable uploads

- Uploads use temporary sessions. Saved projects require a completed render; existing failed-only projects are excluded.
- Projects expire 24 hours after their first successful render. Revisions do not extend retention. Unfinished sessions expire 24 hours after creation.
- Signed download URLs stop at project expiry. A bounded CPU-only Modal task sweeps every 15 minutes, removes audio and metadata, and cancels expired active jobs first.
- Failed/canceled partial output files are removed on each sweep; source files remain retryable until session expiry.
- Remove/Replace deletes unused uploads. Originals used by completed mixes remain available for comparison until expiry, with an explicit UI message.
- Paginated storage scans prevent cleanup from silently stopping after 100 objects.
- Added boundary, pagination, failed-output and cancel-before-delete tests. Browser interaction verification remains outstanding.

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

## 2026-12-01 Adaptive mixing/mastering upgrade
- Replaced whole-song peak attenuation mastering with bounded 4x lookahead limiting and adaptive goals.
- Added conditional vocal dynamics and vocal-triggered instrument presence reduction in stem/hybrid modes.
- Added cloud-rendered matched comparison previews and original/master loudness display.
- Isolated diagnostic jobs from owner quotas/history; cancel expired project workers before releasing reservations.
- Research, limitations and verification scope: MIXING_RESEARCH.md.

## December 2: dedicated listening workspace

Separated new-recording setup, project/version navigation, and listening/download views. Successful renders and completed versions open the comparison workspace automatically. Added real display-only waveform envelopes, synchronized playheads, seek/loop playback, explicit matched-volume toggle, and centered downloads. Project versions remain independent; expiry is unchanged. Audio engineering remains in Modal. Waveform visualization decodes one audio file at a time in the browser; unsupported/failed decoding is reported without fabricated waveforms. 28 web tests and production build passed. Local interactive preview was blocked by the preview runner passing unsupported Next.js CLI arguments; deployed browser verification is recorded separately.

## Public folder review
- Anonymous public Google Drive folder import, bounded CPU screening and individual failure reports.
- Separate Folder review project tab; analysis-only results never count as completed masters.
- Selected-song sequential Full Stems renders and source restoration in the mix editor.
- No Google setup or new secrets. Retention, authentication and processing quotas retained.
- Cloud public-folder fixture smoke check added. Technical pass is not artistic certification.

## Detailed folder assessment and project plans
- Loudness mismatch no longer means a song needs mixing; separate finished-candidate, mastering-only, mix-review and PRO/source-review assessments.
- Time-local findings, evidence, uncertainty and practical recommendations per song.
- Saved per-song genre, character, Director, reference alignment and real render/editor settings.
- Approved finished masters default to preservation; mastering-only plans avoid unnecessary stem processing.
- Folder review expanded to 25 songs / 1.5 GiB / 120 minutes with existing execution, retention and job safeguards.
- No discretionary testing or listening evaluation, per owner request; mandatory release workflow remains enabled.

## Named audio downloads and multi-song ZIP selection

- Master and mix attachments now retain the original uploaded title, ending in ` Master.wav` or ` Mix.wav`, including Unicode titles.
- Added shared download selection in Recordings, Albums, Folder review, render history and Listen/Compare. Select masters, mixes, or both; duplicate filenames receive an index before the output label.
- ZIPs package existing private audio directly from signed R2 downloads without rendering or routing large files through Vercel. Large selections split into 512 MiB parts; each part is saved before preparing the next. Single files larger than 512 MiB use their direct download.
- Ownership, expiry and deletion checks remain enforced per file. Packaging can be canceled; incomplete downloads do not produce a ZIP.
- Per owner instruction, no manual browser/download testing or discretionary audio renders performed. Existing release automation remains enabled.

## Custom · 40 Style

Added a dedicated four-stem cleanup preset with vocal-gated music EQ/rate-reduction texture, restrained bass/drum processing, bounded two-stage vocal dynamics, headroom/glue and -1 dBTP WAV verification. Artifact caution disables texture/saturation and reduces predicted limiting allowance. Rejects incompatible processing instead of silently falling back. See `docs/40-STYLE.md` for processing rules and listening limitations.
