# Google Drive folder review

Status: in development, not connected to the application or deployed.

Implemented: analysis-only technical classification and a bounded, read-only Drive
client. Sixteen focused tests cover thresholds, uncertainty, URL validation, folder
membership, changed versions, truncated downloads, and import limits. Drive tests
use mocked HTTP responses, not a connected Google account. A controlled WAV test
runs the real decoder and measurements and verifies the source bytes are unchanged.

Default screening targets: -10 to -8 integrated LUFS and at most -1 dBTP, zero
decoded samples at or above full scale. These are user-selected engineering
targets, not a universal professional standard. Negative correlation, low crest
factor and narrow spectral prominence require listening review rather than an
automatic rejection. The system cannot infer prior mixing/mastering history.

Planned interface: Albums > Review Drive folder. Show each filename, actual
measurements, explanations, and one of meets technical targets / needs work /
needs listening review. Let the owner select songs for new processing versions.
Never overwrite Drive originals or render already acceptable songs automatically.
Analysis-only results must not appear as completed masters.

## Required application integration before release

- Authenticated folder inventory and persistent analysis-only jobs.
- CPU-only screening with progress, cancellation, existing active/daily limits,
  bounded folder size and no automatic GPU separation during screening.
- Private R2 sources/results using the existing asset/project lifecycle; 24-hour
  deletion and shared-asset preservation. Do not extend retention on every review.
- Selected-song processing through the existing validated render API, preserving
  original files, bounded mastering safeguards and version history.
- Reader dependency installed in the Modal CPU image, with credentials loaded
  from Secrets and excluded from logs, job manifests and frontend responses.
- UI, regression, cloud integration and real authorized-file tests.

No new production endpoint or active UI control is introduced by this foundation.
The current production application continues to use the existing render pipeline.

## Private personal-use Google setup

Google Drive API supplies file access; Modal continues to perform audio analysis.
Use Google's no-cost Standard Tier. Do not enroll in Scaled Tier or activate a
paid trial for this integration. Modal CPU/GPU and R2 usage remain subject to the
existing funded account limits. Google Drive access does not make audio compute
free. Google resources here do not require a region selection; keep existing Modal
and R2 placement.

1. Open https://console.cloud.google.com/projectcreate and create a project named
   `FINAL MIX`. The generated project ID can remain unchanged.
2. Select that project. Open APIs & Services > Library, search Google Drive API,
   open it and select Enable.
3. Open IAM & Admin > Service Accounts > Create service account. Name it
   `finalmix-drive-reader`. Create and continue. Leave project roles empty; no
   project Editor/Owner role or domain-wide delegation is needed. Finish.
4. Open that service account and copy its email address. In Google Drive, open
   Share on the specific music folder. Add that email as Viewer. Keep general
   access Restricted. Disable notification if offered. Files with restricted
   downloads or limited access may remain unavailable.
5. In the service account's Keys tab choose Add key > Create new key > JSON.
   Keep the downloaded JSON private. If organizational policy blocks keys, do not
   weaken policy; use an approved alternative authentication configuration.
6. In Modal, workspace caliphsafe, open Secrets > finalmix-worker > Edit. Preserve
   every existing entry. Add `FINALMIX_GOOGLE_SERVICE_ACCOUNT_JSON` with the full
   JSON file contents as its value. Save. Do not paste it into ChatGPT, GitHub,
   Vercel public variables, or a Drive folder.
7. Confirm only that the Drive API is enabled, folder shared as Viewer, and the
   Modal secret saved. The service-account email is not secret, but its private
   key is. A live folder-list/download test is still required before declaring
   the integration connected.

This service account can read only files shared with it (including inherited
folder access). The client additionally requires direct membership in the chosen
folder, requests read-only scope, excludes shortcuts and nested folders, and caps
downloads at 150 MiB by default. Public multi-user release would require a separate
user-consent and resource-isolation design; do not expose this shared identity as
an unrestricted public Drive browser.

Official sources checked December 17, 2026:
- https://developers.google.com/workspace/guides/create-credentials
- https://developers.google.com/workspace/drive/api/guides/quotas
- https://developers.google.com/workspace/drive/api/guides/api-specific-auth

Google's quota documentation currently distinguishes no-cost Standard Tier from
Scaled Tier. Recheck published limits before release; do not assume unlimited
free requests or that this service-account design bypasses Google policies.
