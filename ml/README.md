# ml/

Training and evaluation workspace (PyTorch, Transformers, scikit-learn, XGBoost, skl2onnx, Optimum).

- `data/` — synthetic training data, the frozen hand-written held-out test set, UCI diabetes, ASR eval clips.
- NLP intent + symptom NER model, diabetes screening model, benchmarks for embeddings / LLM / ASR.
- Outputs are exported to ONNX and published to the Hugging Face Hub; artifacts and raw data are git-ignored.

Long jobs (training, large downloads) are run by the owner, never by Claude Code. See [`docs/production-plan/00-design.md`](../docs/production-plan/00-design.md) §6.3–6.5 and Phases 5–6.
