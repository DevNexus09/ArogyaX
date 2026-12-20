# Phase 4 — Arogya AI · Knowledge Base, Ontology & Safety Content

**Branch:** `phase-04/ai-knowledge-base`
**Goal:** Everything the assistant *knows* and every rule that keeps it safe — as versioned, schema-validated, doctor-approved data — plus the tooling to review it and ship it to devices as a content pack.
**Depends on:** Phase 3 merged.
**Exit criteria:** Schemas + validators in CI; ontology (~150 symptoms), red-flag rules, diabetes workflow, reply templates and 25–40 guidance topics drafted; doctor reviewed in-app; approvals exported to git; content pack v1 published and served by `/api/v1/manifest`; Python and TS safety evaluators pass the same fixtures.

> **Why this phase comes before the NLP models:** the ontology defines the labels the NLP model learns, and the safety rules/workflows define what the model's output must feed. Getting these reviewed first prevents retraining later.

## Content lifecycle (applies to all tasks below)
```
author/edit file in content/  ──►  `arogyax content import` (local)   ──►  new version (hash) status=in_review
        ▲                                                                           │
        │ changes requested (comments)                         doctor reviews in   review UI
        └───────────────────────────────────────────────────────────────────────────┤
                                                                                    ▼ approve
                                 `arogyax content export-approvals` ──► content/approvals/*.json (git)
                                                                                    ▼
                    content pack builder (files + approvals) ──► only approved hashes ──► pack vN ──► HF Hub + manifest
```
Review status lives in **approvals files committed to git** (portable across staging/prod, auditable). File front-matter `authoring_status` is only `draft | ready` (author's intent).

## Start
```bash
git switch main && git pull --ff-only
git switch -c phase-04/ai-knowledge-base
```

---

### - [ ] Task 4.1 — Content schemas, validator CLI, review export

**🤖 Prompt for Claude Code**
````text
Task 4.1 — content schemas & tooling. Read design §6.2, §6.6, C5 and the "Content lifecycle" block at the top of docs/production-plan/phase-04-ai-knowledge-base.md.

Create JSON Schemas (draft 2020-12) in content/schemas/:
- symptom.schema.json — {code: ^SYM_[A-Z0-9_]+$, label_en, label_bn, en_variants[], bn_variants[], banglish_variants[], body_system enum, uci_feature (nullable enum of the 16 UCI features: age, gender, polyuria, polydipsia, sudden_weight_loss, weakness, polyphagia, genital_thrush, visual_blurring, itching, irritability, delayed_healing, partial_paresis, muscle_stiffness, alopecia, obesity), topics[] (guidance slugs), notes}.
- safety_rule.schema.json — {id: ^RF_[A-Z0-9_]+$, version, severity enum {emergency, urgent, see_doctor_soon}, description_en, when: Condition, template_id, action enum {call_999, go_to_hospital_now, see_doctor_24h, see_doctor_soon}}; Condition = {all:[Condition]} | {any:[Condition]} | {not:Condition} | {symptom: code, present?: bool default true, severity_gte?: enum mild|moderate|severe, duration_days_gte?: number, duration_days_lte?: number} | {age_lt?: number, age_gte?: number} | {sex: enum}.
- workflow.schema.json — {id, version, title, entry: {any_n: {n, symptoms[]}} , slots:[{id, type enum bool|int|enum, sources:[ "symptom:<code>" | "profile:<field>" | "answer" ], question_template_id, required, range?, enum_values?}], completion: {action: "run_model", model_name}, missing_required_template_id, out_of_range_template_id, cooldown_hours}.
- template.schema.json — {id, purpose, slots[], text: {bn, en, banglish}, max_chars}.
- guidance front-matter schema (guidance.schema.json) — {slug, title_bn, title_en, topic_group, symptom_codes[], red_flag_rule_ids[], sources:[{name, url, accessed}], authoring_status draft|ready}; body sections required: "Overview", "Common symptoms", "Safe self-care", "When to see a doctor", "Danger signs".
- approval.schema.json — {item_type, item_id, content_hash (sha256 of canonical JSON/markdown), reviewer_name, reviewer_bmdc_no, decision approved|changes_requested, comment, decided_at}.

ml/src/arogya_ml/content/ (package inside the ml uv project, deps: jsonschema, pyyaml, python-frontmatter (allowed new dep)):
- canonical_hash(item) — stable sha256 (sorted keys JSON for json items; normalized LF markdown for guidance).
- validate_all(content_dir) -> list[Issue]: schema validity; unique ids/codes; cross-refs (rule symptom codes exist in ontology, templates exist, workflow slot sources reference real codes/profile fields, guidance symptom_codes/red_flag_rule_ids exist); every template has bn+en+banglish; template max_chars respected; every guidance has ≥1 source with an https URL; banned-phrase lint on all patient-facing text (dosage patterns like "\d+\s?(mg|ml|ট্যাবলেট|tablet)", "you have <x>", "আপনার .* হয়েছে", "diagnos", "prescri") — banned phrases are allowed only in templates explicitly flagged `allow_medical_terms: true` (e.g. the disclaimer that says "this is not a diagnosis").
- CLI: `arogya-ml content validate`, `arogya-ml content export-review --type <t> --out review.xlsx` (one sheet per type, columns: id, hash, bn, en, banglish, sources, decision, comment — for doctors who prefer spreadsheets; openpyxl allowed), `arogya-ml content approvals-status` (lists items whose current hash lacks an approval).
- Wire the CI "content" job to run `content validate` (replace the placeholder from Task 0.6).
Tests first with small fixture content dirs (valid, broken cross-ref, banned phrase, missing language).
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
cd ml && uv run pytest -k content && uv run arogya-ml content validate ../content && cd ..
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(content): JSON schemas, validator, canonical hashing and review export tooling"
git push -u origin phase-04/ai-knowledge-base
```

---

### - [ ] Task 4.2 — Symptom ontology v0 (~150 symptoms)

**🧑 You do first (manual, important)**
1. Make a list of **how real people say symptoms** — ask 5–10 family members/friends (different districts/ages) to describe 20 common symptoms in their own Banglish and Bangla. Save as `content/ontology/_field_notes.md` (no names). These variants are gold: the model will learn from them.
2. Tell Claude Code anything region-specific you heard (e.g. Sylheti/Chittagonian words) — they go in as variants.

**🤖 Prompt for Claude Code**
````text
Task 4.2 — draft content/ontology/symptoms.json (array, validated by symptom.schema.json).

Requirements:
- ~150 symptoms covering: all 16 UCI diabetes features (mapped via uci_feature; age/gender/obesity are profile-derived — create symptom entries only for the 13 symptom features), plus symptoms of the KB scope (fever, dengue, diarrhoea/dehydration, typhoid, cold/flu, cough, hypertension-related, asthma/breathing, gastritis/abdominal, skin, urinary, headache/migraine, eye, ENT, pain by body part, general: weakness, fatigue, appetite, weight change, sleep), and all symptoms referenced by danger signs (chest pain, breathlessness, unconsciousness, seizure, blood in vomit/stool, severe dehydration signs, stiff neck, confusion, bleeding gums, suicidal thoughts, etc.).
- For each: label_en, label_bn (standard Bangla), en_variants (lay terms, ≥3), bn_variants (≥3 colloquial forms), banglish_variants (≥5 spellings incl. common misspellings: e.g. polyuria -> "bar bar prosrab", "bar bar proshab", "ghono ghono prosab", "beshi prosrab hoy", "rat e bar bar bathroom"), body_system, topics (guidance slugs — use the slug list you will propose in content/guidance/_topics.yaml; create that file with 25–40 topics: slug, title_en, title_bn, topic_group, priority).
- Merge every variant from content/ontology/_field_notes.md.
- Mark the file header comment/metadata authoring_status: ready.
Then run `arogya-ml content validate` and fix issues. Also export the review sheet: `arogya-ml content export-review --type symptom --out ml/artifacts/review_symptoms.xlsx` (artifact not committed).
Do NOT invent medical facts beyond naming symptoms; this is vocabulary.
END-OF-TASK REPORT including counts per body_system and per language variant.
````

**✅ Verify (Claude Code runs these)**
- Open `content/ontology/symptoms.json`; read 30 random entries — are the Banglish variants how people actually type? Add/fix.
- `cd ml && uv run arogya-ml content validate ../content`
- Send `review_symptoms.xlsx` to the doctor for an early informal look (formal approval happens in-app in Task 4.8).

**🔀 Git**
```bash
git add -A
git commit -m "data(content): symptom ontology v0 with Bangla, Banglish and English variants"
git push
```

---

### - [ ] Task 4.3 — Red-flag safety rules + evaluators (Python & TypeScript) + fixtures

**🧑 You do first**
- Ask the doctor for (or confirm) the list of danger signs they consider non-negotiable for Bangladesh (dengue warning signs, dehydration in children, stroke FAST signs, MI signs, sepsis signs, pregnancy bleeding — even though maternal module is out of scope, a pregnancy red flag must still route to emergency).

**🤖 Prompt for Claude Code**
````text
Task 4.3 — safety rules. Read design §6.1 step 8, Global Constraints, Review Focus #2.

1. content/safety/rules.json — draft ~30–40 rules per safety_rule.schema.json, grounded in WHO IMCI/danger signs, WHO dengue warning signs, NHS 999 criteria, FAST stroke signs; include the doctor's list from content/safety/_doctor_input.md (create this file with a placeholder section if the owner hasn't provided it yet and say so in the report). Include a generic self-harm/suicidal-statement rule (action call_999 + national helpline template). Every rule has template_id pointing to a template you add to content/templates/emergency.json (bn/en/banglish, short, imperative, 999 + "nearest hospital"). Authoring status ready.

2. Python evaluator ml/src/arogya_ml/safety/evaluator.py:
   evaluate(rules: list[dict], state: SafetyState) -> list[Triggered] sorted by severity (emergency > urgent > see_doctor_soon) then rule id.
   SafetyState = {symptoms: {code: {present: bool, severity?: str, duration_days?: float}}, age_years?: float, sex?: str}.
   Absent symptom ≠ negated: a condition {symptom X, present:true} is satisfied only by present:true; {present:false} only by an explicit negation.

3. TypeScript evaluator frontend/src/ai/safety/evaluator.ts with identical semantics and types (SafetyState, Triggered).

4. Shared fixtures content/fixtures/safety/cases.jsonl — ≥120 cases: each rule positive, each rule negated-symptom negative (Review Focus #2: "buke betha nai"-style states have present:false), partial-condition negatives, age-boundary cases, multiple rules ordering, empty state. Both Python (pytest) and TS (vitest) test suites load the SAME file and must produce identical rule id lists.

5. CI: frontend and ml jobs already run tests; ensure both pick up the fixtures.
Tests first. END-OF-TASK REPORT listing every rule id with one-line description.
````

**✅ Verify (Claude Code runs these)**
```bash
cd ml && uv run pytest -k safety && cd ..
cd frontend && pnpm vitest run src/ai/safety && cd ..
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(safety): red-flag rule set, Python and TypeScript evaluators with shared fixtures"
git push
```

---

### - [ ] Task 4.4 — Diabetes screening workflow + reply template catalogue

**🧑 You do first (doctor input)**
- Ask the doctor two questions and write answers in `content/workflows/_doctor_input.md`:
  1. Entry condition — which symptom combination should trigger *offering* the diabetes screening? (proposal: any 2 of frequent urination, excessive thirst, excessive hunger, sudden weight loss).
  2. "Obesity" input — BMI cut-off to use from the profile (Asian cut-off 27.5 vs WHO 30) or ask the user directly?

**🤖 Prompt for Claude Code**
````text
Task 4.4 — workflow + templates. Read design §6.1 steps 9–12.

1. content/workflows/diabetes_screening.json (workflow.schema.json):
   entry from content/workflows/_doctor_input.md (default any 2 of SYM polyuria/polydipsia/polyphagia/sudden_weight_loss codes);
   16 slots matching the UCI features exactly; age from profile:age_years (range 16–90 — the dataset range; outside → out_of_range template, screening NOT offered), gender from profile:sex (female/male only in dataset; other/undisclosed → ask permission to use "closest" or skip screening — template), obesity from profile BMI with doctor's cut-off or answer, symptom slots from symptom codes or answer;
   each slot has question_template_id; required all 16; cooldown_hours 24; completion run_model "diabetes_screening".
2. content/templates/*.json — complete catalogue, bn + en + banglish for each, short and plain (reading level: class 6):
   conversation.json: greet, ask_more, clarify_unclear, clarify_low_confidence, confirm_symptoms_summary ({symptoms},{duration}), out_of_scope, smalltalk, thanks, goodbye, route_book_doctor ({specialty}), route_nutrition, route_cost.
   screening.json: offer_screening, consent_screening, q_<slot> for every slot (yes/no wording), answer_not_understood, screening_missing_required, screening_out_of_range, screening_gender_unsupported, result_low, result_moderate, result_high ({probability_pct},{top_factors}), result_limitations (fixed text: what the model is, dataset limits, not a diagnosis), recommend_test (suggest seeing a doctor who may order blood sugar tests — no test names as orders).
   info.json: info_answer_intro, info_no_match, sources_label, offline_notice, online_enhanced_notice.
   common.json: disclaimer (allow_medical_terms true).
3. Run validate; export review sheets for workflows and templates.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
- Read every Bangla template out loud. Fix anything a non-technical villager would not understand.
- `cd ml && uv run arogya-ml content validate ../content`

**🔀 Git**
```bash
git add -A
git commit -m "data(content): diabetes screening workflow and trilingual reply template catalogue"
git push
```

---

### - [ ] Task 4.5 — Guidance knowledge base (25–40 topics) — run in batches

**🧑 You do first (manual, the heaviest content task)**
1. For each topic in `content/guidance/_topics.yaml`, collect 1–3 authoritative sources (WHO fact sheets, DGHS/IEDCR Bangladesh guidelines, NHS, CDC) — URL + access date — into `content/guidance/_sources.yaml` (`slug: [ {name, url, accessed} ]`). Download PDFs you rely on into `ml/data/raw/guidance_sources/` (git-ignored) so Claude Code can read them.
2. Run the prompt below **once per batch of ~8 topics** (4–5 runs). Commit after each batch (one commit per batch is fine — each batch is its own sub-task).

**🤖 Prompt for Claude Code (repeat per batch; change the slug list)**
````text
Task 4.5 (batch N) — draft guidance for these slugs ONLY: <slug1, slug2, ...>.

For each slug create content/guidance/<slug>/en.md and bn.md with guidance.schema.json front-matter and the required sections (Overview, Common symptoms, Safe self-care, When to see a doctor, Danger signs; optional Myths). Rules:
- Use ONLY facts supported by the sources listed for that slug in content/guidance/_sources.yaml (read the URLs or the PDFs in ml/data/raw/guidance_sources/). After each paragraph add an HTML comment <!-- src: <source name> --> so the reviewer can trace it.
- Safe self-care = non-drug measures (rest, fluids, ORS preparation per WHO, hygiene, when to stop). NEVER name drug doses. Paracetamol may be mentioned only as "a doctor or pharmacist can advise on fever medicine".
- Danger signs must reference the matching rule ids in red_flag_rule_ids and agree with content/safety/rules.json.
- bn.md is a faithful natural Bangla version (not literal), reading level class 6–8. Each section ≤ 120 words.
- symptom_codes must exist in the ontology; add missing symptoms to the ontology if needed (report them).
- authoring_status: ready.
Run `arogya-ml content validate` and fix. END-OF-TASK REPORT listing per slug: sources used, word counts, any claim you could not source (left out).
````

**✅ Verify (Claude Code runs these, each batch)**
- Spot-check 2 topics per batch against the sources yourself.
- `cd ml && uv run arogya-ml content validate ../content`

**🔀 Git (each batch)**
```bash
git add content/
git commit -m "data(guidance): draft KB topics batch N (<slugs>)"
git push
```

---

### - [ ] Task 4.6 — Backend content module: import, review API, content pack builder, manifest

**🤖 Prompt for Claude Code**
````text
Task 4.6 — backend content module. Read design §5 (Content/KB), §6.6, §6.7 and the lifecycle block in this phase file.

backend/app/modules/content/:
- Models: ContentItem(id, item_type enum symptom|safety_rule|workflow|template|guidance|consent_text, item_key, current_hash), ContentVersion(id, item_id, hash, body jsonb (guidance: {frontmatter, markdown, lang}), created_at, source_commit), ReviewDecision(id, version_id, reviewer_id, decision approved|changes_requested, comment, decided_at). ContentPack(version semver, sha256, size, url, item_count, built_at, published_at, status draft|published|retired).
- Reuse the hashing/validation code: move canonical_hash + validators into a tiny shared package? NO — to avoid a cross-project dependency, vendor a copy into backend/app/modules/content/hashing.py and add a test that hashes the same fixture files as the ml tests and asserts equal results (drift guard).
- CLI (arogyax): `content import --path ../content` (creates new versions for changed hashes, never deletes; retired items via explicit flag), `content export-approvals --out ../content/approvals/` (one JSON per item per decision, approval.schema.json), `content load-approvals --path ../content/approvals/`.
- Reviewer API (role reviewer or admin): GET /api/v1/review/queue?type=&status=, GET /api/v1/review/items/{id} (latest version + previous approved version for diff + sources), POST /api/v1/review/versions/{id}/decision {decision, comment}. Record reviewer BMDC number on the reviewer's doctor profile field (add optional bmdc_reg_no to User for reviewers now). Audit every decision.
- Content pack builder (CLI `content build-pack --out dist/ --version X.Y.Z`): includes ONLY items whose current hash has an "approved" decision (from DB or approvals files); output content-pack-X.Y.Z.json = {version, built_at, ontology[], safety_rules[], workflows[], templates[], guidance_chunks[] (chunk guidance markdown by section, ≤350 tokens, each chunk {id: <slug>:<lang>:<section_idx>, slug, lang, section, text, symptom_codes, red_flag_rule_ids, source_names}), topic_map {symptom_code: [slugs]}} + sha256. Fails if any workflow/rule references an unapproved item.
- Publish: `content publish-pack --file … ` uploads to HF Hub models repo under content-packs/ (huggingface_hub allowed dep) and inserts ContentPack row status published.
- GET /api/v1/manifest (public, cacheable 5 min): {content_pack: {version, url, sha256, size}, models: [] (filled in Phase 5/6), min_app_version}.
Tests first: import idempotent; changed file → new version in queue; reviewer-only decision endpoint; pack excludes unapproved; pack build fails on dangling unapproved reference; hashing drift test; manifest shape.
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make be-test && make be-lint && make api-gen
docker compose -f infra/docker-compose.yml exec api uv run arogyax content import --path /content   # adjust mount per compose
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(content): content import, review workflow API, approved-only pack builder and manifest"
git push
```

---

### - [ ] Task 4.7 — Reviewer UI

**🤖 Prompt for Claude Code**
````text
Task 4.7 — reviewer screens under /admin/review (RequireRole reviewer|admin). Use generated API types.
- Queue: tabs per item type, filters (in_review / changes_requested / approved), counts.
- Item view: rendered bn | en | banglish side by side (templates), guidance markdown rendered with sources list and the <!-- src --> comments shown as small source tags; safety rules shown as readable sentences ("IF chest pain is present AND (sweating OR breathlessness) THEN emergency → call 999"); workflow shown as ordered question list; diff vs last approved version (word-level diff — allowed dep: diff-match-patch or jsdiff).
- Decision bar: Approve / Request changes (comment required) — keyboard accessible; shows reviewer name + BMDC number being recorded.
- Progress page: % approved per type; list of items blocking the content pack build.
Tests: rule-to-sentence renderer (unit), decision flow (component with MSW).
END-OF-TASK REPORT.
````

**✅ Verify (Claude Code runs these)**
```bash
make fe-test && make dev
# create a reviewer account locally: uv run arogyax set-role --email doc@test.local --role reviewer ; review a few items
```

**🔀 Git**
```bash
git add -A
git commit -m "feat(review): doctor review UI with rendered content, rule sentences and diffs"
git push
```

---

### - [ ] Task 4.8 — Doctor review round & content pack v1 (decision gate G1)

**🧑 You do (manual)**
1. Run the review **locally** (deployment happens in Phase 16): Claude Code runs `make dev` (and `make share` if the doctor is remote); you sit with the doctor at your machine or send them the HTTPS URL.
2. Claude Code imports content locally and creates the doctor's account (the doctor sets their own password); set role `reviewer` and BMDC number.
3. Walk the doctor through the UI (15 min). Doctor reviews: ontology → safety rules → workflow → templates → guidance → consent texts.
4. For every "changes requested": paste the comments into Claude Code with the prompt below, re-import, doctor re-reviews. Repeat until 100% approved.
5. Export approvals and build/publish pack v1.0.0.

**🤖 Prompt for Claude Code (repeat per review round)**
````text
Task 4.8 — apply doctor review comments. Here are the comments (item id → comment):
<paste>
Edit ONLY the referenced content files to address each comment exactly. Do not change approved items. Run `arogya-ml content validate`. Report per comment what you changed (quote before/after) so I can show the doctor.
````

**✅ Verify (Claude Code runs these)**
```bash
cd backend && uv run arogyax content export-approvals --out ../content/approvals/ && cd ..
cd ml && uv run arogya-ml content approvals-status ../content     # → 0 unapproved
cd backend && uv run arogyax content build-pack --out dist/ --version 1.0.0 && uv run arogyax content publish-pack --file dist/content-pack-1.0.0.json && cd ..
curl -s http://localhost:8000/api/v1/manifest      # shows content_pack 1.0.0
```

**🔀 Git**
```bash
git add -A
git commit -m "data(content): doctor review round complete, approvals exported, content pack 1.0.0"
git push
```

---

## Finish Phase 4
```bash
git add docs/CHANGELOG.md && git commit -m "docs: changelog for phase 4" && git push
gh pr create --base main --head phase-04/ai-knowledge-base --title "Phase 4: Arogya AI knowledge base, ontology and safety content" --web
gh pr checks --watch
gh pr merge --squash --delete-branch
git switch main && git pull --ff-only
git tag -a phase-04 -m "Phase 4 complete: content pack 1.0.0" && git push origin phase-04
```
**PR "Medical-content impact":** reviewed — link the approvals folder and the reviewer's name/BMDC no.
