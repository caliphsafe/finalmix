# Updated detailed review

See [REVIEW-PLANNER.md](REVIEW-PLANNER.md) for current assessment behavior and capacity. Earlier screening behavior below is superseded where noted.

# Public Google Drive folder review

Public-link workflow: Projects > Folder review. No service account, Google API key,
OAuth connection, or extra Modal secret is required. The earlier service-account
setup is superseded. Existing studio authentication remains required.

The anonymous cloud reader uses gdown 5.2.0's public-folder parser (MIT) and a
bounded streaming downloader restricted to Google's Drive/content hosts. It does
not use account cookies, log in, bypass access restrictions, or expose originals.
Google can throttle downloads or change its public page format. Per-file failures
are displayed; a failed folder read suggests direct upload. No success is fabricated.

Limits: 25 direct audio files, fewer than 50 folder items to avoid silent Google
listing truncation, 150 MiB per file or the configured lower upload limit, 1.5 GiB
aggregate, 120 minutes aggregate, and the existing per-song duration limits. Nested
folders, shortcuts and Google-native documents are excluded. Google resource-key
folder links are preserved; individual resource-key restrictions may still prevent
anonymous downloads. The actual file content is validated with the existing decoder.

The review is a signed CPU job using existing active/daily job quotas, cancellation,
job recovery and private reports. It does not consume GPU separation automatically.
Imported sources have independent project/asset manifests before bytes are stored,
so canceled imports remain covered by the existing 24-hour retention sweep. Analysis
jobs do not appear as completed masters in the Recordings library.

Default technical standard: -10 through -8 integrated LUFS, <= -1 dBTP, and zero
decoded samples at or above full scale. Stereo phase, crest and spectral flags are
listening-review indicators, not proof of artistic defects or prior mastering.
A technical pass cannot certify professional sound. No source audio is modified.

Owners can select songs and submit sequential Full Stems renders at -9 LUFS with
optional genre guidance. Existing peak/dynamics safeguards may produce a quieter
master with an explanation. Each render independently passes through the existing
quota, ownership, idempotency and validation checks. Keep the folder-review tab open
to submit remaining queued songs; closing it stops future submissions, not an
already accepted cloud render. Queue submissions stop on errors or quota exhaustion.
Completed masters are accessible in the review and normal project library. The
mix-editor button restores the imported source in the existing setup workflow.

Verification: focused parser/redirect/stream-limit tests; real controlled WAV review
and private asset manifest test; classification and missing-measurement tests;
retention display tests; existing web/audio suites and production compilation.
Deployment additionally reads gdown's public upstream folder fixture from Modal.
This verifies anonymous Google access/parser compatibility, not an arbitrary user's
folder or subjective listening quality. Full rendering smoke checks remain intact.

References:
- https://github.com/wkentaro/gdown/tree/v5.2.0
- https://github.com/wkentaro/gdown/blob/main/tests/test_download_folder.py

Rollback: redeploy the prior Modal commit and promote the prior production Vercel
build, only after the existing idle-worker deployment guard passes. Existing audio
render contracts and engine version remain unchanged by this transport feature.
