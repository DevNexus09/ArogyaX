# test_handwritten/ — frozen held-out NLP test set (committed)

Purpose: ≥300 utterances **written and labelled by the owner, never by an LLM** (≥75 per language bucket, ≥60 with negation, ≥40 mixed). Used only for evaluation, never for training.
Provenance rule: once frozen, files are hashed in `../MANIFEST.json`; CI fails if any test text appears in training data. Do not edit after freezing — add a new versioned file instead.
raw/ and cache/ are git-ignored; this folder is committed.

## How to fill it

1. Write one utterance per line in `raw_utterances.txt`. Ask 3–5 other people for about 30 each. No names, no phone numbers.
2. From `ml/`: `uv run arogya-ml label --input data/test_handwritten/raw_utterances.txt`. It writes `labels.jsonl`; run it again to continue.
   With Label Studio instead: use `src/arogya_ml/labeling/labelstudio.xml` as the labeling interface, export JSON, then `uv run arogya-ml testset import-labelstudio export.json`.
3. `uv run arogya-ml testset stats`, then `freeze`, then `check-leakage`.

Not started yet. `../test_llm/` is a stand-in for development and is **not** this set.
