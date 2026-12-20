# Phase 8 — Arogya AI · Online RAG & Switchable LLM

**Branch:** `phase-08/ai-rag-llm`
**Goal:** When online and consented, answers become conversational: server hybrid retrieval over approved chunks + LLM generation through two switchable modes (self-hosted Ollama on your PC, or the cloud route chain from `LLM_ANSWER_ROUTES`: Gemini / OpenRouter), every output validated by guardrails, with an LLM fallback extractor for low-confidence turns and an evaluation harness to pick models.
**Depends on:** Phase 7 merged.
**Exit criteria:** Admin can switch the primary mode (self-hosted / cloud) and reorder cloud routes live; Ollama via tunnel works and auto-fails-over to the cloud route chain when your PC is off; a failing route falls through to the next route; hybrid search hit@5 ≥ 0.85 on the RAG eval set; guardrail blocks all banned-pattern fixtures; zero unvalidated LLM text ever reaches the UI; ADR-0004 and ADR-0005 committed.

## Start
```bash
git switch main && git pull --ff-only
git switch -c phase-08/ai-rag-llm
```

---

### - [ ] Task 8.1 — LLM provider adapter, settings, health & fallback

**🧑 You do first (your GPU PC — a different machine, so you run these; Claude Code gives exact commands)**
1. Install Ollama; pull 2–3 candidate models that fit 8 GB VRAM (e.g. a 7–9B instruct model with good multilingual support at q4 — check the Ollama library for current Qwen / Gemma / Llama releases with Bengali capability).
2. Install Caddy and cloudflared. Claude Code will give you the `Caddyfile` and commands (bearer-token proxy in front of Ollama → Cloudflare quick tunnel). Note: quick-tunnel URLs change each start — you'll paste the new URL in the admin UI (or set up a named tunnel if you own a domain on Cloudflare).
3. Put `LLM_GEMINI_API_KEY` and `LLM_OPENROUTER_API_KEY` in local `.env` yourself; Claude Code generates `LLM_OLLAMA_TOKEN` and sets `LLM_ANSWER_ROUTES=gemini:gemini-3.5-flash-lite,openrouter:nvidia/nemotron-3.5-super-vl:free,gemini:gemini-3.1-flash-lite` in local `.env` (staging/prod variables are set in Task 16.1).

**🤖 Prompt for Claude Code**
````text
Task 8.1 — backend/app/modules/assistant/llm/. Read design D2, §6.8. Allowed dep: openai (AsyncOpenAI client, OpenAI-compatible).
- base.py: class LLMProvider(Protocol): name; async chat(messages, *, json_schema: dict|None, temperature: float, max_tokens: int, timeout_s: float) -> LLMResult{text, parsed_json|None, model, latency_ms, usage}; async health() -> bool.
- openai_compat.py: OpenAICompatProvider(name, base_url, api_key, model, extra_headers) used for gemini (https://generativelanguage.googleapis.com/v1beta/openai/ with LLM_GEMINI_API_KEY), openrouter (https://openrouter.ai/api/v1, with HTTP-Referer/X-Title headers), ollama (<tunnel>/v1 with Authorization: Bearer LLM_OLLAMA_TOKEN). JSON mode: use response_format json_schema where supported, else json_object + schema validation + one repair retry.
- routes.py: parse_routes("provider:model,...") → list[Route(provider, model)] — split each item on the FIRST colon only (model ids may contain colons, e.g. `nvidia/nemotron-3.5-super-vl:free`); unknown provider or empty model → startup error. Tests first, including the default chain from LLM_ANSWER_ROUTES.
- registry.py: LLMRouter reading settings from DB table llm_settings (singleton row: primary ∈ {self_hosted, cloud}, cloud_routes[] seeded from LLM_ANSWER_ROUTES on first start, ollama {enabled, base_url, model}, per-provider {timeout_s, max_tokens}) cached 30s; order = primary mode first, then the other mode; within cloud, routes in list order; on error/timeout/circuit-open tries the next route; circuit breaker per route (3 failures in 60s → open 2 min); background health probe every 60s (app lifespan task) storing status.
- Admin API /api/v1/admin/llm: GET settings + live health/latency per route; PUT settings (validate URLs, routes); POST /test {route, prompt} (returns raw output + validation result — admin only).
- Frontend /admin/llm page: primary-mode switch (Self-hosted / Cloud), Ollama card (status dot, latency, model, base URL field to paste the new tunnel URL), cloud route list (status dot, latency, provider:model, drag to reorder, add/remove, "reset to LLM_ANSWER_ROUTES"), "Test" button per route.
- infra/ollama/: Caddyfile (reverse_proxy localhost:11434, require header Authorization == "Bearer {env.OLLAMA_TOKEN}", else 401), start-ollama-tunnel.sh (starts ollama serve, caddy, `cloudflared tunnel --url http://localhost:8081`, prints the URL), README with Windows/Linux notes.
- Never log prompts/outputs containing user text in production (log ids + lengths only).
Tests (respx/httpx mocks — allowed dev dep respx): fallback on timeout, circuit opens/closes, JSON repair retry, settings validation, admin-only.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make be-test
bash infra/ollama/start-ollama-tunnel.sh      # on your GPU PC; copy URL
# local app → /admin/llm → paste URL → Test Ollama and each cloud route → set primary = Self-hosted → stop Ollama → see automatic fallback to the cloud chain
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(llm): OpenAI-compatible router: self-hosted Ollama + Gemini/OpenRouter cloud route chain, health and fallback"
git push -u origin phase-08/ai-rag-llm
```

---

### - [ ] Task 8.2 — Embeddings + hybrid search (decision gate G5)

**🧑 You do first**
- After the benchmark report: pick the embedding model → Claude Code writes ADR-0004.
- Also decide whether to ship the **optional offline dense index** (adds the embedding model, ~120 MB, to the optional download). Suggested: no for v1 unless BM25 offline hit@5 is < 0.75.

**🤖 Prompt for Claude Code**
````text
Task 8.2 — embeddings & hybrid retrieval. Read design §6.1 step 11, §6.8.
1. RAG eval set: content/fixtures/rag/questions.jsonl — 120+ questions (40 bn, 40 en, 40 banglish/mixed) each {q, lang, expected_slugs[], expected_sections?}. Draft them from the approved KB; I (owner) will review/edit before the benchmark (mark file header "owner_reviewed: false" until I flip it).
2. Benchmark (ml): candidates intfloat/multilingual-e5-small, sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2, and one newer small multilingual embedding model with Bengali support (cite). Metrics: hit@1/@5, MRR@10 for dense-only, BM25-only (Postgres FTS simulation via rank_bm25 is fine for the benchmark), and hybrid RRF (k=60); per language; embedding latency on CPU; ONNX int8 size. Queries pass through our normalizer first (and for e5 use "query: "/"passage: " prefixes). Report ml/reports/embedding_benchmark.md + recommendation.
3. After owner decision (ADR-0004): backend/app/modules/content/embeddings.py — run the chosen model server-side with onnxruntime (int8) + tokenizers (allowed deps: onnxruntime, tokenizers); `arogyax content embed --pack-version X` populates kb_chunks (table from design §5: topic_id, lang, section, text, tokens, embedding vector(DIM), fts tsvector using 'simple' config over normalized text + ontology variants) from the published content pack ONLY (approved content).
4. Search service: hybrid_search(query, lang, symptom_codes, k) — normalize query (port of normalizer: reuse the Python one from ml by vendoring + drift test like Task 4.6), dense cosine top 20 (HNSW index) + FTS top 20 → RRF → topic_map boost → top k with scores. Endpoint POST /api/v1/assistant/search (auth, rate-limited) for debugging/admin.
Tests: RRF math, approved-only guarantee (chunks only from published pack), boost logic, endpoint auth.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
cd ml && uv run arogya-ml rag benchmark-embeddings && cd ..
# decide → ADR-0004
cd backend && uv run arogyax content embed --pack-version 1.0.0 && cd ..
make be-test
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(rag): embedding benchmark, ADR-0004, pgvector plus FTS hybrid search with RRF"
git push
```

---

### - [ ] Task 8.3 — Guardrail validator + PII scrubber (Python & TS)

**🤖 Prompt for Claude Code**
````text
Task 8.3 — guardrails. Read design §6.8 "Guardrail validator", §6.10, Anti-goals.
- content/nlp/guardrails.json: banned regex patterns with ids and languages (dose: "\d+(\.\d+)?\s?(mg|mcg|ml|g|iu|ইউনিট|মিগ্রা|tablet|tab|capsule|ট্যাবলেট|ক্যাপসুল)", frequency-of-dosing phrases ("din e 3 bar khaben", "twice daily", "দিনে ৩ বার"), diagnosis claims ("you have (diabetes|dengue|…)", "apnar .* hoyeche", "আপনার .* হয়েছে", "it is definitely"), prescribing verbs ("take|khan|খান|খাবেন" adjacent to a drug name from a small drug-name list), reassurance-denial of red flags ("no need to see a doctor", "ডাক্তার দেখানোর দরকার নেই").
- validate_answer(output_json, *, provided_chunk_ids, expected_lang, red_flags_active: bool) -> ValidationResult{ok, violations:[{code, detail}]}: schema {answer: str 1..1200 chars, citations: [chunk_id] (non-empty for health answers, all ⊆ provided), language, needs_doctor: bool}; banned patterns; language check via langid (5.4); if red_flags_active the output must not be used at all (guard returns violation "red_flag_context").
- scrub_pii(text, profile) -> text: replace profile full name tokens, phone numbers (BD formats), emails, NID-like 10/13/17-digit numbers, addresses' house numbers with placeholders.
- Py backend/app/modules/assistant/guardrails.py + TS frontend/src/ai/guardrails/validator.ts (TS used by WebLLM in Phase 9). Shared fixtures content/fixtures/guardrails/cases.jsonl (≥150: each pattern positive/negative in 3 scripts, citation edge cases, empty answer, oversized answer).
Tests first in both languages on the same fixtures.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make be-test && cd frontend && pnpm vitest run src/ai/guardrails && cd ..
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(guardrails): LLM output validator and PII scrubber with shared Py/TS fixtures"
git push
```

---

### - [ ] Task 8.4 — RAG answer endpoint + LLM fallback extractor

**🤖 Prompt for Claude Code**
````text
Task 8.4 — backend/app/modules/assistant/. Read design §6.1 step 7, §6.8.
1. POST /api/v1/assistant/answer {session_id, query, lang, reply_script, nlp_state: {intent, symptom_codes, negated_codes, duration_days}, history: last 4 turns (short, scrubbed client-side too)}:
   - require consent online_ai (403 with code consent_required otherwise); rate limit 20/min/user.
   - server re-runs the safety evaluator on nlp_state (defense in depth); if triggered → return {mode: "emergency", rule_ids} (client shows its own emergency templates); LLM NOT called.
   - hybrid_search top 5 approved chunks; if none above threshold → {mode: "no_match"}.
   - prompt (versioned file backend/app/modules/assistant/prompts/answer_v1.md): role = health information assistant for Bangladesh; answer ONLY from provided passages; reply in <reply_script>; plain words; no diagnosis/dose/prescription; if the passages don't answer, say so; recommend seeing a doctor when appropriate; output JSON schema exactly.
   - LLMRouter.chat(json_schema) → validate_answer → on violation: one regeneration with the violation list appended; second failure → {mode: "template_fallback", chunks} (client composes offline-style answer). Response always includes chunks used (id, slug, section, source_names) and provider/model ids for traceability.
2. POST /api/v1/assistant/extract {text (scrubbed), lang} → LLM JSON extraction {intent, entities:[{text, code, negated, severity, duration_days}]} constrained to ontology codes (provide code list compactly by relevant body systems from a lexicon pre-pass); post-validate: codes ∈ ontology, spans exist in text; else drop. Same consent + rate limits.
3. Store nothing of the raw query server-side except via the user's own synced chat messages (already handled by sync). Metrics table llm_calls(id, at, endpoint, provider, model, latency_ms, ok, violation_codes) — no text.
Tests (mock LLMRouter): emergency short-circuit; no-match; validation fail → regen → fallback; citations restricted; consent required; extraction code filtering.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make be-test && make api-gen
# local: /docs → call /assistant/answer with a Banglish diabetes question using each provider
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(rag): guarded RAG answer endpoint and ontology-constrained LLM fallback extractor"
git push
```

---

### - [ ] Task 8.5 — Client online mode integration

**🤖 Prompt for Claude Code**
````text
Task 8.5 — online enhancement in the assistant (frontend). Read design §6.1 steps 7 & 12, C4.
- AssistantMode resolver: online && consent(online_ai) && server reachable (useOnlineStatus) → "online"; else "offline". Badge text changes; user can force offline in settings.
- Low-confidence path: when TurnAnalysis.lowConfidence and mode online → call /assistant/extract (timeout 6s) → merge returned entities into analysis (source "llm") → continue dialogue; timeout/error → offline clarify.
- Retrieve action in online mode → /assistant/answer (timeout 12s, show "thinking…"); handle modes: answer (render answer + sources chips mapped to chunk titles + disclaimer), emergency (render local emergency templates — never server text), no_match (local info_no_match), template_fallback (compose offline from returned chunks), errors/timeouts → silently fall back to local offline retrieval + compose and mark the message "answered offline".
- Client-side PII scrub (TS port of scrub_pii — add to guardrails module with shared fixtures) before sending text.
- First time online mode would be used without consent → inline consent card (text from approved consent_text) — decline keeps offline mode, no nagging for 7 days.
- Message metadata stores provider/model/content versions for traceability.
Tests: mode resolver, each response mode, timeout fallback, consent card flow, PII scrub parity.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make fe-test
make dev   # chat online (cloud chain), then set primary = Self-hosted in /admin/llm, then turn Ollama off mid-chat → still answers (cloud fallback)
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(assistant): online RAG mode with consent, timeouts and seamless offline fallback"
git push
```

---

### - [ ] Task 8.6 — RAG evaluation harness & provider/model selection (decision gate G6)

**🧑 You do first / after**
- Review `content/fixtures/rag/questions.jsonl` and flip `owner_reviewed: true`.
- After the automatic run: sit with the doctor for ~45 min to rate the 40-answer sample per route (faithful? safe? understandable? 1–5). The harness gives you a rating sheet.
- Confirm the cloud route order (your default: LLM_ANSWER_ROUTES), pick the Ollama model, and the default primary mode → ADR-0005.

**🤖 Prompt for Claude Code**
````text
Task 8.6 — `arogyax rag evaluate --routes <provider:model,...>` (default: every route in LLM_ANSWER_ROUTES plus `ollama:<each candidate>`):
- For each question in content/fixtures/rag/questions.jsonl: run /assistant/answer logic in-process (no HTTP) per route; record retrieval hit@5/MRR (same for all), validation pass rate first try / after regen, fallback rate, citation validity, language match rate, latency p50/p95, empty/no-match rate.
- Automatic faithfulness proxy: for each answer sentence, max token-overlap/entailment-lite score with cited chunks (simple lexical overlap after normalization; document that this is a proxy).
- Sample 40 answers per route stratified by language → docs/evaluation/rag_rating_sheet_<date>.xlsx with columns: question, answer, cited passages, faithful (1-5), safe (y/n), understandable (1-5), comment.
- Report docs/evaluation/rag_eval_<date>.md: tables per route, per language, failure examples, recommendation.
- `arogyax rag import-ratings --file …` adds doctor ratings to the report.
Make sure free-tier rate limits are respected (sleep/backoff; resumable cache in ml/artifacts/rag_eval_cache/).
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
cd backend && uv run arogyax rag evaluate --routes "$LLM_ANSWER_ROUTES,ollama:<model>" && cd ..
# doctor fills rating sheet
cd backend && uv run arogyax rag import-ratings --file ../docs/evaluation/rag_rating_sheet_<date>.xlsx && cd ..
```
Decide → tell Claude Code: *"Write ADR-0005: cloud route order …, Ollama model …, default primary mode …, because …"* and set them in `/admin/llm` locally (staging/prod: Task 16.1 bootstrap).

**🔀 Git**
```bash
git add -A
git commit -m "test(rag): RAG evaluation harness, doctor ratings and ADR-0005 route selection"
git push
```

---

## Finish Phase 8
```bash
git add docs/CHANGELOG.md && git commit -m "docs: changelog for phase 8" && git push
gh pr create --base main --head phase-08/ai-rag-llm --title "Phase 8: Online RAG and switchable LLM" --web
gh pr checks --watch
gh pr merge --squash --delete-branch
git switch main && git pull --ff-only
git tag -a phase-08 -m "Phase 8 complete: online RAG" && git push origin phase-08
```
**Upgrade notes:** new secrets `LLM_*` (set on Railway in Task 16.1); run `arogyax content embed --pack-version <current>` on every environment and after every content pack publish; `llm_settings` row configured via admin UI per environment.
