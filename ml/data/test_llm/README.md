# test_llm/ — LLM-written dev set (committed)

313 utterances **written and labelled by an LLM** (Claude Opus 5.6, 2026-12-24), `source: "llm"`. No person wrote or checked them, and no contributors were involved.

Use it to try out the pipeline until `../test_handwritten/` exists. **Do not report its scores as the hand-written test result** (design D7, goal G3): an LLM writes tidier and more predictable messages than patients do, and the training data is LLM-written too, so scores here are likely too high.

Never used for training. `test_v1.jsonl` is frozen and hashed in `../MANIFEST.json`; do not edit it, make `test_v2` instead.
