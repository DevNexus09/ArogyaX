# test_handwritten/ — frozen held-out NLP test set (committed)

Purpose: ≥300 utterances **written and labelled by the owner, never by an LLM** (≥75 per language bucket, ≥60 with negation, ≥40 mixed). Used only for evaluation, never for training.
Provenance rule: once frozen, files are hashed in `../MANIFEST.json`; CI fails if any test text appears in training data. Do not edit after freezing — add a new versioned file instead.
raw/ and cache/ are git-ignored; this folder is committed.
