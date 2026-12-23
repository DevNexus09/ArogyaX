# Phase 7 — Arogya AI · Client Assistant Runtime & Chat UI (FR-02, FR-03)

**Branch:** `phase-07/ai-assistant-runtime`
**Goal:** The assistant works end-to-end **offline** in the browser: asset download & verification → Web Worker pipeline → safety engine → dialogue engine → screening → offline retrieval → template composer → chat UI → history synced.
**Depends on:** Phases 4, 5, 6 merged (content pack, NLP model, screening model all in manifest).
**Exit criteria:** With the network disabled after the one-time download, the proposal scenario ("Amar bar bar prosrab hoy, khub pipasa lage") runs: symptoms recognised → follow-up questions → screening with band + limitations → doctor suggestion; red flags pre-empt; health questions answered from approved guidance with sources; history persists, encrypts and syncs; golden conversation suite green.

## Start
```bash
git switch main && git pull --ff-only
git switch -c phase-07/ai-assistant-runtime
```

---

### - [ ] Task 7.1 — AI asset manager (download, verify, store, swap, rollback)

**🤖 Prompt for Claude Code**
````text
Task 7.1 — frontend/src/ai/assets/. Read design §6.7, §9 (shell ≤2 MB, AI pack separate), Review Focus #3.
- manifest.ts: fetchManifest() (online) with last-known manifest cached in Dexie kv.
- downloader.ts: downloadAsset({url, sha256, size}) → streams with fetch + ReadableStream progress; supports resume via HTTP Range when the server supports it (HF Hub does) storing partial chunks in Cache Storage "arogyax-ai-partial"; verifies sha256 (WebCrypto digest) before committing; writes final to Cache Storage "arogyax-ai-v<version>".
- store.ts: AssetStore with getActive(name) → {version, files}; installBundle(manifest) installs content pack + nlp_joint + diabetes_screening as ONE bundle, then atomically flips the active pointer in Dexie (kv 'ai.active'); keeps the previous bundle until the new one has been loaded successfully once (rollback on load failure); deletes older bundles after.
- Quota handling: navigator.storage.estimate() before download; if insufficient → clear message + skip (assistant falls back to "online-only" or typed-template mode); catch QuotaExceededError mid-download → clean partials, keep old bundle.
- Policy: ask consent before first download showing total MB; "Wi-Fi only" toggle (Network Information API where available, else ask); background re-check of manifest on app start (online).
- UI: "Arogya AI setup" card with progress per file, pause/resume, retry; Settings shows installed versions + "Remove AI data".
Tests (MSW + fake caches): sha mismatch rejected; resume after interruption; quota exceeded keeps old bundle (Review Focus #3); atomic flip & rollback.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make fe-test
make dev   # in the app: install AI pack, then DevTools → Application → Cache Storage shows arogyax-ai-v…
# DevTools → Network: throttle "Slow 3G", start download, go offline mid-way, back online → resumes
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(ai): asset manager with resumable verified downloads, atomic bundle swap and rollback"
git push -u origin phase-07/ai-assistant-runtime
```

---

### - [ ] Task 7.2 — Worker host & runtime bootstrap

**🤖 Prompt for Claude Code**
````text
Task 7.2 — frontend/src/ai/worker/. Allowed dep: comlink.
- ai.worker.ts: loads the active bundle (from AssetStore) inside a Dedicated Worker: NlpModel (5.9), ScreeningModel (6.5), content pack (ontology, rules, workflows, templates, chunks, topic_map), lexicon index, langid weights. Exposes via Comlink: init(): {versions}, analyze(text, ctx) (pipeline from 5.10), evaluateSafety(state), runScreening(inputs), search(query, opts) (Task 7.4), health().
- client.ts: getAiClient() singleton; lazy init on first assistant open; reports load progress; if the bundle is missing → status "not_installed"; on load error → rollback via AssetStore and report.
- Capability check util: WASM SIMD, threads (crossOriginIsolated), deviceMemory, WebGPU → recorded in kv for diagnostics. Add COOP/COEP headers to Cloudflare Pages via frontend/public/_headers (needed for threads) — verify that HF Hub model downloads still work with COEP (use credentialless if needed; test it).
Tests: worker logic tested by importing the module functions directly (not via Worker) + one Playwright test that the worker initialises in a real browser with fixture assets.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make fe-test && cd frontend && pnpm test:e2e && cd ..
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(ai): Web Worker runtime host with Comlink API, capability checks and COOP/COEP headers"
git push
```

---

### - [ ] Task 7.3 — Dialogue engine (workflow state machine)

**🤖 Prompt for Claude Code**
````text
Task 7.3 — frontend/src/ai/dialogue/. Read design §6.1 steps 7–12 and content/workflows/diabetes_screening.json. This is the heart of the assistant — keep it PURE (no I/O): (state, analysis, context) → (newState, actions).

Types:
  ConversationState = {sessionId, turn, mode: "idle"|"collecting"|"awaiting_slot"|"awaiting_consent"|"emergency"|"done", symptomState: SafetyState (accumulated, with negations), activeWorkflow?: {id, version, slots: Record<SlotId, {value, source: symptom|profile|answer, turn}>, pendingSlot?: SlotId}, lastScreeningAt?, unclearCount}.
  Action = {type: "say", templateId, slots} | {type: "emergency", ruleIds, templateIds} | {type: "ask_slot", slotId, templateId} | {type: "offer_screening"} | {type: "run_screening", inputs} | {type: "retrieve", query, symptomCodes, intent} | {type: "route", target: "appointments"|"nutrition"|"cost", params} | {type: "clarify", reason}.

step(state, analysis, ctx: {profile, now, workflows, rules}) -> {state, actions[]}:
 1. Merge analysis entities into symptomState (negated → present:false; later positive mention overrides earlier negation and vice versa — latest wins; keep history).
 1b. Patient identity: the profile age/sex apply only when the patient is the user. If the message is about someone else, or a symptom used by an age-limited rule (age_lt) is present and it is not known who the patient is, ask ask_who / ask_patient_age. Do not wait for the answer to run step 2: a rule that already fires always comes first.
 2. evaluateSafety(rules, symptomState + the PATIENT's age/sex, never the profile's for someone else). Any trigger → mode emergency, emit emergency action FIRST and stop (no screening, no retrieval). In emergency mode, subsequent turns keep repeating the emergency guidance + route to nearest facility unless user says it's resolved (then a doctor-soon reminder).
 3. If awaiting_slot: consume analysis.answer (yes/no/value/unknown) for pendingSlot; "unknown" for a required slot → missing_required template, workflow ends without screening; invalid → answer_not_understood (max 2 retries then end politely).
 4. Prefill slots from symptomState codes (present/negated) and profile (age, sex, bmi→obesity per bands/doctor rule); out-of-range age → out_of_range template, no screening; unsupported sex value → gender template.
 5. Entry check: if no active workflow and entry condition met and cooldown passed → offer_screening (awaiting_consent). Consent yes → ask next missing slot in workflow order; no → retrieval-based info.
 6. All required slots filled → run_screening; then say result templates + limitations + route appointments (specialty "Endocrinology/Medicine").
 7. Intents: ask_health_info → retrieve; book_doctor/nutrition_help/cost_help → route; greeting/thanks/goodbye/smalltalk → say; out_of_scope → say; low confidence → clarify (counter; after 2, suggest typing simpler or seeing doctor).
 8. Every say-sequence that delivers health information ends with the disclaimer template (composer appends — mark action flag `needsDisclaimer`).

Tests first — table-driven tests for every rule above, plus property test: any sequence of random analyses never throws and never emits run_screening with a missing slot, and never emits run_screening in the same turn as an emergency.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
cd frontend && pnpm vitest run src/ai/dialogue --coverage && cd ..
```
Coverage for `src/ai/dialogue` should be ≥ 95%.

**🔀 Git**
```bash
git add -A
git commit -m "feat(ai): pure dialogue engine with safety pre-emption, slot filling and screening gating"
git push
```

---

### - [ ] Task 7.4 — Offline retrieval + composer

**🤖 Prompt for Claude Code**
````text
Task 7.4 — frontend/src/ai/retrieval/ and frontend/src/ai/compose/. Allowed dep: minisearch. Read design §6.1 steps 11–12.
Retrieval (offline):
- Build a MiniSearch index over content-pack guidance_chunks at worker init (fields: normalized text, section, slug titles; store id). Tokenizer = the shared rules tokenizer + normalizer (5.3/5.5) so Banglish queries match normalized variants; add ontology variants of each chunk's symptom_codes as an extra boosted field (this is what lets "prosrab" find the Bangla diabetes chunk).
- search(query, {symptomCodes, lang, k=3}): candidate topics from topic_map[symptomCodes] get a boost; prefer chunks in the reply language; return [{chunkId, slug, section, text, score, sourceNames}]. Threshold: below minScore → no match (→ info_no_match template).
Composer:
- compose(actions, ctx: {replyScript: bn|banglish|en|mirror, detectedLang}) → Message[] {kind: text|emergency|screening_result|sources|chips|route, text, data}. Template slot filling with bn/en/banglish variants; symptom names rendered in the reply script (ontology labels); numbers in Bangla digits when script is bn.
- For retrieved passages: show passage text in bn or en (Banglish users: bn or en per setting — guidance has no Banglish), prefixed by info_answer_intro, followed by "Sources: …".
- Append disclaimer when any action has needsDisclaimer. Emergency messages always first and visually distinct.
- Quick-reply chips for awaiting_slot (Yes / No / Don't know) and consent (Yes, check / No thanks).
Tests: retrieval returns diabetes chunk for "amar bar bar prosrab hoy" via ontology boost; no-match path; composer per script; disclaimer appended; emergency first.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
cd frontend && pnpm vitest run src/ai/retrieval src/ai/compose && cd ..
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(ai): offline MiniSearch retrieval with ontology boosting and trilingual template composer"
git push
```

---

### - [ ] Task 7.5 — Chat UI

**🧑 You do first**
- Look at 2–3 health chat apps you like and tell Claude Code anything you want copied/avoided in the chat look (optional).

**🤖 Prompt for Claude Code**
````text
Task 7.5 — /assistant page (frontend/src/features/assistant/). Wire getAiClient() + dialogue engine + composer (the orchestrator `useAssistant()` hook: send(text) → analyze in worker → step() → execute actions (run_screening/retrieve via worker; route → navigation suggestions) → compose → append messages).
UI:
- Message list (aria-live polite for new assistant messages), bubbles with language-appropriate font; typing indicator while worker runs.
- Composer: textarea (Enter to send, Shift+Enter newline), send button, mic button placeholder (Phase 9), character limit 1,000 with counter.
- Emergency card (red, icon, 999 call link `tel:999`, "Find nearest hospital" → facility finder route placeholder), cannot be dismissed for that session without acknowledging.
- Screening result card: band with color + text (never only color), probability shown as "about N out of 100 people with similar answers in the study…" wording from templates, top factors, limitations expandable, "Book a doctor" CTA.
- Sources chip list; quick-reply chips; "Was this helpful?" thumbs (stored locally; feeds Phase 14 feedback queue only if research_feedback consent).
- Header: offline/online mode badge ("Offline mode — answers from reviewed guidance"), AI versions in an info popover.
- Not installed state → AI setup card from 7.1. Loading state with progress.
- Accessibility: keyboard only usable, screen-reader labels, 44px targets, reduced motion.
Component tests + one Playwright e2e using fixture assets: proposal scenario conversation through to the screening result offline.
END-OF-TASK REPORT with screenshots at 375px (not committed).
````

**✅ Verify (Claude Code runs these)**
```bash
make dev
# Install AI pack, then DevTools → Network "Offline", run the scenario conversation in Banglish, Bangla and English.
cd frontend && pnpm test:e2e && cd ..
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(assistant): chat UI with emergency and screening cards, quick replies and offline badge"
git push
```

---

### - [ ] Task 7.6 — Persistence, history & sync of conversations and screenings

**🤖 Prompt for Claude Code**
````text
Task 7.6 — persistence. Read design §5 Assistant tables, §7 policies.
Backend: models chat_sessions (PATIENT_EDITABLE: title, archived), chat_messages (APPEND_ONLY: session_id, role, text, lang, nlp_json (entities codes/negation only — no raw model logits), safety_json, sources, model_versions {content_pack, nlp, screening}), screenings (APPEND_ONLY: session_id, model_name, model_version, bands_version, inputs_json, probability, band, top_factors, created_at). register_syncable each; visible_to owner (+ later: doctors with a record share — Phase 12). Audit on screening creation (ids only).
Frontend: Dexie version 3 tables chat_sessions, chat_messages, screenings via repository.localWrite; registerEncryptedFields for text/nlp_json/inputs_json. Conversation state (ConversationState) persisted per session in Dexie (not synced) so a reload continues mid-workflow.
- /assistant/history: list sessions (title = first symptom summary), open read-only, delete (tombstone syncs), start new.
- Records → "Screenings" list with result cards and model versions (traceability NFR).
- Respect consent: if user has NOT granted online_ai, nothing changes here (sync of their own records is allowed under account terms) — but add a setting "Keep chat history on this device only" that marks sessions local_only (never enqueued).
Tests: append-only rejects edits server-side; local_only never reaches outbox; reload resumes awaiting_slot state.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make check && make api-gen
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(assistant): encrypted conversation and screening history with sync and resume"
git push
```

---

### - [ ] Task 7.7 — Golden conversation suite (multi-turn) + offline e2e

**🧑 You do first**
- Write 15–20 realistic conversations yourself (Banglish/Bangla/English/mixed) in `content/fixtures/conversations/_owner_drafts.md` — include at least: the proposal scenario, a negated red flag, an un-negated red flag mid-screening, "jani na" to a required slot, user refuses screening, out-of-range age, off-topic chat, long messy paste.

**🤖 Prompt for Claude Code**
````text
Task 7.7 — golden multi-turn tests.
- Convert the owner's drafts into content/fixtures/conversations/*.json: {id, profile, turns: [{user, expect: {intent?, symptomCodes?, negated?, actions: [types], templateIds?: [...], screeningBand?, emergencyRuleIds?}}]}. Add 20 more of your own covering every dialogue rule branch (list the branches covered in a README table).
- Runner test (vitest) executes each conversation through the real pipeline (analyze with the real ONNX model when assets present; else a recorded-analysis mode using stored TurnAnalysis snapshots so CI without models still tests dialogue+compose) → asserts expectations.
- Review Focus #1 & #2 conversations must be included.
- Playwright: 3 conversations executed in the real browser fully offline (context.setOffline after asset install).
- Doc: docs/evaluation/assistant-golden-suite.md explaining how to add a conversation when a bug is found (every bug → new golden conversation).
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
cd frontend && pnpm vitest run content-conversations && pnpm test:e2e && cd ..
```

**🔀 Git**
```bash
git add -A
git commit -m "test(assistant): golden multi-turn conversation suite and offline browser e2e"
git push
```

---

## Finish Phase 7
```bash
git add docs/CHANGELOG.md && git commit -m "docs: changelog for phase 7" && git push
gh pr create --base main --head phase-07/ai-assistant-runtime --title "Phase 7: Arogya AI offline assistant runtime and chat UI" --web
gh pr checks --watch
gh pr merge --squash --delete-branch
git switch main && git pull --ff-only
git tag -a phase-07 -m "Phase 7 complete: offline assistant" && git push origin phase-07
```
**Demo checkpoint:** via `make share`, show the doctor the offline assistant on a real phone; collect feedback as new golden conversations / content review items.
