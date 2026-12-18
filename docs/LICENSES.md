# Licenses

See [dependency inventory](LICENSE-INVENTORY.md) and [source-separation review](SOURCE-SEPARATION.md).

- V3 uses FFmpeg externally plus permissive Python libraries; inspect the deployed FFmpeg build before commercial release.
- Demucs code is MIT, but pretrained weight rights remain unclear per https://github.com/adefossez/demucs#license . The new isolated GPU adapter evaluates htdemucs privately; commercial launch is not cleared. This supersedes the historical inventory's exclusion status. No weights are committed to this repository.
- Pedalboard and Matchering are excluded because GPL-3 conflicts with the intended proprietary distribution strategy.
- Open-Unmix default `umxl` weights are noncommercial and excluded.
- Commercial model activation requires checkpoint-specific rights review. Private experimentation is not a commercial clearance finding.

This is engineering documentation, not legal advice. Commercial launch requires final review.

Google public folder parser: gdown 5.2.0, MIT, https://github.com/wkentaro/gdown/tree/v5.2.0. Used for anonymous metadata parsing only; downloads use a bounded host-restricted reader.
