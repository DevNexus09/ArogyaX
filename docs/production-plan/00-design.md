# ArogyaX — System Design (v1)

> Source: *ArogyaX Proposal.pdf* + decisions taken with the product owner on 2026-12-19.
> This document is the single architectural reference. Every phase file in `docs/production-plan/` points back here.
> Claude Code: read this file before starting any task.

---

## 1. Intent

ArogyaX is an **offline-first, multilingual (Bangla / English / Banglish / mixed) healthcare PWA for Bangladesh** that walks a patient from *"I have a health concern"* → *preliminary screening* → *verified doctor* → *consultation & prescription* → *cost-aware follow-up*.

**Arogya AI (Module 1) is the centrepiece.** It must understand informal Bangla/Banglish symptom descriptions **offline**, ask the right follow-up questions, run a calibrated diabetes risk screening only when all inputs exist, and answer health questions **only from doctor-reviewed guidance** — never diagnosing or prescribing.

It is an academic prototype built to production engineering standards.

## 2. Goals / Non-goals / Anti-goals

**Goals**
- G1 Five connected modules: Arogya AI, Nutrition, Appointments, Telemedicine, Facility & Cost finder.
- G2 Arogya AI works fully offline after a one-time content/model download.
- G3 Measurable NLP quality on a hand-written held-out test set (symptom F1, intent accuracy, negation, code-mix).
- G4 Zero double-booking under concurrency; zero lost/duplicate records in sync.
- G5 Deployable on free tiers only.

**Non-goals (v1)**: payments, SMS (adapter stub only), mental-health companion, maternal module, nationwide price coverage (Dhaka only), second screening model, native mobile apps.

**Anti-goals (failure even if it "works")**
- The assistant states or implies a diagnosis, a dose, or a prescription.
- An LLM decides urgency/triage. (Red-flag rules decide; they run first, always.)
- Any guidance text shown to a patient that a doctor has not approved (except LLM phrasing that is grounded + validated against approved chunks; see §6.8).
- A booking shown as "confirmed" from offline/cached data.
- A price shown without its source and date.

## 3. Decisions log (owner-confirmed)

| # | Decision |
|---|---|
| D1 | NLP approach **A — Hybrid**: rule normalization + multilingual lexicon/fuzzy match + fine-tuned small transformer (intent + symptom NER) exported to ONNX int8, run in browser and server; rule-based negation/duration/severity. |
| D2 | Online LLM: **switchable** between two main modes — **self-hosted Ollama on owner's PC (NVIDIA 8GB+)** exposed via Cloudflare Tunnel, and a **cloud route chain** of free hosted models set by `LLM_ANSWER_ROUTES` (ordered `provider:model` list; default `gemini:gemini-3.5-flash-lite,openrouter:nvidia/nemotron-3.5-super-vl:free,gemini:gemini-3.1-flash-lite`). All via one OpenAI-compatible adapter; admin picks the primary mode and can reorder routes; the other mode is the fallback. Groq is used only for online voice transcription (§6.9). |
| D3 | Offline replies: **retrieval + reviewed templates by default**; optional downloadable tiny in-browser LLM (WebLLM, WebGPU only) that only rephrases retrieved approved text. |
| D4 | Hosting: **free tiers only**. |
| D5 | A **doctor reviews** safety rules, red flags, screening workflow wording and every guidance topic. Review status is enforced in software. |
| D6 | Telemedicine: **own WebRTC** + FastAPI WebSocket signaling + Cloudflare free TURN (Metered Open Relay as fallback). |
| D7 | NLP data: **LLM-generated synthetic training data + owner review**; **hand-written held-out test set (~300+ utterances)** never used in training. |
| D8 | Geography: **Dhaka** — ~20–40 facilities, ~50–100 tests/medicines with curated prices. |
| D9 | No payments. Fees displayed only. |
| D10 | Notifications: **email (Brevo free) + web push (VAPID) + in-app inbox**. SMS = interface stub. |
| D11 | Git: one branch per phase/module, every task = one commit + push, PR to `main`, **GitHub Actions CI must be green**, owner reviews and **squash-merges**. |
| D12 | Knowledge base: **25–40 common Bangladeshi conditions** + danger signs + first aid. |
| D13 | Screening models: **diabetes only** (UCI Early Stage Diabetes, collected at Sylhet Diabetes Hospital), with a pluggable pattern for more. |

### Calls made by the architect (owner may override)
| # | Call | Why |
|---|---|---|
| C1 | Monorepo: `frontend/`, `backend/`, `ml/`, `content/`, `infra/`, `docs/`. | One PR can touch model + runtime + UI consistently. |
| C2 | Frontend: React 19 + TypeScript + Vite + Tailwind v4 + vite-plugin-pwa (Workbox) + Dexie + TanStack Query + React Router + i18next (bn/en). pnpm. Vitest + Testing Library + Playwright. | Proposal stack + standard tooling. |
| C3 | Backend: Python 3.12, FastAPI, SQLAlchemy 2 (async) + Alembic, Pydantic v2, `uv`. pytest + httpx. Ruff + mypy. | Proposal stack. |
| C4 | **The assistant pipeline (normalize → langID → NLP → negation → safety → dialogue → compose) runs in the client (TypeScript)** in both online and offline modes. The server provides: retrieval over pgvector, LLM generation, LLM fallback extraction, model/content distribution, sync. | One implementation of dialogue & safety logic → offline and online behave identically. No Python/TS drift on the critical path. |
| C5 | Safety rules, screening workflows, symptom ontology, templates are **versioned JSON data**, not code. Both TS and Python evaluators run the **same golden fixture files** in CI ("conformance fixtures"). | Doctor reviews data, not code; drift is caught by CI. |
| C6 | Hosting map: PWA → **Cloudflare Pages**; API → **Railway Free plan (Docker, 0.5 GB RAM / 1 vCPU per service; RAM budget: no in-process models, server query embeddings + OCR behind flags — see ADR-0001)**; DB → **Neon Postgres (pgvector)**; files → **S3-compatible** (Cloudflare R2, or Supabase Storage S3 endpoint if R2 needs a card); models/content packs → **Hugging Face Hub** public model repo; cron → **cron-job.org** hitting an authenticated job endpoint; email → **Brevo**; TURN → **Cloudflare Realtime TURN**. Local dev → Docker Compose (Postgres+pgvector, SeaweedFS as local S3 — ADR-0010, Mailpit). | HF Docker Spaces now need a paid plan (2026-12-19). The assistant pipeline runs client-side (C4), so the API fits 0.5 GB if heavy features stay optional; fallback Oracle Always Free VM. Recorded in `docs/decisions/ADR-0001-hosting.md` (free-tier limits change). |
| C7 | Auth: email + password (argon2id), short-lived JWT access token (memory) + rotating refresh token (IndexedDB, reuse detection, revocable). Offline unlock with cached session + optional PIN. | Cross-site cookies between Pages and the Railway API are unreliable (Safari). |
| C8 | Diabetes model: logistic regression vs XGBoost vs RF compared with stratified repeated CV; chosen model calibrated (isotonic/sigmoid) → ONNX (skl2onnx/onnxmltools) → onnxruntime-web. | Proposal; 520 rows needs honest CV + calibration. |
| C9 | OCR online only (Tesseract ben+eng for print; optional vision LLM via the same provider switch for handwriting). Offline = manual item entry matched against local catalogue. | Keeps offline bundle small; proposal allows it. |
| C10 | Nutrition optimizer runs **client-side** (glpk.js WASM or javascript-lp-solver; picked in a spike) so it works offline. | Proposal requires offline planning. |
| C11 | Prescriptions are structured records signed server-side with **Ed25519**; PDF rendered with WeasyPrint + Noto Sans Bengali; QR verify page. | "Signed/verified prescriptions." |
| C12 | All times stored UTC, displayed Asia/Dhaka. All money BDT integer paisa. | Avoid float/timezone bugs. |

## 4. Architecture

```
┌──────────────────────── Browser / installed PWA (Cloudflare Pages) ─────────────────────────┐
│ React UI (bn/en) ─ Service Worker (Workbox precache + runtime cache)                         │
│ Dexie (IndexedDB): profile, chats, screenings, plans, appointments cache, records, outbox,   │
│                    content pack, catalogues, model blobs (Cache Storage)                      │
│ Arogya AI runtime (Web Worker):                                                               │
│   normalize → langID → ONNX NLP (intent+NER) → negation/duration/severity rules              │
│   → SAFETY ENGINE (red flags, runs first) → DIALOGUE ENGINE (workflow slot filling)          │
│   → diabetes ONNX model (only when all inputs present) → RETRIEVAL (local index)             │
│   → COMPOSER (templates | online RAG | optional WebLLM rephrase)                              │
│ ASR: offline Whisper-ONNX (transformers.js) | online server ASR (consent) | typed fallback   │
│ Nutrition optimizer (WASM LP) ─ WebRTC client ─ Sync engine (outbox push / cursor pull)      │
└───────────────────────────────────────────────┬─────────────────────────────────────────────┘
                                   HTTPS REST + WSS
┌───────────────────────────────────────────────▼─────────────────────────────────────────────┐
│ FastAPI modular monolith (Railway Docker)                                                     │
│ modules: auth · users/consent · audit · sync · content(KB) · assistant(RAG/LLM/extract/ASR)  │
│          screening(records) · models(registry) · nutrition(food/prices) · doctors ·          │
│          appointments · notifications · telemed(signaling, TURN creds) · prescriptions ·      │
│          facilities · pricing · documents(OCR) · admin · jobs                                 │
│ LLM adapter (OpenAI-compatible): ollama(tunnel) | cloud routes gemini/openrouter — probed,    │
│ admin-switchable, ordered fallback; guardrail validator on every output                       │
└──────┬──────────────┬─────────────────┬───────────────────┬──────────────────┬──────────────┘
   Neon Postgres   S3 (R2/Supabase)   HF Hub (models,    Brevo / WebPush    Cloudflare TURN
   + pgvector      prescriptions,     content packs)     cron-job.org       Ollama via Tunnel
                   uploads
```

## 5. Data model (core tables, abbreviated)

- **Identity**: `users(id, email, password_hash, role{patient,doctor,facility_admin,reviewer,admin}, status, locale)`, `refresh_tokens`, `patient_profiles(dob, sex, height_cm, weight_kg, district, …)`, `consents(user_id, kind{online_ai, voice_server, record_share, research_feedback}, granted, version, at)`, `audit_log(actor, action, entity, entity_id, meta, at)`.
- **Sync**: every syncable table has `id uuid (client-generated)`, `version int`, `updated_at`, `deleted_at`, `owner_id`; `change_log(seq bigserial, table, row_id, owner_id, op, at)`; `processed_ops(op_id pk, result, at)`.
- **Assistant**: `chat_sessions`, `chat_messages(session_id, role, text, lang, nlp_json, safety_json, sources, model_versions)`, `screenings(session_id, model_id, inputs_json, probability, band, explanation, at)`, `nlp_feedback(text, predicted, corrected, consented)`.
- **Content / KB**: `kb_topics(slug, title_bn, title_en, status{draft,in_review,approved,retired}, version, reviewer_id, reviewed_at, sources)`, `kb_chunks(topic_id, lang, section, text, tokens, embedding vector(384), fts tsvector)`, `safety_rules`, `workflows`, `templates`, `ontology_symptoms` (each with `status/version/reviewer`), `content_packs(version, sha256, url, published_at)`.
- **Models**: `ml_models(name, task, version, url, sha256, size, metrics_json, status, published_at)`.
- **Nutrition**: `foods(code, name_bn, name_en, group, per100g nutrients…, edible_portion, source)`, `food_prices(food_id, price_paisa_per_kg, source, observed_on)`, `meal_plans`.
- **Doctors/Appointments**: `doctors(user_id, bmdc_reg_no, specialty, fee_paisa, modes, verified_at, verified_by)`, `availability_rules`, `availability_exceptions`, `slots(doctor_id, start_at, end_at, mode)` **unique(doctor_id,start_at)**, `appointments(slot_id, patient_id, status, idempotency_key)` with **partial unique index on slot_id where status in ('booked','confirmed')**, `idempotency_keys`.
- **Telemed**: `consultations(appointment_id, started_at, ended_at, notes)`, `record_shares(patient_id, doctor_id, record_ref, expires_at)`, `prescriptions(consultation_id, items_json, signature, key_id, pdf_url, status)`, `test_requests`.
- **Facilities/Pricing**: `facilities(name, type, address, lat, lng, phone, source, verified_at)`, `tests(code, name_en, name_bn, synonyms[])`, `medicines(brand, generic, strength, form, manufacturer, mrp_paisa, source, observed_on)`, `facility_test_prices(facility_id, test_id, price_paisa, source, observed_on)`, `document_extractions(upload_id, raw_text, items_json, confirmed_items_json)`.
- **Notifications**: `notifications`, `push_subscriptions`, `email_outbox`.

## 6. Arogya AI — detailed design

### 6.1 Turn pipeline (client, Web Worker)
1. **Input**: text, or ASR transcript (always editable before send).
2. **Normalize** (rules, deterministic, unit-tested): Unicode NFC, Bangla digit → ASCII, ZWJ/ZWNJ cleanup, lowercase Latin, collapse elongations ("khubbbb"→"khub"), Banglish spelling-variant map (`prosab/prosrab/proshab → prosrab`), reduplication markers ("bar bar"), punctuation/emoji strip. Output keeps a char-offset map back to the original.
3. **Language ID**: Bengali-script ratio → `bn`; Latin text → tiny char-n-gram classifier (`en` vs `banglish`); both scripts → `mixed`. Reply language follows user setting (default: mirror; Banglish users get Bangla script or Banglish per preference).
4. **NLP model (ONNX int8)**: one multilingual encoder, two heads — **intent** (sequence classification) and **entities** (BIO token tagging: `SYMPTOM, BODY_PART, DURATION, SEVERITY, FREQUENCY, AGE, SEX`).
   Intents: `report_symptom, answer_yes, answer_no, answer_value, ask_health_info, emergency, greeting, thanks, goodbye, book_doctor, nutrition_help, cost_help, out_of_scope, smalltalk`.
5. **Lexicon fallback/merge**: fuzzy match (normalized Levenshtein / token set) against ontology variants; union with model spans; ontology maps every span → canonical `symptom_code`.
6. **Rules**: negation (cue lexicon both pre- and post-positional: `na, nai, nei, noy, না, নাই, নেই, নয়, not, no, never, without`; scope window, clause boundaries), duration parser (`3 din`, `২ সপ্তাহ`, `ek mash dhore`, `since last week` → days), severity (`khub, onek, ektu, halka, severe, mild`), frequency (`bar bar, often, প্রায়ই`).
7. **Low-confidence path**: if intent prob < τ or no entities on a `report_symptom`, and online + consent → server `/assistant/extract` (LLM JSON extraction validated against ontology). Offline → ask a clarifying question template.
8. **Safety engine (always before dialogue)**: evaluates reviewed red-flag rules over the accumulated symptom state (e.g. chest pain + sweating, breathing difficulty, unconsciousness, severe dehydration signs, high fever in infant, dengue warning signs, suicidal statements → emergency template + 999/nearest hospital). A red flag **pre-empts** everything; the LLM is never consulted for triage.
9. **Dialogue engine**: state machine driven by **workflow JSON**. `diabetes_screening` workflow lists the 16 UCI features (age, gender, polyuria, polydipsia, sudden weight loss, weakness, polyphagia, genital thrush, visual blurring, itching, irritability, delayed healing, partial paresis, muscle stiffness, alopecia, obesity) with a reviewed question per feature in bn/en/banglish, entry conditions (e.g. any 2 of polyuria/polydipsia/polyphagia/weight loss), and skip logic (age/sex/BMI from profile). Asks only missing slots; supports "don't know" (→ screening not offered if required slot unknown).
10. **Screening**: diabetes ONNX model → calibrated probability → band (`low / moderate / high`, cut-offs reviewed) + top contributing inputs (logistic coefficients or SHAP-precomputed) + fixed limitation text + "see a doctor" + deep link to Appointments filtered by specialty.
11. **Retrieval**: offline — topic routing from `symptom_code`/intent → topic map (reviewed) + MiniSearch BM25 over normalized approved chunks; optional dense index if the embedding model is downloaded. Online — server hybrid search (pgvector cosine + Postgres FTS, fused with RRF), approved chunks only.
12. **Composer**: offline → reviewed templates with slots + retrieved passage(s) + sources. Online → RAG generation (§6.8). Optional WebLLM → rephrase only, same validator. Every reply ends with the disclaimer template.
13. **Persist**: message + NLP JSON + model/content versions → Dexie → outbox → sync.

### 6.2 Symptom ontology (`content/ontology/symptoms.json`)
`{code, label_en, label_bn, banglish_variants[], bn_variants[], en_variants[], body_system, uci_feature?, topics[]}` — ~150 symptoms. Doctor reviews labels/mapping. Lexicon and NER labels both reference these codes.

### 6.3 Datasets (`ml/data/`)
- `synthetic/` — generated by `ml/scripts/generate_synthetic.py` using the switchable LLM with controlled templates: per intent × language (bn/en/banglish/mixed) × entity combos × negation × duration × typos. Target ≈ 8–12k utterances, BIO labels derived from known inserted spans (generator returns spans; verified by alignment check). Owner reviews a stratified 5% sample per batch; batches with >5% label errors regenerated.
- `test_handwritten/` — **owner writes ≥300 utterances** (≥75 per language bucket, ≥60 with negation, ≥40 mixed) and labels them in Label Studio (or a simple JSONL + CLI labeler). Frozen; hashed; CI fails if any test text appears in training data.
- `ucidiabetes/` — downloaded with checksum.
- `asr_eval/` — Common Voice bn test subset (≈300 clips) + 30–50 owner-recorded symptom sentences.

### 6.4 NLP model selection & training (`ml/nlp/`)
Candidates (owner picks after benchmark): multilingual MiniLM-L12 (≈118M), DistilmBERT (≈134M), XLM-R base (≈278M), BanglaBERT (Bangla script only — needs Banglish transliteration; likely rejected). Selection criteria: macro-F1 on hand test set, per-language F1, int8 ONNX size (target ≤ 130 MB), browser latency (target p95 ≤ 300 ms on a mid-range Android). Train with HF Transformers, joint loss, 5-fold seeds; export ONNX (optimum), dynamic int8 quantization, parity test (PyTorch vs ONNX logits, |Δ| < 1e-2), publish to HF Hub with model card + metrics + sha256.

### 6.5 Diabetes model (`ml/screening/`)
Stratified repeated 5×5 CV; metrics: sensitivity, specificity, precision, F1, ROC-AUC, PR-AUC, Brier, calibration curve; threshold chosen for high sensitivity (screening) and reviewed by doctor; known dataset limitations recorded in the model card (520 rows, single hospital, self-reported symptoms, possible selection bias). Export ONNX; TS parity test on 50 fixture rows.

### 6.6 Knowledge base (`content/guidance/<slug>/{bn,en}.md`)
Front-matter: `slug, title_bn, title_en, topic_group, symptom_codes[], red_flag_rule_ids[], sources[{name,url,accessed}], authoring_status (draft|ready)`. Review status is **not** in the file: doctor decisions are recorded per content hash in `content/approvals/*.json` (exported from the review UI, committed to git), so approvals are portable across environments and auditable (see Phase 4 "Content lifecycle"). Sections: overview · common symptoms · self-care that is safe · when to see a doctor · danger signs · myths (optional). Sources limited to WHO, DGHS/IEDCR, NHS, CDC, BMDC-aligned material. Drafts may be LLM-assisted from sources; **only the doctor can move status → approved** (in-app reviewer role). Build step: approved topics → chunks (by section, ≤ 350 tokens) → embeddings → `content pack` (JSON + MiniSearch index + optional dense index), versioned, hashed, published.

### 6.7 Content & model distribution
`GET /api/v1/manifest` returns latest approved content pack + model versions (url, sha256, size). Client downloads on Wi-Fi/consent, verifies sha256, stores in Cache Storage/Dexie, swaps atomically, keeps previous version for rollback. Each chat message records which versions produced it (traceability NFR).

### 6.8 Online RAG + LLM switch
- **Adapter**: `LLMProvider` with `chat(messages, json_schema?, temperature, max_tokens)`; providers: `gemini` (Gemini API OpenAI-compatible endpoint), `openrouter`, `ollama` (all OpenAI-compatible base URL + key). A **route** is `provider:model`; the same provider may appear more than once with different models. Cloud route chain seeded from env `LLM_ANSWER_ROUTES`, editable/reorderable by admin. Admin setting `llm.primary ∈ {self_hosted, cloud}`: primary first, then the other mode, then template fallback. 30s health probe; circuit breaker **per route**.
- **Ollama on owner PC**: `ollama serve` → Caddy bearer-token proxy → `cloudflared` tunnel URL stored as provider base URL (admin UI). When PC is off, health probe fails → cloud route chain.
- **Generation contract**: system prompt (role, scope, language, no diagnosis/dose, cite), user query + structured NLP state + top-k approved chunks with ids → JSON `{answer, citations:[chunk_id], language, needs_doctor:boolean}`.
- **Guardrail validator** (server, pure functions, unit-tested): JSON schema valid; citations ⊆ provided chunk ids and non-empty for health answers; banned-pattern scan (dosages `\d+\s?(mg|ml|tablet)`, drug-instruction verbs, "you have <disease>", "আপনার … হয়েছে"); language matches; length bounds. Fail → template fallback (never shows raw output).
- **PII scrub** before third-party providers (names from profile, phone, email, NID-like numbers). Free-tier cloud routes (Gemini API free tier, OpenRouter `:free` models) may log or train on prompts: only scrubbed text is sent, and the `online_ai` consent text says so.
- **RAG eval harness**: 120+ question set (bn/en/banglish) with expected topic(s); metrics: retrieval hit@5, MRR, citation validity rate, guardrail fail rate, doctor-rated faithfulness on a 40-answer sample per provider. Used by owner to pick provider models.

### 6.9 Voice
Offline: transformers.js Whisper (Bangla-fine-tuned small/base, ONNX q8) in a Worker, only on devices passing a capability check (RAM, WASM SIMD/WebGPU). Online (consent `voice_server`): server ASR endpoint → Groq Whisper (free) or Ollama-host faster-whisper. Always editable transcript + typed fallback. Owner picks models from WER/CER/latency benchmark.

### 6.10 Optional in-browser LLM
WebLLM, WebGPU required, explicit opt-in download (size shown), used **only** to rephrase template + retrieved approved text; output passes a TS port of the guardrail validator (same fixtures as Python); fail → template.

## 7. Offline sync protocol
- Client writes go to Dexie + `outbox(op_id uuid, table, row_id, op, base_version, payload, status{pending,sent,acked,failed,conflict}, attempts)`.
- Triggers: `online` event, app open, manual "Sync now", Background Sync where supported; exponential backoff.
- `POST /sync/push {ops[]}` → per op: auth/ownership check → idempotent via `processed_ops` → apply with policy → result `{applied|duplicate|conflict(server_row)|rejected}`.
- `GET /sync/pull?cursor=` → rows changed since `change_log.seq` visible to the user → new cursor.
- **Policies by table**: patient-owned editable (profile, meal plans, notes) → optimistic version check, conflict → server wins + client copy kept as `conflict` for user resolution UI; append-only (chat messages, screenings) → never conflict; clinician-authored (prescriptions, consultation notes) → read-only on client, server authoritative, history preserved; server-authoritative (appointments) → client can only enqueue *requests*, shown "pending" until server result.
- UI status chips: saved locally · pending sync · synced · failed (retry).
- Client encryption at rest for sensitive tables: AES-GCM via WebCrypto, non-extractable key in IndexedDB, wiped on logout; optional PIN-derived wrap key (PBKDF2) for device-loss protection; idle auto-lock.

## 8. Other modules (summary — details in phase files)
- **Nutrition**: FCT Bangladesh (2013, FAO/INFS) subset ≈150 foods + TCB Dhaka market prices; energy via Mifflin-St Jeor × activity; macro ranges (WHO/FAO); Bangladeshi meal-structure templates; ILP for portions under budget/allergy/preference; infeasibility explainer via constraint relaxation ladder; nutritionist/doctor reviews rules; general guidance only.
- **Appointments**: doctor onboarding with BMDC reg no. → admin manual verification; weekly rules → materialized slots (rolling 30 days, job); booking transaction + unique constraints + idempotency keys; reschedule atomic; cancel window; offline "booking request" pending; reminders 24h/2h via job; ICS attachment.
- **Telemedicine**: room = appointment; join window; one-time WS ticket; signaling (offer/answer/ICE, chat, end); TURN creds per call; consent-scoped record sharing (time-bounded); doctor notes; structured prescriptions/test requests signed Ed25519 → PDF + QR verify; summaries synced to patient.
- **Facility & cost**: DGHS registry (Dhaka) + manual verification + geocoding (curation-time Nominatim, cached); catalogues of tests (with synonyms) and medicines (brand/generic/strength/MRP); upload → OCR → line parser → fuzzy match → **mandatory user review** → itemized per-facility estimate, missing items flagged, source/date shown, offline cache with age warning; Leaflet + OSM.
- **Admin**: doctor verification, content review workflow (reviewer role), model registry/manifest publish, LLM provider switch, facility/price CSV import with validation report, audit viewer, NLP feedback queue.

## 9. Non-functional targets
- Lighthouse PWA installable; Performance ≥ 85 (mobile); Accessibility ≥ 95.
- Assistant turn p95 ≤ 800 ms offline on mid-range Android (excl. ASR).
- Initial app shell ≤ 2 MB; AI pack downloaded separately with progress & consent.
- Security: OWASP ASVS L1 checklist, CSP, rate limits, upload validation, audit log, dependency scanning in CI.
- Tests: backend ≥ 80% line coverage on domain modules; every safety rule & workflow has fixtures; E2E for the five patient journeys.

## 10. Human-in-the-loop map (owner / doctor)
| Where | Who | What |
|---|---|---|
| Every task | Owner | Run git commands, review diff + Claude Code's verify report, commit, push (Claude Code installs tools and runs all tests/verify commands) |
| Every phase end | Owner | Open PR, wait for green CI, review, squash-merge, tag |
| Phase 0 | Owner | Create build-time accounts (Google AI Studio for Gemini, OpenRouter, Groq for voice, HF Hub, Cloudflare TURN), store secrets |
| Phase 4 | Doctor | Approve ontology, red-flag rules, workflow questions, KB topics |
| Phase 4/5 | Owner | Review synthetic batches; write + label held-out test set |
| Phase 5/6/8/9 | Owner | Pick NLP, embedding, LLM, ASR models from benchmark reports |
| Phase 6 | Doctor | Approve screening thresholds/bands & limitation text |
| Phase 10 | Owner + doctor/nutritionist | Food list, prices, nutrition rules |
| Phase 13 | Owner | Collect facilities, test prices, medicine MRPs (Dhaka) |
| Phase 15 | Owner | Real-device testing, final evaluation report |
| Phase 16 | Owner | Create deploy accounts (Neon, Railway, Cloudflare Pages/R2, Brevo, cron-job.org), fill ADR-0001 limits (G0), deploy staging then production |

## 11. What is left to the builder
Exact component layout/styling, internal function names, library minor versions, test case wording — as long as the contracts in this document hold.
