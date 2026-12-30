# Detailed song review and project plans

Release intent: remove the false equivalence between delivery loudness and mix
quality. No trained or calibrated “already mastered” classifier is claimed.

## Assessment

Full-file measurements remain authoritative. Integrated LUFS outside the preferred
range is now a delivery alignment observation, never evidence that a song needs
mixing. The report distinguishes a potentially finished recording, mastering-only
adjustments, possible mix issues, source/PRO review, and insufficient evidence.
User confirmation that a song is already finished takes priority in the planner.

New 3-second active-window analysis records RMS (not short-term LUFS), crest,
correlation, high-band and low-mid shares. Persistence plus whole-file band energy
provides corroborating mix-review flags. Full-scale run statistics, DC, silence,
frequency distribution and dynamics are explained in human-readable findings.
Narrow spectral peaks alone are not treated as confirmed resonances. Overshoots in
lossy decoding are not proof of damaged originals. Vocal/instrument attribution
remains unavailable during CPU stereo review; actual stem analysis occurs in a
requested stem render. Reports explicitly disclose that limitation.

## Real per-song rendering plans

The owner can choose project genre, mastering character, Director notes, a song as
an approved reference, a loudness approach and tonal matching intensity. An
unconfirmed median is available when no reference is chosen. Each song can override
its genre, character, notes, finished status and action. Existing reports can use
the planner but require a fresh review for new time-local measurements.

Plans contain validated createJobSchema settings used by both the queue and mix
editor. Finished candidates default to keep. Mastering-only uses stereo processing
with automatic corrective EQ/bus compression bypassed; explicit character and
manual master controls still apply. Mix/PRO intentions select stems when duration
permits. PRO is an editing recommendation, not a promise to repair lost information.

Project matching applies up to three broad EQ bands at 140/350/4000 Hz, at most
0.75 dB per band. Tiny adjustments are omitted; differences over 8 dB are treated
as potentially different instrumentation and not automatically matched. Dynamics
are not flattened to a universal crest factor. Dynamic genres can use a 0.5 LU
lower target. No automatic genre classifier is implemented; genre is user supplied.
No source/reference audio is incorporated into another song.

Plans are saved through an authenticated, ownership-checked endpoint. Measurements
are preserved. Saving plans consumes no audio compute. Rendering remains subject
to existing per-job quotas, peak limits and quality checks. The browser must stay
open to submit a multi-song queue; accepted jobs remain cloud jobs.

## Capacity and limitations

Up to 25 direct songs, fewer than 50 total Drive folder items, 150 MiB per song or
the configured lower limit, 1.5 GiB total, 120 minutes total. CPU review retains its
25-minute execution budget and 30-minute worker timeout; large reviews can hit that
budget. Existing storage retention and daily/GPU limits are not disabled. Full
Stems still supports at most five-minute recordings. Long recordings use stereo
plans, and unsupported instrument-specific directions are rejected.

## Release verification policy

At the owner's request, no additional manual browser tests, listening evaluations,
or discretionary renders are run for this release. The existing mandatory GitHub
verification and Modal deployment smoke workflow remain enabled. Their results do
not establish musical acceptance. The owner performs product/listening evaluation.

Research references (reviewed December 18, 2026):
- https://izotope.com/community/blog/how-to-use-mastering-references
- https://izotope.com/community/blog/mastering-for-streaming-platforms

These support contextual reference use and preserving musical dynamics rather than
forcing every track to identical loudness/density. Numeric heuristics in FINAL MIX
are conservative implementation choices, not thresholds validated by these sources.
