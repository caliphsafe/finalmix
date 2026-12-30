# AI listening (optional)

FINAL MIX's cloud DSP and existing reports remain the source of objective engineering measurements. The completed-version listening workspace can optionally ask GPT-6.3 Astra to review the actual audio.

- Enable via a server-only `OPENAI_API_KEY` in the Vercel production environment; use an OpenAI API project authorized for `gpt-6.3-astra`. Redeploy after configuration. ChatGPT subscription access does not configure API billing for this app.
- Each request explicitly requires owner authorization and consent to send excerpts to OpenAI. It makes a single capped Responses API request using `store: false`; standard provider data policies still apply. It never changes, deletes, or generates audio and never auto-renders.
- Up to three short frame-aligned excerpts per recording (at most 480,000 frames / 4 MiB each) are read from private R2 WAV exports using bounded byte ranges. The full track is not sent unless short enough to fit. Audio stays stereo where the export is stereo, at its native sample rate and bit depth.
- Review mix/mastering, vocals, production, level-matched original versus master, a verified WAV reference versus master, or ask a specific question. Original/master comparison requires the existing matched exports; reference comparison requires a verified owner-provided PCM WAV reference from that render.
- Findings are advisory and timestamp estimates are limited to labeled excerpts. Measured loudness and peak values come from existing job metrics, not from model guesses.
- The app makes no automatic provider calls or retries. The application atomically limits provider attempts to 10 per UTC day by default, configurable through FINALMIX_MAX_DAILY_LISTENING_REVIEWS (1–50). Failed provider calls count toward this limit. Configure project-level API budgets before enabling. Text feedback is returned to the current view without server persistence; it is not inserted into the DSP settings.
- Provider response schema and access are based on the published Responses API guide: https://developers.openai.com/api/docs/guides/audio-understanding
