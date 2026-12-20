# Phase 5 — Arogya AI · NLP Datasets & Hybrid Pipeline

**Branch:** `phase-05/ai-nlp-pipeline`
**Goal:** The understanding layer of decision D1: normalization → language ID → fine-tuned multilingual encoder (intent + symptom NER) in ONNX int8 → lexicon merge → negation/duration/severity/frequency rules — identical behaviour in Python (training/eval/server) and TypeScript (browser), measured on a hand-written test set.
**Depends on:** Phase 4 merged (ontology + templates approved).
**Exit criteria:** synthetic dataset (≈8–12k) + reviewed; hand test set ≥300 frozen; all rule modules have Py+TS implementations passing shared fixtures; model picked (ADR-0002); ONNX int8 ≤130 MB with parity test; TS inference wrapper; full-pipeline eval report meets targets below; model published + listed in `/api/v1/manifest`.

**Targets (on the hand-written test set):** intent accuracy ≥ 0.90 · symptom entity micro-F1 ≥ 0.85 (span + correct `symptom_code`) · per-language F1 ≥ 0.80 for bn, en, banglish, mixed · negation accuracy ≥ 0.92 · browser p95 latency ≤ 300 ms (mid-range Android). If a target is missed: report, then decide with the owner (more data / bigger model / more rules) — do not silently lower targets.

## Shared-logic pattern (used by 5.3–5.6)
```
content/nlp/<module>.json           ← rule data (variant maps, cue lists, unit words)   [one source of truth]
ml/src/arogya_ml/nlp/<module>.py    ← Python implementation  (training, eval, server)
frontend/src/ai/nlp/<module>.ts     ← TypeScript implementation (browser runtime)
content/fixtures/nlp/<module>.jsonl ← golden cases; BOTH test suites must pass the same file
```
`content/nlp/*.json` is **engineering data** (no doctor review). The frontend imports it at build time (bundled into the AI worker chunk), so changing it ships with an app deploy. Medical data (ontology, rules, workflows, templates, guidance) comes through the content pack instead.

## Start
```bash
git switch main && git pull --ff-only
git switch -c phase-05/ai-nlp-pipeline
```

---

### - [ ] Task 5.1 — Synthetic training data generator (decision gate G2)

**🧑 You do first**
- Have `LLM_GEMINI_API_KEY` and/or `LLM_OPENROUTER_API_KEY` in `.env` (or Ollama with a 7–9B instruct model — Claude Code runs `ollama pull qwen2.5:7b-instruct` or a newer equivalent in the background if Ollama is on this machine; on the GPU PC you run it).
- After generation: **review a stratified 5% sample** (the script prints a sample file). Mark errors. If >5% of sampled rows have label errors, tell Claude Code what's wrong and regenerate that batch. Log each batch decision in `ml/data/synthetic/REVIEW_LOG.md`.

**🤖 Prompt for Claude Code**
````text
Task 5.1 — synthetic data generator. Read design §6.1 (intents, entity labels), §6.3, D7. Allowed new deps (ml): openai (OpenAI-compatible client for Gemini/OpenRouter/Ollama), tenacity, regex.

ml/src/arogya_ml/synth/:
- config: route selected by env SYNTH_ROUTE (`provider:model`, provider in {gemini, openrouter, ollama}; default = first route of LLM_ANSWER_ROUTES) → base_url + key from env. Default temperatures 0.9 for diversity.
- Generation is SPAN-CONTROLLED, not free-form labelling: for each sample the script first SAMPLES a structured frame {intent, language bucket (bn | en | banglish | mixed), symptoms: [ontology code + chosen surface variant from content/ontology/symptoms.json], negated flags, duration expression, severity word, frequency word, age/sex mention?}, then asks the LLM to write ONE natural patient utterance that MUST contain the given surface strings verbatim (it may inflect around them). The script verifies every required surface string occurs exactly; computes char spans; rejects otherwise. This gives reliable BIO labels without trusting the LLM to label.
- Also generate non-symptom intents (greeting, thanks, goodbye, answer_yes/no/value in reply to each q_<slot> template, ask_health_info about KB topics, emergency phrasing, book_doctor, nutrition_help, cost_help, out_of_scope, smalltalk).
- Noise augmentation (deterministic, seeded): typos (keyboard-adjacent swaps), vowel dropping in Banglish ("prosrab"→"prsrb" rarely), elongation, missing spaces, mixed-case, Bangla/ASCII digits, code-switch insertion of English words into Bangla.
- Output JSONL schema (write ml/data/README section): {id, text, lang, intent, entities:[{start,end,label,code?,negated?}], duration_days?, severity?, frequency?, source:"synthetic", frame_hash, generator:{provider, model, prompt_version}}.
- Balanced targets in a YAML config: ~10k total; per language ≥2,000; negation ≥20%; mixed ≥15%; every ontology symptom ≥25 examples; every intent ≥300.
- Dedup (normalized text) + near-dup filter (char 5-gram Jaccard > 0.9).
- CLI: `arogya-ml synth generate --batch N --size 1000`, `arogya-ml synth sample-review --batch N --pct 5 --out ml/data/synthetic/review_batch_N.csv`, `arogya-ml synth stats`.
- Rate limiting/backoff for free tiers; resumable (skips completed frame hashes).
Run only a SMOKE generation of 20 samples now. Then ask me for a go-ahead and run the full batches in the background (LONG JOBS RULE).
Tests: frame sampling distribution, span verification (accept/reject cases), augmentation determinism, dedup.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
cd ml && uv run pytest -k synth
for b in 1 2 3 4 5 6 7 8 9 10; do uv run arogya-ml synth generate --batch $b --size 1000; uv run arogya-ml synth sample-review --batch $b --pct 5 --out data/synthetic/review_batch_$b.csv; done
uv run arogya-ml synth stats     # check balance targets
cd ..
```
Review every `review_batch_N.csv`, log in `REVIEW_LOG.md`.

**🔀 Git**
```bash
git add ml/ content/
git commit -m "ml(data): span-controlled synthetic utterance generator and reviewed dataset v1"
git push -u origin phase-05/ai-nlp-pipeline
```
*(Synthetic JSONL is small — a few MB — so it is committed. If > 50 MB, stop and ask about Git LFS.)*

---

### - [ ] Task 5.2 — Hand-written held-out test set + labeling tool + leakage guard

**🧑 You do first (manual, ~1–2 days — this is what makes your results credible)**
1. Write **≥300 utterances yourself, not with an LLM**: ≥75 per bucket (bn, en, banglish, mixed), ≥60 with negation, ≥40 multi-symptom, ≥30 emergencies, ≥30 non-symptom intents, plus answers to follow-up questions ("ha", "na", "jani na", "৪৫"). Ask 3–5 other people to contribute 30 each for diversity.
2. Label them with the tool Claude Code builds (or Label Studio if you prefer — Claude Code installs it in a separate venv; the converter supports its export).

**🤖 Prompt for Claude Code**
````text
Task 5.2 — test set tooling.
- ml/src/arogya_ml/labeling/cli_labeler.py: terminal labeler (rich) — loads a plain text file (one utterance per line), for each line: pick lang, intent, then mark entity spans by typing the exact substring + label + ontology code (autocomplete from content/ontology/symptoms.json variants), negated y/n, duration days, severity, frequency; writes JSONL in the same schema as Task 5.1 with source "handwritten". Resume support; edit/undo last.
- Converter from Label Studio JSON export to the same schema (in case owner uses it).
- `arogya-ml testset freeze` → writes ml/data/test_handwritten/test_v1.jsonl + MANIFEST sha256; refuses to overwrite a frozen version (new version = test_v2).
- Leakage guard `arogya-ml testset check-leakage`: fails if any normalized test text (or 5-gram Jaccard > 0.8) appears in synthetic/training data. Add to CI ml job.
- `arogya-ml testset stats`: counts per bucket/intent/negation — fails if below the minimums: 300 total, 75 per language, 60 negated, 40 multi-symptom, 30 emergency.
Tests for converter, freeze immutability, leakage detection.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
cd ml
uv run arogya-ml label --input data/test_handwritten/raw_utterances.txt     # label all
uv run arogya-ml testset stats && uv run arogya-ml testset freeze && uv run arogya-ml testset check-leakage
cd ..
```

**🔀 Git**
```bash
git add ml/
git commit -m "ml(data): hand-written held-out test set v1, labeling CLI and leakage guard"
git push
```

---

### - [ ] Task 5.3 — Normalizer (Python + TypeScript + shared fixtures)

**🤖 Prompt for Claude Code**
````text
Task 5.3 — normalizer. Follow the "Shared-logic pattern" in this phase file. Read design §6.1 step 2.

- content/nlp/normalization.json: char rules (Unicode NFC; Bangla digits ০-৯→0-9; remove ZWJ/ZWNJ except where needed for conjuncts — be careful, document), elongation collapse rule (3+ repeats → 1 for Latin, 2 for Bangla vowel signs), Banglish canonical variant map built from ontology banglish_variants + common function words (e.g. "kheyal|kheal"→"kheal", "hoy|hoi|hoe"→"hoy", "ache|ase|asey"→"ache"), punctuation/emoji handling (keep "?" as feature token), whitespace.
- normalize(text) -> {text: str, offsets: int[]} where offsets[i] = index in original for normalized char i (needed to map spans back).
- Python ml/src/arogya_ml/nlp/normalize.py and TS frontend/src/ai/nlp/normalize.ts, identical output.
- content/fixtures/nlp/normalize.jsonl ≥80 cases incl. Review Focus #1 inputs: mixed script "amar জ্বর 3 din dhore", emojis, ALL CAPS, Bangla digits, empty string, whitespace-only, 5,000-char paste (must complete < 50 ms in TS), RTL/garbage unicode, repeated punctuation.
- Property test (hypothesis in Py, fast-check in TS — both allowed dev deps): normalize never throws; offsets length == text length; offsets monotonic non-decreasing; idempotent (normalize(normalize(x).text).text == normalize(x).text).
Tests first. END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
cd ml && uv run pytest -k normalize && cd ..
cd frontend && pnpm vitest run src/ai/nlp/normalize && cd ..
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(nlp): text normalizer with offset map, Python/TS parity fixtures and property tests"
git push
```

---

### - [ ] Task 5.4 — Language identifier

**🤖 Prompt for Claude Code**
````text
Task 5.4 — language ID. Read design §6.1 step 3.
- Rule layer: Bengali-script char ratio ≥ 0.6 → bn; both scripts each ≥ 0.15 → mixed; else Latin → classifier.
- Classifier (en vs banglish): character 1–4-gram hashed features (2^18 buckets, explicit hashing function implemented identically in Py and TS — e.g. FNV-1a 32-bit over UTF-8 bytes), logistic regression trained in Python (scikit-learn) on synthetic+ontology variants (NOT the test set); export weights as content/nlp/langid_weights.json (float32 rounded to 6 decimals; bias; buckets; threshold). If the file > 2 MB, use L1 regularisation to sparsify and store sparse {index: weight}.
- identify(text_normalized) -> {lang: "bn"|"en"|"banglish"|"mixed", confidence}.
- Py ml/src/arogya_ml/nlp/langid.py (+ train script `arogya-ml nlp train-langid`) and TS frontend/src/ai/nlp/langid.ts. Fixtures content/fixtures/nlp/langid.jsonl (≥100). Both must agree 100% on fixtures; report accuracy on the hand test set (eval only).
Tests first. END-OF-TASK REPORT with accuracy per bucket.
````

**✅ Verify (Claude Code runs these)**
```bash
cd ml && uv run arogya-ml nlp train-langid && uv run pytest -k langid && cd ..
cd frontend && pnpm vitest run src/ai/nlp/langid && cd ..
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(nlp): script-rule plus char n-gram language identifier with shared weights"
git push
```

---

### - [ ] Task 5.5 — Rule extractors: negation, duration, severity, frequency

**🤖 Prompt for Claude Code**
````text
Task 5.5 — rule extractors. Read design §6.1 step 6, Review Focus #2.
- content/nlp/negation.json: cues with position (pre|post|both) and scope (max tokens, clause breakers like "kintu", "but", "তবে", ",", "."), pseudo-negation exceptions ("na hoy" inside questions? "nai to?" tag questions — document decisions), double negation handling.
  Bangla negation is mostly POST-positional ("jor nai", "betha korche na", "জ্বর নেই"); English pre-positional ("no fever", "not coughing", "without pain").
- content/nlp/duration.json: number words bn/banglish/en (ek/dui/tin…, এক/দুই…, one/two…), units (din/দিন/day, shoptah/সপ্তাহ/week, mash/মাস/month, bochor/বছর/year, ghonta/ঘণ্টা/hour), patterns ("3 din dhore", "gotokal theke"=1, "last week"=7, "kal raat theke", "অনেক দিন"→ null + flag vague).
- content/nlp/severity.json (mild/moderate/severe words incl. "khub", "onek", "ektu", "halka", "osojjo"=severe, "unbearable"), content/nlp/frequency.json ("bar bar", "ghono ghono", "প্রায়ই", "often", "sometimes", "all the time").
- APIs (Py + TS identical):
  detect_negation(tokens, entity_spans) -> list[bool]   (per entity)
  parse_duration(text) -> {days: float|null, vague: bool, span}
  parse_severity(text, entity_span?) -> "mild"|"moderate"|"severe"|null (nearest within window)
  parse_frequency(text) -> "rare"|"sometimes"|"often"|"constant"|null
  Tokenizer for rules: shared simple tokenizer (whitespace + punctuation split, Bangla danda "।" as clause break) implemented in both.
- Fixtures ≥150 for negation (≥50 Bangla post-positional, ≥30 Banglish, ≥30 English, scope-break cases "jor nai kintu matha betha ache" → fever negated, headache present), ≥80 duration, ≥50 severity/frequency.
Report negation accuracy on the hand test set (eval only).
Tests first. END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
cd ml && uv run pytest -k "negation or duration or severity or frequency" && cd ..
cd frontend && pnpm vitest run src/ai/nlp && cd ..
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(nlp): negation, duration, severity and frequency rule extractors in Python and TS"
git push
```

---

### - [ ] Task 5.6 — Lexicon matcher (ontology → symptom codes)

**🤖 Prompt for Claude Code**
````text
Task 5.6 — lexicon matcher. Read design §6.1 step 5.
- Build an index from the ontology (approved content pack or content/ontology/symptoms.json): all variants normalized with the Task 5.3 normalizer, tokenized.
- match(normalized_text) -> list[{start,end,code,score,variant}]: exact token-sequence match first (longest-match-wins, non-overlapping), then fuzzy for Latin-script tokens (Damerau-Levenshtein ≤1 for len 4–7, ≤2 for ≥8; never fuzzy on tokens < 4 chars) and for Bangla (exact + vowel-sign-insensitive comparison). Score in [0,1].
- merge_entities(model_spans, lexicon_spans) -> final spans: overlapping spans → prefer model span boundaries with lexicon code if model code missing/low confidence; lexicon-only spans kept if score ≥ 0.85; model-only spans kept if prob ≥ τ (config).
- Map every final SYMPTOM span to a code: model span text → lexicon lookup → nearest variant by fuzzy score; unresolved spans flagged `code: null` (dialogue will ask clarify).
- Py + TS implementations, fixtures content/fixtures/nlp/lexicon.jsonl (≥100). Performance: TS match on 300-char text < 10 ms with ~1,000 variants (precompiled trie).
Tests first. END-OF-TASK REPORT with lexicon-only F1 on the hand test set (baseline for comparing models).
````

**✅ Verify (Claude Code runs these)**
```bash
cd ml && uv run pytest -k lexicon && cd ..
cd frontend && pnpm vitest run src/ai/nlp/lexicon && cd ..
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(nlp): trie-based lexicon matcher with fuzzy matching and entity merge"
git push
```

---

### - [ ] Task 5.7 — Model benchmark (decision gate G3)

**🧑 You do first**
- Run the benchmark on your NVIDIA PC (Claude Code gives the command). It trains each candidate ~3 seeds; expect 1–4 h total.
- **Decide** the base model from the report → tell Claude Code → it writes `docs/decisions/ADR-0002-nlp-model.md`.

**🤖 Prompt for Claude Code**
````text
Task 5.7 — joint intent+NER model benchmark. Read design §6.4. Allowed new deps (ml, in an optional dependency group "train"): torch, transformers, datasets, accelerate, seqeval, evaluate, onnx, onnxruntime, optimum.

ml/src/arogya_ml/nlp/model/:
- JointModel(nn.Module): pretrained encoder + intent head (CLS/mean-pool → linear) + token-classification head (BIO over labels SYMPTOM, BODY_PART, DURATION, SEVERITY, FREQUENCY, AGE, SEX). Loss = CE_intent + λ·CE_tokens (λ=1 default). Word-piece label alignment: label first sub-token, -100 others.
- Input text = normalized text (Task 5.3) — the model trains on exactly what the runtime feeds it.
- Data: synthetic (train/val split 90/10 by frame_hash groups to avoid near-dup leakage) ; evaluation on the hand test set ONLY at the end.
- Train script with config YAML (lr, epochs, batch, max_len 128, warmup, seed, fp16 on CUDA), early stopping on val.
- benchmark command `arogya-ml nlp benchmark --candidates config/candidates.yaml --seeds 3` for candidates:
  microsoft/Multilingual-MiniLM-L12-H384, distilbert-base-multilingual-cased, xlm-roberta-base (and any newer small multilingual encoder you find on the HF Hub with documented Bengali pretraining — list it with citation; ask me before adding more than one).
  For each: val + TEST metrics (intent acc, macro-F1; entity micro-F1 via seqeval; per-language-bucket F1; negation handled by rules so evaluate full pipeline too: model+lexicon merge+rules), params, fp32 size, int8 ONNX size (quick export), CPU latency p50/p95 (onnxruntime, batch 1, 64 tokens, 200 runs), and ALSO lexicon-only baseline from Task 5.6.
- Report ml/reports/nlp_benchmark_<date>.md with a table, per-bucket breakdown, confusion matrix for intents, top 20 error examples per candidate, and a recommendation paragraph using the selection criteria in design §6.4.
Run a smoke benchmark yourself (1 candidate, 200 samples, 1 epoch, CPU). Give me the full command — it runs on my GPU PC.
Tests: label alignment, joint loss shapes, metrics computation on tiny fixture.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
cd ml && uv sync --group train
uv run arogya-ml nlp benchmark --candidates config/candidates.yaml --seeds 3     # GPU PC
cd ..
```
Read `ml/reports/nlp_benchmark_*.md` → decide → tell Claude Code: *"Write ADR-0002 choosing <model> because <reasons from report>."*

**🔀 Git**
```bash
git add -A
git commit -m "ml(nlp): joint intent+NER training, candidate benchmark report and ADR-0002"
git push
```

---

### - [ ] Task 5.8 — Final training, ONNX int8 export, parity, model card

**🤖 Prompt for Claude Code**
````text
Task 5.8 — production model for the base chosen in ADR-0002.
- `arogya-ml nlp train-final --base <model> --seeds 5` trains 5 seeds, picks the best by val macro-F1 (not test), saves to ml/artifacts/nlp/<version>/.
- Export: torch.onnx.export of JointModel with dynamic axes (batch, seq) → outputs intent_logits, token_logits; opset ≥ 17; then onnxruntime.quantization.quantize_dynamic (int8, per-channel where supported). Keep tokenizer.json + config + labels.json (intent list, BIO list) next to it.
- Parity test: 300 random synthetic + all test texts — fp32 torch vs int8 ONNX: intent argmax agreement ≥ 99%, token argmax agreement ≥ 98%, max |Δprob| report. Fail export if below.
- Size check: int8 file ≤ 130 MB, else report options (smaller base / pruning) and stop.
- Final test-set evaluation (full pipeline: normalize → model → lexicon merge → rules) → ml/reports/nlp_final_<version>.md with the targets table from this phase file (pass/fail per target).
- Model card ml/reports/model_card_nlp_<version>.md: intended use, out-of-scope use, data (synthetic generation method, hand test set), metrics per bucket, known failure modes (top errors), ethical notes.
- `arogya-ml nlp publish --version X` uploads ONNX + tokenizer + labels + model card to HF Hub repo models/nlp/<version>/ and prints sha256 + size.
Smoke-test export on the smoke model. Give me the training/export commands for the GPU PC; run the publish step yourself (ask first — it uploads to HF Hub) once the artifacts are on this machine.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
cd ml
uv run arogya-ml nlp train-final --base <model> --seeds 5      # GPU PC
uv run arogya-ml nlp export --version 1.0.0 && uv run pytest -k parity
uv run arogya-ml nlp evaluate --version 1.0.0                   # read targets table
uv run arogya-ml nlp publish --version 1.0.0
cd ..
```
If a target fails → stop; discuss with Claude Code (more variants in the ontology? more synthetic data for the weak bucket? rules?) and iterate before continuing.

**🔀 Git**
```bash
git add -A
git commit -m "ml(nlp): final joint model v1.0.0, int8 ONNX export with parity tests and model card"
git push
```

---

### - [ ] Task 5.9 — Browser inference wrapper + model registry

**🤖 Prompt for Claude Code**
````text
Task 5.9 — run the NLP model in the browser and register it on the server.

Frontend (allowed deps: onnxruntime-web, @huggingface/transformers (tokenizer only)):
- frontend/src/ai/nlp/model.ts: class NlpModel { static load(files: {onnx: ArrayBuffer, tokenizerJson: string, labels: Labels}): Promise<NlpModel>; predict(normalizedText): Promise<{intent: {label, prob, distribution}, tokens: BIO decode → spans [{start,end,label,prob}] mapped back to NORMALIZED char offsets}> }.
  Use transformers.js tokenizer from the local tokenizer.json (env.allowRemoteModels = false); onnxruntime-web WASM backend with SIMD + threads when crossOriginIsolated, else single-thread; WebGPU EP optional behind a flag.
  BIO decoding must match Python exactly (implement the same decode rules; I-without-B starts a span).
- Parity fixtures: Python writes content/fixtures/nlp/model_parity_<version>.jsonl (text → expected intent + spans) for 100 texts; TS test loads the model files from ml/artifacts (skip test with a clear message if files are absent; CI downloads them from HF Hub by sha256 in a cached step).
- Benchmark page (dev only route /dev/nlp-bench): runs 100 predictions, shows p50/p95 — owner runs it on a real phone.

Backend:
- models module: MlModel(name, task, version, files: [{path, url, sha256, size}], metrics jsonb, status draft|published|retired, published_at). Admin API: POST /api/v1/admin/models (register), POST /{id}/publish, POST /{id}/retire. Manifest (/api/v1/manifest) now lists published models (latest per name).
- CLI `arogyax models register --name nlp_joint --version 1.0.0 --from-hf models/nlp/1.0.0` reads sizes/sha256 from HF.
Tests: BIO decode parity, manifest includes published model only, admin-only endpoints.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make check
cd backend && uv run arogyax models register --name nlp_joint --version 1.0.0 --from-hf models/nlp/1.0.0 && cd ..
# open http://localhost:5173/dev/nlp-bench on your phone (same Wi-Fi, vite --host) — note p95
```
Record the phone p95 in the final report; if > 300 ms, discuss (smaller model, WebGPU, shorter max_len).

**🔀 Git**
```bash
git add -A
git commit -m "feat(nlp): browser ONNX inference wrapper with parity fixtures and server model registry"
git push
```

---

### - [ ] Task 5.10 — End-to-end NLP pipeline module + eval report

**🤖 Prompt for Claude Code**
````text
Task 5.10 — compose the full understanding pipeline as ONE function in both languages and evaluate it.
- TS: frontend/src/ai/nlp/pipeline.ts: analyze(text, ctx: {expectingSlot?: SlotSpec, locale}) -> TurnAnalysis
  TurnAnalysis = {original, normalized, lang: {lang, confidence}, intent: {label, prob}, entities: [{start,end (ORIGINAL offsets), label, code|null, negated, severity|null, prob, source: model|lexicon|both}], duration: {days|null, vague}, frequency|null, lowConfidence: boolean, answer?: {kind: yes|no|unknown|value, value?}}.
  When ctx.expectingSlot is set (dialogue asked a yes/no or value question), apply answer parsing first: yes/no/unknown lexicons (ha, hya, ji, হ্যাঁ, yes, na, না, nah, jani na, জানি না, don't know), numbers incl. Bangla digits/words — this avoids sending "ha" through symptom NER.
- Python twin ml/src/arogya_ml/nlp/pipeline.py (used for evaluation and by the server fallback).
- Golden fixtures content/fixtures/nlp/pipeline.jsonl (≥60 incl. the proposal scenario "Amar bar bar prosrab hoy, khub pipasa lage." → polyuria (frequency often) + polydipsia (severity severe), intent report_symptom, lang banglish).
- `arogya-ml nlp eval-pipeline --version X` → ml/reports/nlp_pipeline_<version>.md: all targets, per bucket, ablation table (lexicon-only / model-only / model+lexicon / +rules), error analysis with 30 examples, latency.
- Never throws on any input (Review Focus #1) — property test with random unicode in TS and Py.
Tests first. END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
cd ml && uv run arogya-ml nlp eval-pipeline --version 1.0.0 && cd ..
cd frontend && pnpm vitest run src/ai/nlp && cd ..
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(nlp): end-to-end understanding pipeline with slot-answer parsing and ablation report"
git push
```

---

## Finish Phase 5
```bash
git add docs/CHANGELOG.md && git commit -m "docs: changelog for phase 5" && git push
gh pr create --base main --head phase-05/ai-nlp-pipeline --title "Phase 5: Arogya AI NLP datasets and hybrid pipeline" --web
gh pr checks --watch
gh pr merge --squash --delete-branch
git switch main && git pull --ff-only
git tag -a phase-05 -m "Phase 5 complete: NLP v1.0.0" && git push origin phase-05
```
**Upgrade notes:** model `nlp_joint@1.0.0` on HF Hub; registry row must be created on each environment (`arogyax models register …`); CI downloads model files by sha256.
