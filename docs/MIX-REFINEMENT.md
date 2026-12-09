# Mix refinement and revision editing

Engine: `v4.2-studio-preview.2`.

## Implemented

- Whole-recording spectral prominence scan in 1.8–9 kHz, at most one 1.25 dB / Q7 corrective bell on vocals or other instruments. Requires >12 dB prominence over neighboring spectral bins and >3.5% total spectral energy in the peak neighborhood. Musical harmonics can trigger this heuristic; it is not a trained resonance classifier.
- Vocal active-window high-band dominance check with at most 1.5 dB dynamic attenuation in 2.5–8.5 kHz when >20% of active windows exceed the energy-share threshold. Complements existing de-essing, not phoneme recognition.
- Simultaneous 100 ms stem-level comparison excludes solos/silence. Only large sustained relative dominance triggers an additional trim, capped at 2 dB and combined automatic faders bounded to -3.5/+2.5 dB. Manual/PRO balances remain explicit overrides. Reports include before/after relative levels and spectral flags; remaining flags are not hidden.
- Existing vocal-to-instrument dynamic unmasking and drum-to-bass sidechain remain active. These remain broad-band masking proxies, not exhaustive source-by-source collision recognition.
- Edit this mix and Director remix restore the selected version’s original settings/source within the same project. Numeric instructions are applied once per render, not baked into restored settings and applied again. Edits produce retained revisions, not destructive replacement. No repeated limiting of the previous master. Source/stem caches are reused when valid; expiry and quotas do not reset.
- Director text can supplement any mode. Genre guidance is available in every mode. Unsupported parser instructions still raise an error when no supported action is found. The parser is not an LLM; mixed supported/unsupported prose is not guaranteed to be fully understood.
- YouTube HTTPS video IDs are validated and persisted with job settings. A user-loaded privacy-enhanced embed supports listening. No audio extraction, no YouTube acoustic measurements, no inference of original LUFS from playback level. Reference mode still requires authorized audio upload.

## Research and rationale

- [FabFilter dynamic EQ](https://www.fabfilter.com/help/pro-q/using/dynamic-eq): level-dependent attenuation and narrow dynamic bands are useful approaches for intermittent spectral problems. This implementation uses original bounded DSP, not proprietary algorithms.
- [iZotope vocal masking guidance](https://izotope.com/community/blog/mixing-vocals-how-to-create-space-for-vox): assess vocals in context, and reduce competing instrumental bands only during vocal activity where appropriate.
- [YouTube volume controls](https://support.google.com/youtube/answer/14106294): Stable volume changes loud/quiet range, is off for official music videos and YouTube Music; Voice boost highlights dialogue and reduces background sounds. Playback processing therefore need not represent the original engineering balance.
- [YouTube upload encoding](https://support.google.com/youtube/answer/1722171): recommends AAC-LC/Opus and 48 kHz; audio playback bitrate is independent of video resolution. Do not assume a video quality selector guarantees audio fidelity. Encoding losses cannot be restored by exporting WAV.
- [YouTube developer policies](https://developers.google.com/youtube/terms/developer-policies/): restrictions on downloading, storing and separating audiovisual content. Embed/identification support does not grant acoustic extraction permission.

No documented fixed LUFS offset or universal EQ reversal is assumed. A lawful source file is necessary for acoustic matching. No automated measurement establishes artistic superiority. Evaluate real authorized recordings at matched playback loudness before making professional-quality claims.
