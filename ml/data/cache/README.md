# cache/ — re-creatable intermediates (git-ignored)

Purpose: tokenised datasets, feature caches, downloaded model weights used during training — anything a script can rebuild.
Provenance rule: every file here must be reproducible from `raw/` + committed code; safe to delete at any time.
**raw/ and cache/ are git-ignored**; only this README is committed.
